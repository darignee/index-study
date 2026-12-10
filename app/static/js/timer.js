/* Global study timer.

   The countdown is anchored to an absolute end timestamp in localStorage, so
   it keeps running while you visit other sections. Only completed study
   sessions are saved. At zero the ambient sound is stopped immediately, then
   the alarm starts, then the session is recorded.
*/
(function () {
  "use strict";

  const body = document.body;
  if (!body || body.dataset.authenticated !== "1") return;

  const KEY = "index.timer.v1";
  const savedAtKey = "index.timer.savedAt";

  const elements = {
    display: document.getElementById("timerDisplay"),
    phase: document.getElementById("timerPhase"),
    status: document.getElementById("timerStatus"),
    start: document.getElementById("timerStart"),
    reset: document.getElementById("timerReset"),
    progress: document.getElementById("timerProgressBar"),
    studyInput: document.getElementById("studyMinutes"),
    breakInput: document.getElementById("breakMinutes"),
    courseInput: document.getElementById("timerCourse"),
    ambientInput: document.getElementById("ambientEnable"),
    widget: document.getElementById("timerWidget"),
    widgetTime: document.getElementById("widgetTime"),
    widgetPhase: document.getElementById("widgetPhase"),
    overlay: document.getElementById("alarmOverlay"),
    overlayTitle: document.getElementById("alarmTitle"),
    overlayText: document.getElementById("alarmText"),
    dismiss: document.getElementById("alarmDismiss"),
  };

  const defaults = (window.IndexAudio && window.IndexAudio.defaults) || {
    alarmSound: "chime",
    alarmVolume: 70,
    alarmMuted: false,
    ambientSound: "none",
    ambientVolume: 35,
  };

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function read() {
    try {
      const parsed = JSON.parse(localStorage.getItem(KEY) || "null");
      if (parsed && typeof parsed === "object") return parsed;
    } catch (error) {
      /* ignore corrupt state */
    }
    return null;
  }

  const stored = read();
  const state = stored || {
    mode: "study",
    status: "idle",
    study: 25,
    breakMin: 5,
    courseId: "",
    ambient: defaults.ambientSound !== "none",
    total: 25 * 60,
    remaining: 25 * 60,
    endsAt: 0,
  };

  ["study", "breakMin", "total", "remaining", "endsAt"].forEach(function (key) {
    state[key] = Number(state[key]);
    if (!Number.isFinite(state[key])) state[key] = key === "study" ? 25 : 0;
  });
  if (!state.mode) state.mode = "study";
  if (!state.status) state.status = "idle";
  state.study = clamp(Math.round(state.study) || 25, 1, 180);
  state.breakMin = clamp(Math.round(state.breakMin) || 0, 0, 60);
  state.total = clamp(Math.round(state.total) || phaseSeconds(), 0, 180 * 60);

  let completing = false;
  let lastSavedLabel = "";

  function phaseSeconds() {
    const minutes = state.mode === "study" ? state.study : state.breakMin;
    return Math.max(0, Math.round(minutes * 60));
  }

  function csrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  function save() {
    try {
      localStorage.setItem(KEY, JSON.stringify(state));
    } catch (error) {
      /* storage may be unavailable */
    }
  }

  function remainingNow() {
    if (state.status === "running") {
      return Math.max(0, Math.round((state.endsAt - Date.now()) / 1000));
    }
    return Math.max(0, Math.round(state.remaining));
  }

  function format(totalSeconds) {
    const seconds = Math.max(0, Math.round(totalSeconds));
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const rest = seconds % 60;
    const pad = function (value) { return String(value).padStart(2, "0"); };
    if (hours > 0) return hours + ":" + pad(minutes) + ":" + pad(rest);
    return pad(minutes) + ":" + pad(rest);
  }

  function phaseLabel() {
    return state.mode === "study" ? "Study session" : "Break";
  }

  function statusLabel() {
    if (state.status === "running") return "Running";
    if (state.status === "paused") return "Paused";
    return "Ready";
  }

  function render() {
    const seconds = remainingNow();
    const total = Math.max(1, state.total || phaseSeconds());

    if (elements.display) {
      elements.display.textContent = format(seconds);
    }
    if (elements.phase) elements.phase.textContent = phaseLabel();
    if (elements.status) elements.status.textContent = statusLabel();
    if (elements.progress) {
      elements.progress.style.width = Math.min(100, Math.max(0, (1 - seconds / total) * 100)) + "%";
    }

    if (elements.start) {
      if (state.status === "running") {
        elements.start.innerHTML = '<i class="bi bi-pause-fill me-1" aria-hidden="true"></i>Pause';
      } else if (state.status === "paused") {
        elements.start.innerHTML = '<i class="bi bi-play-fill me-1" aria-hidden="true"></i>Resume';
      } else {
        elements.start.innerHTML = '<i class="bi bi-play-fill me-1" aria-hidden="true"></i>Start';
      }
    }

    if (elements.widget) {
      const active = state.status !== "idle";
      elements.widget.hidden = !active;
      elements.widget.classList.toggle("is-paused", state.status === "paused");
      if (elements.widgetTime) {
        let note = "";
        if (state.mode === "break") note = " break";
        elements.widgetTime.textContent = format(seconds) + note;
      }
      if (elements.widgetPhase) {
        elements.widgetPhase.textContent = state.mode === "study" ? "Study" : "Break";
      }
    }
  }

  function syncControls() {
    if (elements.studyInput) elements.studyInput.value = state.study;
    if (elements.breakInput) elements.breakInput.value = state.breakMin;
    if (elements.courseInput) elements.courseInput.value = state.courseId || "";
    if (elements.ambientInput) elements.ambientInput.checked = Boolean(state.ambient);
  }

  function startAmbientIfNeeded() {
    if (!state.ambient || state.mode !== "study") return;
    if (!window.IndexAudio) return;
    const sound = defaults.ambientSound || "none";
    if (sound === "none") return;
    window.IndexAudio.startAmbient(sound, defaults.ambientVolume);
  }

  function readInputs() {
    if (elements.studyInput) {
      state.study = clamp(parseInt(elements.studyInput.value, 10) || 25, 1, 180);
    }
    if (elements.breakInput) {
      state.breakMin = clamp(parseInt(elements.breakInput.value, 10) || 0, 0, 60);
    }
    if (elements.courseInput) {
      state.courseId = elements.courseInput.value || "";
    }
    state.total = phaseSeconds();
    state.remaining = state.total;
  }

  function begin() {
    if (window.IndexAudio) window.IndexAudio.ensure();
    state.status = "running";
    if (!state.total || state.total < 1) state.total = phaseSeconds();
    state.remaining = state.total;
    state.endsAt = Date.now() + state.total * 1000;
    save();
    render();
    startAmbientIfNeeded();
  }

  function pause() {
    state.remaining = remainingNow();
    state.status = "paused";
    state.endsAt = 0;
    save();
    render();
    if (window.IndexAudio) window.IndexAudio.stopAmbient(false);
  }

  function resume() {
    if (window.IndexAudio) window.IndexAudio.ensure();
    state.status = "running";
    state.endsAt = Date.now() + Math.max(1, state.remaining) * 1000;
    save();
    render();
    startAmbientIfNeeded();
  }

  function reset() {
    state.status = "idle";
    state.mode = "study";
    state.total = state.study * 60;
    state.remaining = state.total;
    state.endsAt = 0;
    save();
    render();
    if (window.IndexAudio) window.IndexAudio.stopAmbient(true);
  }

  function showAlarm(title, text) {
    if (!elements.overlay) return;
    if (elements.overlayTitle) elements.overlayTitle.textContent = title;
    if (elements.overlayText) elements.overlayText.textContent = text;
    elements.overlay.hidden = false;
    if (window.IndexAudio) {
      window.IndexAudio.startAlarm(defaults.alarmSound, defaults.alarmVolume);
    }
  }

  function updateStats(data) {
    if (!data) return;
    const today = document.getElementById("todayStudy");
    if (today && data.today_label) today.textContent = data.today_label;

    [["streakValue", data.current_streak], ["currentStreak", data.current_streak], ["longestStreak", data.longest_streak]].forEach(
      function (pair) {
        const node = document.getElementById(pair[0]);
        if (node && pair[1] !== undefined) node.textContent = pair[1];
      }
    );

    const streakUnits = [
      ["streakUnit", data.current_streak],
      ["streakChipWord", data.current_streak],
      ["longestUnit", data.longest_streak],
    ];
    streakUnits.forEach(function (pair) {
      const node = document.getElementById(pair[0]);
      if (node && pair[1] !== undefined) {
        node.textContent = Number(pair[1]) === 1 ? "day" : "days";
      }
    });

    document.querySelectorAll(".fire-icon").forEach(function (icon) {
      icon.classList.toggle("is-lit", Boolean(data.goal_reached));
    });

    lastSavedLabel = data.saved_label || "";
  }

  function saveSession(minutes) {
    let last = 0;
    try { last = Number(localStorage.getItem(savedAtKey) || 0); } catch (error) { last = 0; }
    if (Date.now() - last < 4000) return;
    try { localStorage.setItem(savedAtKey, String(Date.now())); } catch (error) {}

    const payload = {
      duration_minutes: minutes,
      course_id: state.courseId || null,
      started_at: new Date(Date.now() - minutes * 60000).toISOString(),
      source: "timer",
    };

    fetch("/timer/complete", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken(),
      },
      body: JSON.stringify(payload),
    })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(updateStats)
      .catch(function () {});
  }

  function finish() {
    if (completing) return;
    completing = true;

    const finishedStudy = state.mode === "study";
    const minutes = state.study;

    /* Order matters: silence the background bed first, then sound the alarm. */
    if (window.IndexAudio) window.IndexAudio.stopAmbient(true);

    state.status = "idle";
    state.endsAt = 0;

    if (finishedStudy) {
      if (state.breakMin >= 1) {
        state.mode = "break";
        state.total = state.breakMin * 60;
      } else {
        state.mode = "study";
        state.total = state.study * 60;
      }
      state.remaining = state.total;
      save();
      render();
      showAlarm(
        "Session complete",
        "You studied for " + minutes + " minute" + (minutes === 1 ? "" : "s") +
          ". The session has been saved."
      );
      saveSession(minutes);
    } else {
      state.mode = "study";
      state.total = state.study * 60;
      state.remaining = state.total;
      save();
      render();
      showAlarm("Break finished", "Nice work. Ready for another study block?");
    }

    completing = false;
  }

  function tick() {
    if (state.status !== "running") return;
    const seconds = remainingNow();
    render();
    if (seconds <= 0) finish();
  }

  function onStartClick() {
    if (state.status === "running") {
      pause();
    } else if (state.status === "paused") {
      resume();
    } else {
      readInputs();
      begin();
    }
  }

  elements.start && elements.start.addEventListener("click", onStartClick);
  elements.reset && elements.reset.addEventListener("click", reset);

  if (elements.dismiss) {
    elements.dismiss.addEventListener("click", function () {
      if (window.IndexAudio) window.IndexAudio.stopAlarm();
      if (elements.overlay) elements.overlay.hidden = true;
    });
  }

  if (elements.studyInput) {
    elements.studyInput.addEventListener("input", function () {
      if (state.status !== "idle" || state.mode !== "study") return;
      state.study = clamp(parseInt(elements.studyInput.value, 10) || 25, 1, 180);
      state.total = state.study * 60;
      state.remaining = state.total;
      save();
      render();
    });
  }

  if (elements.breakInput) {
    elements.breakInput.addEventListener("input", function () {
      if (state.status !== "idle" || state.mode !== "break") return;
      state.breakMin = clamp(parseInt(elements.breakInput.value, 10) || 0, 0, 60);
      state.total = state.breakMin * 60;
      state.remaining = state.total;
      save();
      render();
    });
  }

  if (elements.courseInput) {
    elements.courseInput.addEventListener("change", function () {
      state.courseId = elements.courseInput.value || "";
      save();
    });
  }

  if (elements.ambientInput) {
    elements.ambientInput.addEventListener("change", function () {
      state.ambient = elements.ambientInput.checked;
      save();
      if (!window.IndexAudio) return;
      if (state.ambient && state.status === "running" && state.mode === "study") {
        startAmbientIfNeeded();
      } else if (!state.ambient) {
        window.IndexAudio.stopAmbient(false);
      }
    });
  }

  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) tick();
  });

  window.addEventListener("storage", function (event) {
    if (event.key !== KEY || !event.newValue) return;
    try {
      const next = JSON.parse(event.newValue);
      if (next && next.status === "idle" && state.status === "running") {
        /* Another tab finished the session; stop quietly. */
        state.status = "idle";
        render();
      }
    } catch (error) {}
  });

  syncControls();

  if (state.status === "running") {
    const seconds = remainingNow();
    if (seconds <= 0) {
      finish();
    } else {
      render();
      startAmbientIfNeeded();
    }
  } else {
    render();
  }

  setInterval(tick, 500);
})();
