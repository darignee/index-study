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
  };

  let ctx = null;
  let ambientGain = null;
  let alarmGain = null;
  let noiseBuffers = {};
  let ambient = { name: null, playing: false, sources: [], nodes: [], timers: [] };
  let alarm = { active: false, timer: null, preview: null };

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

  /* Wire preview buttons on the timer settings panel. */
  document.addEventListener("DOMContentLoaded", function () {
    const alarmSelect = document.getElementById("alarmSound");
    const alarmVolume = document.getElementById("alarmVolume");
    const ambientSelect = document.getElementById("ambientSound");
    const ambientVolume = document.getElementById("ambientVolume");
    const previewAlarmButton = document.getElementById("previewAlarm");
    const previewAmbientButton = document.getElementById("previewAmbient");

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
    if (ambientVolume) {
      ambientVolume.addEventListener("input", function () {
        setAmbientVolume(ambientVolume.value);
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
    defaults: defaults,
  };
})();
