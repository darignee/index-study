/* Alarm sound engine.

   Every alarm is synthesised with the Web Audio API, so there are no media
   files to download. The audio context is unlocked on the first gesture of
   each page so the alarm can sound while the student is on another section.
*/
(function () {
  "use strict";

  const body = document.body;
  if (!body || body.dataset.authenticated !== "1") return;

  const defaults = {
    alarmSound: body.dataset.alarmSound || "chime",
    alarmVolume: Number(body.dataset.alarmVolume || 70),
    alarmMuted: body.dataset.alarmMuted === "1",
  };

  let ctx = null;
  let alarmGain = null;
  let alarm = { active: false, timer: null, preview: null };

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function ensure() {
    if (!ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return null;
      ctx = new AudioCtx();
      alarmGain = ctx.createGain();
      alarmGain.gain.value = 0;
      alarmGain.connect(ctx.destination);
    }
    if (ctx.state === "suspended") {
      ctx.resume().catch(function () {});
    }
    return ctx;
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

  /* Wire the preview button on the focus mode alarm panel. */
  document.addEventListener("DOMContentLoaded", function () {
    const alarmSelect = document.getElementById("alarmSound");
    const alarmVolume = document.getElementById("alarmVolume");
    const previewAlarmButton = document.getElementById("previewAlarm");

    if (previewAlarmButton) {
      previewAlarmButton.addEventListener("click", function () {
        previewAlarm(
          alarmSelect ? alarmSelect.value : defaults.alarmSound,
          alarmVolume ? alarmVolume.value : defaults.alarmVolume
        );
      });
    }
  });

  window.IndexAudio = {
    ensure: ensure,
    startAlarm: startAlarm,
    stopAlarm: stopAlarm,
    previewAlarm: previewAlarm,
    defaults: defaults,
  };
})();
