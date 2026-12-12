/* Alarm + ambient sound engine.

   Everything is synthesised with the Web Audio API, so there are no media
   files to download. Ambient playback is remembered in sessionStorage and is
   resumed on the next page after a user gesture (browsers block autoplay).
*/
(function () {
  "use strict";

  const body = document.body;
  if (!body || body.dataset.authenticated !== "1") return;

  const AMBIENT_KEY = "index.ambient.v1";

  const defaults = {
    alarmSound: body.dataset.alarmSound || "chime",
    alarmVolume: Number(body.dataset.alarmVolume || 70),
    alarmMuted: body.dataset.alarmMuted === "1",
    ambientSound: body.dataset.ambientSound || "none",
    ambientVolume: Number(body.dataset.ambientVolume || 35),
    bgMusic: body.dataset.bgMusic || "none",
    bgMusicVolume: Number(body.dataset.bgMusicVolume || 40),
    bgMusicEnabled: body.dataset.bgMusicEnabled === "1",
  };

  let ctx = null;
  let ambientGain = null;
  let alarmGain = null;
  let musicGain = null;
  let noiseBuffers = {};
  let ambient = { name: null, playing: false, sources: [], nodes: [], timers: [] };
  let alarm = { active: false, timer: null, preview: null };
  let music = { name: null, playing: false, sources: [], nodes: [], timers: [] };

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function ensure() {
    if (!ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return null;
      ctx = new AudioCtx();
      ambientGain = ctx.createGain();
      ambientGain.gain.value = 0;
      ambientGain.connect(ctx.destination);
      alarmGain = ctx.createGain();
      alarmGain.gain.value = 0;
      alarmGain.connect(ctx.destination);
      musicGain = ctx.createGain();
      musicGain.gain.value = 0;
      musicGain.connect(ctx.destination);
    }
    if (ctx.state === "suspended") {
      ctx.resume().catch(function () {});
    }
    return ctx;
  }

  function makeNoise(seconds, pink) {
    const c = ensure();
    if (!c) return null;
    const length = Math.floor(c.sampleRate * seconds);
    const buffer = c.createBuffer(1, length, c.sampleRate);
    const data = buffer.getChannelData(0);
    let b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0;
    for (let i = 0; i < length; i += 1) {
      const white = Math.random() * 2 - 1;
      if (pink) {
        b0 = 0.99886 * b0 + white * 0.0555179;
        b1 = 0.99332 * b1 + white * 0.0750759;
        b2 = 0.96900 * b2 + white * 0.1538520;
        b3 = 0.86650 * b3 + white * 0.3104856;
        b4 = 0.55000 * b4 + white * 0.5329522;
        b5 = -0.7616 * b5 - white * 0.0168980;
        data[i] = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + white * 0.5362) * 0.11;
        b6 = white * 0.115926;
      } else {
        data[i] = white * 0.45;
      }
    }
    return buffer;
  }

  function noiseBuffer(pink) {
    const key = pink ? "pink" : "white";
    if (!noiseBuffers[key]) noiseBuffers[key] = makeNoise(2.5, pink);
    return noiseBuffers[key];
  }

  function rememberAmbient() {
    try {
      sessionStorage.setItem(
        AMBIENT_KEY,
        JSON.stringify({
          name: ambient.name,
          volume: defaults.ambientVolume,
          playing: ambient.playing,
        })
      );
    } catch (error) {
      /* storage may be unavailable */
    }
  }

  function clearAmbientNodes() {
    ambient.sources.forEach(function (source) {
      try { source.stop(); } catch (error) {}
    });
    ambient.nodes.forEach(function (node) {
      try { node.disconnect(); } catch (error) {}
    });
    ambient.timers.forEach(function (timer) { clearTimeout(timer); });
    ambient.sources = [];
    ambient.nodes = [];
    ambient.timers = [];
  }

  function stopAmbient(immediate) {
    const c = ctx;
    if (!c) return;
    ambient.playing = false;
    ambient.name = null;
    if (ambientGain) {
      const now = c.currentTime;
      ambientGain.gain.cancelScheduledValues(now);
      ambientGain.gain.setValueAtTime(ambientGain.gain.value, now);
      if (immediate) {
        ambientGain.gain.linearRampToValueAtTime(0, now + 0.01);
        clearAmbientNodes();
      } else {
        ambientGain.gain.linearRampToValueAtTime(0, now + 0.35);
        setTimeout(clearAmbientNodes, 420);
      }
    }
    rememberAmbient();
  }

  function buildAmbient(name) {
    const c = ensure();
    if (!c) return false;

    const source = c.createBufferSource();
    source.buffer = noiseBuffer(name === "white" || name === "rain");
    source.loop = true;

    const filter = c.createBiquadFilter();
    const level = c.createGain();
    let output = level;
    let lfo = null;
    let lfoGain = null;

    level.gain.value = 0.5;

    if (name === "white") {
      filter.type = "lowpass";
      filter.frequency.value = 6500;
      level.gain.value = 0.32;
    } else if (name === "rain") {
      filter.type = "highpass";
      filter.frequency.value = 900;
      level.gain.value = 0.5;
    } else if (name === "ocean") {
      filter.type = "lowpass";
      filter.frequency.value = 520;
      level.gain.value = 0.55;
      lfo = c.createOscillator();
      lfo.frequency.value = 0.09;
      lfoGain = c.createGain();
      lfoGain.gain.value = 0.28;
      lfo.connect(lfoGain);
      lfoGain.connect(level.gain);
    } else if (name === "wind") {
      filter.type = "bandpass";
      filter.frequency.value = 420;
      filter.Q.value = 0.7;
      level.gain.value = 0.55;
      lfo = c.createOscillator();
      lfo.frequency.value = 0.13;
      lfoGain = c.createGain();
      lfoGain.gain.value = 160;
      lfo.connect(lfoGain);
      lfoGain.connect(filter.frequency);
    } else if (name === "fireplace" || name === "study") {
      filter.type = "lowpass";
      filter.frequency.value = name === "study" ? 900 : 1800;
      level.gain.value = name === "study" ? 0.32 : 0.42;
    } else {
      filter.type = "lowpass";
      filter.frequency.value = 6000;
    }

    source.connect(filter);
    filter.connect(level);
    level.connect(ambientGain);
    source.start();

    ambient.sources.push(source);
    ambient.nodes.push(filter, level);
    if (lfo) {
      lfo.start();
      ambient.sources.push(lfo);
      ambient.nodes.push(lfoGain);
    }

    if (name === "study") {
      const hum = c.createOscillator();
      hum.type = "sine";
      hum.frequency.value = 92;
      const humLevel = c.createGain();
      humLevel.gain.value = 0.05;
      hum.connect(humLevel);
      humLevel.connect(ambientGain);
      hum.start();
      ambient.sources.push(hum);
      ambient.nodes.push(humLevel);
    }

    if (name === "fireplace") {
      const crackle = function () {
        if (!ambient.playing) return;
        const burst = c.createBufferSource();
        burst.buffer = makeNoise(0.08, false);
        const band = c.createBiquadFilter();
        band.type = "bandpass";
        band.frequency.value = 1800;
        band.Q.value = 0.8;
        const pop = c.createGain();
        const now = c.currentTime;
        pop.gain.setValueAtTime(0.0001, now);
        pop.gain.exponentialRampToValueAtTime(0.22 + Math.random() * 0.18, now + 0.01);
        pop.gain.exponentialRampToValueAtTime(0.0001, now + 0.09);
        burst.connect(band);
        band.connect(pop);
        pop.connect(ambientGain);
        burst.start(now);
        burst.stop(now + 0.12);
        const next = 140 + Math.random() * 520;
        ambient.timers.push(setTimeout(crackle, next));
      };
      ambient.timers.push(setTimeout(crackle, 400));
    }

    return true;
  }

  function startAmbient(name, volume) {
    if (!name || name === "none") {
      stopAmbient(true);
      return;
    }
    const c = ensure();
    if (!c) return;
    if (ambient.playing && ambient.name === name) {
      setAmbientVolume(volume);
      return;
    }

    /* A study session only has one background bed at a time. */
    stopMusic(true);
    stopAmbient(true);
    ambient.playing = true;
    ambient.name = name;
    ambientGain.gain.cancelScheduledValues(c.currentTime);
    ambientGain.gain.setValueAtTime(0.0001, c.currentTime);
    ambientGain.gain.linearRampToValueAtTime(
      clamp(Number(volume) || 0, 0, 100) / 100 * 0.9,
      c.currentTime + 0.5
    );
    buildAmbient(name);
    rememberAmbient();
  }

  function setAmbientVolume(volume) {
    if (!ambientGain || !ctx) return;
    defaults.ambientVolume = clamp(Number(volume) || 0, 0, 100);
    if (ambient.playing) {
      ambientGain.gain.linearRampToValueAtTime(
        defaults.ambientVolume / 100 * 0.9,
        ctx.currentTime + 0.15
      );
    }
    rememberAmbient();
  }

  /* ---------- Background music ----------
     Generated with the Web Audio API so no media files need to be hosted.
     Starting music stops white noise, and starting white noise stops music, so
     the two beds never overlap. The alarm has its own gain and is unaffected.
  */

  function clearMusicNodes() {
    music.sources.forEach(function (source) {
      try { source.stop(); } catch (error) {}
    });
    music.nodes.forEach(function (node) {
      try { node.disconnect(); } catch (error) {}
    });
    music.timers.forEach(function (timer) {
      clearInterval(timer);
      clearTimeout(timer);
    });
    music.sources = [];
    music.nodes = [];
    music.timers = [];
  }

  function stopMusic(immediate) {
    const c = ctx;
    if (!c) return;
    music.playing = false;
    music.name = null;
    if (musicGain) {
      const now = c.currentTime;
      musicGain.gain.cancelScheduledValues(now);
      musicGain.gain.setValueAtTime(musicGain.gain.value, now);
      if (immediate) {
        musicGain.gain.linearRampToValueAtTime(0.0001, now + 0.02);
        clearMusicNodes();
      } else {
        musicGain.gain.linearRampToValueAtTime(0.0001, now + 0.5);
        setTimeout(clearMusicNodes, 600);
      }
    }
  }

  function musicTone(freq, duration, type, peak, delay) {
    if (!ctx || !musicGain || !music.playing) return;
    const oscillator = ctx.createOscillator();
    const gain = ctx.createGain();
    oscillator.type = type || "sine";
    oscillator.frequency.value = freq;
    oscillator.connect(gain);
    gain.connect(musicGain);
    const at = ctx.currentTime + (delay || 0);
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.exponentialRampToValueAtTime(peak || 0.15, at + 0.04);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + duration);
    oscillator.start(at);
    oscillator.stop(at + duration + 0.05);
    music.sources.push(oscillator);
    music.nodes.push(gain);
    oscillator.onended = function () {
      const position = music.sources.indexOf(oscillator);
      if (position >= 0) music.sources.splice(position, 1);
    };
  }

  function musicChord(freqs, duration, type, peak) {
    freqs.forEach(function (freq, index) {
      musicTone(freq, duration, type, peak, index * 0.08);
    });
  }

  const pianoNotes = [261.63, 329.63, 392.00, 523.25, 392.00, 329.63, 293.66, 349.23];
  let pianoStep = 0;

  function musicPattern(name) {
    if (!music.playing) return;
    if (name === "calm") {
      musicChord([261.63, 329.63, 392.00], 7.2, "sine", 0.13);
      musicChord([523.25], 5.8, "sine", 0.06);
    } else if (name === "lofi") {
      musicChord([220.00, 261.63, 329.63], 3.4, "triangle", 0.10);
      musicChord([196.00, 246.94, 293.66], 3.2, "triangle", 0.06);
    } else if (name === "piano") {
      const freq = pianoNotes[pianoStep % pianoNotes.length];
      pianoStep += 1;
      musicTone(freq, 1.4, "triangle", 0.20, 0);
      if (pianoStep % 4 === 0) {
        musicTone(freq * 2, 1.1, "sine", 0.08, 0.18);
      }
    } else if (name === "ambient") {
      musicChord([110.00, 164.81, 220.00], 9.2, "sine", 0.11);
      musicTone(329.63 + Math.random() * 40, 5.5, "sine", 0.045, 2.0);
    } else if (name === "nature") {
      musicTone(880 + Math.random() * 500, 0.18, "sine", 0.05, 0);
      if (Math.random() > 0.55) {
        musicTone(1200 + Math.random() * 600, 0.14, "sine", 0.04, 0.28);
      }
    }
  }

  function startNatureBed() {
    const c = ensure();
    if (!c || !musicGain) return;
    const source = c.createBufferSource();
    source.buffer = noiseBuffer(true);
    source.loop = true;
    const filter = c.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.value = 1400;
    const level = c.createGain();
    level.gain.value = 0.10;
    source.connect(filter);
    filter.connect(level);
    level.connect(musicGain);
    source.start();
    music.sources.push(source);
    music.nodes.push(filter, level);
  }

  function startMusic(name, volume) {
    if (!name || name === "none") {
      stopMusic(true);
      return;
    }
    const c = ensure();
    if (!c || !musicGain) return;
    if (music.playing && music.name === name) {
      setMusicVolume(volume);
      return;
    }

    stopAmbient(true);
    stopMusic(true);
    music.playing = true;
    music.name = name;
    defaults.bgMusic = name;
    defaults.bgMusicVolume = clamp(Number(volume) || 0, 0, 100);

    const now = c.currentTime;
    musicGain.gain.cancelScheduledValues(now);
    musicGain.gain.setValueAtTime(0.0001, now);
    musicGain.gain.linearRampToValueAtTime(
      defaults.bgMusicVolume / 100 * 0.7,
      now + 0.8
    );

    if (name === "nature") startNatureBed();
    musicPattern(name);

    const interval =
      name === "piano" ? 760
      : name === "lofi" ? 3800
      : name === "calm" ? 7600
      : name === "ambient" ? 9000
      : 2600;
    music.timers.push(setInterval(function () { musicPattern(name); }, interval));
  }

  function setMusicVolume(volume) {
    defaults.bgMusicVolume = clamp(Number(volume) || 0, 0, 100);
    if (musicGain && ctx && music.playing) {
      musicGain.gain.linearRampToValueAtTime(
        defaults.bgMusicVolume / 100 * 0.7,
        ctx.currentTime + 0.15
      );
    }
  }

  function previewMusic(name, volume) {
    if (!name || name === "none") return;
    startMusic(name, volume);
    const expected = name;
    setTimeout(function () {
      if (music.playing && music.name === expected) stopMusic(false);
    }, 6000);
  }

  /* ---------- Alarm ---------- */

  function tone(freq, offset, duration, type, peak) {
    if (!ctx || !alarmGain) return;
    const oscillator = ctx.createOscillator();
    const gain = ctx.createGain();
    oscillator.type = type || "sine";
    oscillator.frequency.value = freq;
    oscillator.connect(gain);
    gain.connect(alarmGain);
    const at = ctx.currentTime + offset;
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.exponentialRampToValueAtTime(peak || 0.5, at + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + duration);
    oscillator.start(at);
    oscillator.stop(at + duration + 0.05);
  }

  function playAlarmPattern(name) {
    switch (name) {
      case "bell":
        tone(880, 0, 1.6, "sine", 0.8);
        tone(1320, 0, 1.15, "sine", 0.32);
        tone(1760, 0.02, 0.7, "sine", 0.16);
        return 2.6;
      case "pulse":
        tone(1000, 0, 0.12, "square", 0.3);
        tone(1000, 0.2, 0.12, "square", 0.3);
        tone(1150, 0.9, 0.12, "square", 0.28);
        tone(1150, 1.1, 0.12, "square", 0.28);
        return 1.7;
      case "classic":
        [0, 0.24, 0.48, 0.72].forEach(function (offset) {
          tone(880, offset, 0.15, "square", 0.34);
        });
        return 1.6;
      case "soft":
        tone(440, 0, 1.5, "sine", 0.5);
        tone(660, 0.04, 1.1, "sine", 0.18);
        return 2.6;
      default:
        [523.25, 659.25, 783.99].forEach(function (freq, index) {
          tone(freq, index * 0.3, 0.75, "sine", 0.6);
        });
        return 2.7;
    }
  }

  function alarmVolumeLevel(volume) {
    return clamp(Number(volume) || 0, 0, 100) / 100 * 0.9;
  }

  function loopAlarm(name, volume) {
    if (!alarm.active || !ctx) return;
    const seconds = playAlarmPattern(name);
    alarm.timer = setTimeout(function () {
      loopAlarm(name, volume);
    }, seconds * 1000 + 120);
  }

  function startAlarm(name, volume) {
    const c = ensure();
    if (!c) return;
    stopAlarm();
    if (defaults.alarmMuted || alarmVolumeLevel(volume) <= 0) return;
    alarm.active = true;
    alarmGain.gain.cancelScheduledValues(c.currentTime);
    alarmGain.gain.setValueAtTime(0.0001, c.currentTime);
    alarmGain.gain.linearRampToValueAtTime(alarmVolumeLevel(volume), c.currentTime + 0.05);
    loopAlarm(name, volume);
  }

  function stopAlarm() {
    alarm.active = false;
    if (alarm.timer) clearTimeout(alarm.timer);
    alarm.timer = null;
    if (alarm.preview) clearTimeout(alarm.preview);
    alarm.preview = null;
    if (alarmGain && ctx) {
      alarmGain.gain.cancelScheduledValues(ctx.currentTime);
      alarmGain.gain.setValueAtTime(alarmGain.gain.value, ctx.currentTime);
      alarmGain.gain.linearRampToValueAtTime(0.0001, ctx.currentTime + 0.05);
    }
  }

  function previewAlarm(name, volume) {
    const c = ensure();
    if (!c) return;
    stopAlarm();
    alarmGain.gain.cancelScheduledValues(c.currentTime);
    alarmGain.gain.setValueAtTime(0.0001, c.currentTime);
    alarmGain.gain.linearRampToValueAtTime(alarmVolumeLevel(volume), c.currentTime + 0.05);
    const seconds = playAlarmPattern(name);
    alarm.preview = setTimeout(stopAlarm, seconds * 1000 + 300);
  }

  function previewAmbient(name, volume) {
    if (!name || name === "none") return;
    startAmbient(name, volume);
    setTimeout(function () {
      /* Only stop if the user did not start a real session in the meantime. */
      if (ambient.playing && ambient.name === name) stopAmbient(false);
    }, 4000);
  }

  /* Resume ambient after navigation, once the user interacts. */
  let saved = null;
  try {
    saved = JSON.parse(sessionStorage.getItem(AMBIENT_KEY) || "null");
  } catch (error) {
    saved = null;
  }

  /* Unlock the Web Audio context on the first gesture of every page. Browsers
     create new, suspended contexts per page, so unlocking here lets the alarm
     still sound when the timer finishes while the student is on another
     section of the site. */
  function unlockOnGesture() {
    const handler = function () {
      ensure();
      document.removeEventListener("pointerdown", handler, true);
      document.removeEventListener("keydown", handler, true);
    };
    document.addEventListener("pointerdown", handler, true);
    document.addEventListener("keydown", handler, true);
  }

  unlockOnGesture();

  function resumeOnGesture() {
    if (!saved || !saved.playing || !saved.name || saved.name === "none") return;
    const handler = function () {
      document.removeEventListener("pointerdown", handler, true);
      document.removeEventListener("keydown", handler, true);
      ensure();
      startAmbient(saved.name, saved.volume || defaults.ambientVolume);
    };
    document.addEventListener("pointerdown", handler, true);
    document.addEventListener("keydown", handler, true);
  }

  if (saved && saved.playing && saved.name && saved.name !== "none") {
    resumeOnGesture();
  }

  /* Background music resumes on the first gesture when it is enabled. It waits
     briefly so an active white-noise session wins the single background bed. */
  function resumeMusicOnGesture() {
    if (!defaults.bgMusicEnabled || !defaults.bgMusic || defaults.bgMusic === "none") {
      return;
    }
    const handler = function () {
      document.removeEventListener("pointerdown", handler, true);
      document.removeEventListener("keydown", handler, true);
      ensure();
      setTimeout(function () {
        if (!ambient.playing) {
          startMusic(defaults.bgMusic, defaults.bgMusicVolume);
        }
      }, 80);
    };
    document.addEventListener("pointerdown", handler, true);
    document.addEventListener("keydown", handler, true);
  }

  resumeMusicOnGesture();

  /* Wire preview buttons on the timer settings panel. */
  document.addEventListener("DOMContentLoaded", function () {
    const alarmSelect = document.getElementById("alarmSound");
    const alarmVolume = document.getElementById("alarmVolume");
    const ambientSelect = document.getElementById("ambientSound");
    const ambientVolume = document.getElementById("ambientVolume");
    const previewAlarmButton = document.getElementById("previewAlarm");
    const previewAmbientButton = document.getElementById("previewAmbient");
    const musicSelect = document.getElementById("bgMusic");
    const musicVolume = document.getElementById("bgMusicVolume");
    const previewMusicButton = document.getElementById("previewMusic");

    if (previewAlarmButton) {
      previewAlarmButton.addEventListener("click", function () {
        previewAlarm(
          alarmSelect ? alarmSelect.value : defaults.alarmSound,
          alarmVolume ? alarmVolume.value : defaults.alarmVolume
        );
      });
    }
    if (previewAmbientButton) {
      previewAmbientButton.addEventListener("click", function () {
        previewAmbient(
          ambientSelect ? ambientSelect.value : defaults.ambientSound,
          ambientVolume ? ambientVolume.value : defaults.ambientVolume
        );
      });
    }
    if (previewMusicButton) {
      previewMusicButton.addEventListener("click", function () {
        previewMusic(
          musicSelect ? musicSelect.value : defaults.bgMusic,
          musicVolume ? musicVolume.value : defaults.bgMusicVolume
        );
      });
    }
    if (ambientVolume) {
      ambientVolume.addEventListener("input", function () {
        setAmbientVolume(ambientVolume.value);
      });
    }
    if (musicVolume) {
      musicVolume.addEventListener("input", function () {
        setMusicVolume(musicVolume.value);
      });
    }
  });

  window.IndexAudio = {
    ensure: ensure,
    startAlarm: startAlarm,
    stopAlarm: stopAlarm,
    previewAlarm: previewAlarm,
    startAmbient: startAmbient,
    stopAmbient: stopAmbient,
    previewAmbient: previewAmbient,
    setAmbientVolume: setAmbientVolume,
    ambientPlaying: function () { return ambient.playing; },
    ambientName: function () { return ambient.name; },
    startMusic: startMusic,
    stopMusic: stopMusic,
    previewMusic: previewMusic,
    setMusicVolume: setMusicVolume,
    musicPlaying: function () { return music.playing; },
    musicName: function () { return music.name; },
    defaults: defaults,
  };
})();
