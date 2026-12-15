/* Focus Mode Pomodoro timer.

   One focus session runs for the configured number of minutes, then moves to
   a short break. After the configured number of focus sessions the next break
   is a long one. Every duration and the session count can be edited before
   starting. The countdown is anchored to an absolute end timestamp in
   localStorage, so returning to this page later keeps the remaining time
   accurate. Only completed focus sessions are saved; breaks never are.
*/
(function () {
  "use strict";

  const body = document.body;
  if (!body || body.dataset.authenticated !== "1") return;

  const KEY = "index.focus.pomodoro.v1";
  const SAVED_AT_KEY = "index.focus.savedAt";
  const LIMITS = {
    focusMin: [1, 180],
    shortMin: [1, 60],
    longMin: [1, 120],
    sessions: [1, 12],
  };
  const MODES = ["focus", "short", "long"];
  const STATUSES = ["idle", "running", "paused"];

  const el = {
    stage: document.getElementById("focusStage"),
    phase: document.getElementById("timerPhase"),
    status: document.getElementById("timerStatus"),
    description: document.getElementById("phaseDescription"),
    display: document.getElementById("timerDisplay"),
    progress: document.getElementById("timerProgressBar"),
    dots: document.getElementById("cycleDots"),
    cycleLabel: document.getElementById("cycleLabel"),
    context: document.getElementById("focusContext"),
    contextTask: document.getElementById("focusContextTask"),
    contextCourse: document.getElementById("focusContextCourse"),
    start: document.getElementById("timerStart"),
    reset: document.getElementById("timerReset"),
    focusInput: document.getElementById("focusMinutes"),
    shortInput: document.getElementById("shortBreakMinutes"),
    longInput: document.getElementById("longBreakMinutes"),
    sessionsInput: document.getElementById("sessionsBeforeLong"),
    taskSelect: document.getElementById("focusTask"),
    courseSelect: document.getElementById("focusCourse"),
    overlay: document.getElementById("alarmOverlay"),
    overlayTitle: document.getElementById("alarmTitle"),
    overlayText: document.getElementById("alarmText"),
    dismiss: document.getElementById("alarmDismiss"),
    collapsibles: Array.from(document.querySelectorAll(".focus-collapsible")),
  };

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function readStored() {
    try {
      const parsed = JSON.parse(localStorage.getItem(KEY) || "null");
      if (parsed && typeof parsed === "object") return parsed;
    } catch (error) {
      /* ignore corrupt state */
    }
    return null;
  }

  const stored = readStored();
  const state = {
    mode: "focus",
    status: "idle",
    focusMin: 25,
    shortMin: 5,
    longMin: 15,
    sessions: 4,
    focusDone: 0,
    total: 25 * 60,
    remaining: 25 * 60,
    endsAt: 0,
    taskId: "",
    courseId: "",
  };

  if (stored) {
    if (MODES.indexOf(stored.mode) !== -1) state.mode = stored.mode;
    if (STATUSES.indexOf(stored.status) !== -1) state.status = stored.status;
    ["focusMin", "shortMin", "longMin", "sessions"].forEach(function (key) {
      const value = Number(stored[key]);
      if (Number.isFinite(value)) {
        state[key] = clamp(Math.round(value), LIMITS[key][0], LIMITS[key][1]);
      }
    });
    state.focusDone = clamp(
      Math.round(Number(stored.focusDone) || 0),
      0,
      state.sessions
    );
    state.total = Number(stored.total) || 0;
    state.remaining = Number(stored.remaining);
    if (!Number.isFinite(state.remaining)) state.remaining = 0;
    state.endsAt = Number(stored.endsAt) || 0;
    state.taskId = stored.taskId ? String(stored.taskId) : "";
    state.courseId = stored.courseId ? String(stored.courseId) : "";
  }

  if (state.mode === "focus" && state.focusDone >= state.sessions) {
    state.focusDone = 0;
  }
  if (state.status === "running" && !state.endsAt) {
    state.status = "idle";
  }
  if (state.status === "idle") {
    state.total = phaseSeconds();
    state.remaining = state.total;
    state.endsAt = 0;
  } else {
    state.total = clamp(Math.round(state.total) || phaseSeconds(), 1, 180 * 60);
    state.remaining = clamp(Math.round(state.remaining), 0, state.total);
  }

  let completing = false;

  function phaseMinutes() {
    if (state.mode === "short") return state.shortMin;
    if (state.mode === "long") return state.longMin;
    return state.focusMin;
  }

  function phaseSeconds() {
    return Math.max(1, Math.round(phaseMinutes() * 60));
  }

  function isEngaged() {
    return state.status !== "idle" || state.mode !== "focus" || state.focusDone > 0;
  }

  function remainingNow() {
    if (state.status === "running") {
      return Math.max(0, Math.round((state.endsAt - Date.now()) / 1000));
    }
    return Math.max(0, Math.round(state.remaining));
  }

  function format(totalSeconds) {
    const seconds = Math.max(0, Math.round(totalSeconds));
    const minutes = Math.floor(seconds / 60);
    const rest = seconds % 60;
    return String(minutes).padStart(2, "0") + ":" + String(rest).padStart(2, "0");
  }

  function phaseLabel() {
    if (state.mode === "short") return "Short break";
    if (state.mode === "long") return "Long break";
    return "Focus session";
  }

  function phaseDescription() {
    if (state.mode === "short") return "Relax, stretch, or drink water.";
    if (state.mode === "long") {
      return (
        "Take a longer rest after " +
        state.sessions +
        " focus session" +
        (state.sessions === 1 ? "" : "s") +
        "."
      );
    }
    return "Work or study without distractions.";
  }

  function statusLabel() {
    if (state.status === "running") return "Running";
    if (state.status === "paused") return "Paused";
    return "Ready";
  }

  function startLabel() {
    if (state.status === "running") return "Pause";
    if (state.status === "paused") return "Resume";
    if (state.mode === "short") return "Start break";
    if (state.mode === "long") return "Start long break";
    return "Start";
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

  function saveSession(minutes) {
    let last = 0;
    try {
      last = Number(localStorage.getItem(SAVED_AT_KEY) || 0);
    } catch (error) {
      last = 0;
    }
    if (Date.now() - last < 4000) return;
    try {
      localStorage.setItem(SAVED_AT_KEY, String(Date.now()));
    } catch (error) {
      /* ignore */
    }

    const payload = {
      duration_minutes: minutes,
      course_id: state.courseId || null,
      started_at: new Date(Date.now() - minutes * 60000).toISOString(),
      source: "focus",
    };

    fetch("/focus/complete", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken(),
      },
      body: JSON.stringify(payload),
    })
      .then(function (response) {
        return response.ok ? response.json() : null;
      })
      .then(updateStats)
      .catch(function () {});
  }

  function updateStats(data) {
    if (!data) return;
    const today = document.getElementById("todayStudy");
    if (today && data.today_label) today.textContent = data.today_label;

    const streakFields = [
      ["streakValue", data.current_streak],
      ["currentStreak", data.current_streak],
      ["longestStreak", data.longest_streak],
    ];
    streakFields.forEach(function (pair) {
      const node = document.getElementById(pair[0]);
      if (node && pair[1] !== undefined) node.textContent = pair[1];
    });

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
  }

  function showAlarm(title, message) {
    if (el.overlay) {
      if (el.overlayTitle) el.overlayTitle.textContent = title;
      if (el.overlayText) el.overlayText.textContent = message;
      el.overlay.hidden = false;
    }
    if (window.IndexAudio) {
      const defaults = window.IndexAudio.defaults || {};
      window.IndexAudio.startAlarm(defaults.alarmSound, defaults.alarmVolume);
    }
  }

  function begin() {
    if (window.IndexAudio) window.IndexAudio.ensure();
    state.status = "running";
    state.total = phaseSeconds();
    state.remaining = state.total;
    state.endsAt = Date.now() + state.total * 1000;
    save();
    render();
  }

  function pause() {
    state.remaining = remainingNow();
    state.status = "paused";
    state.endsAt = 0;
    save();
    render();
  }

  function resume() {
    if (window.IndexAudio) window.IndexAudio.ensure();
    state.status = "running";
    state.endsAt = Date.now() + Math.max(1, state.remaining) * 1000;
    save();
    render();
  }

  function reset() {
    state.status = "idle";
    state.mode = "focus";
    state.focusDone = 0;
    state.endsAt = 0;
    state.total = phaseSeconds();
    state.remaining = state.total;
    save();
    syncInputs();
    render();
    if (window.IndexAudio) {
      window.IndexAudio.stopAlarm();
    }
    if (el.overlay) el.overlay.hidden = true;
  }

  function finishPhase() {
    if (completing) return;
    completing = true;

    const finishedMode = state.mode;
    const focusMinutes = state.focusMin;


    if (finishedMode === "focus") {
      state.focusDone = Math.min(state.sessions, state.focusDone + 1);
      const isLong = state.focusDone >= state.sessions;
      state.mode = isLong ? "long" : "short";
      state.status = "idle";
      state.endsAt = 0;
      state.total = phaseSeconds();
      state.remaining = state.total;
      save();
      render();
      const breakMinutes = isLong ? state.longMin : state.shortMin;
      showAlarm(
        "Focus session complete",
        "You focused for " +
          focusMinutes +
          " minute" +
          (focusMinutes === 1 ? "" : "s") +
          ". Time for a " +
          (isLong ? "long" : "short") +
          " break of " +
          breakMinutes +
          " minute" +
          (breakMinutes === 1 ? "" : "s") +
          "."
      );
      saveSession(focusMinutes);
    } else {
      const wasLong = finishedMode === "long";
      if (wasLong) state.focusDone = 0;
      state.mode = "focus";
      state.status = "idle";
      state.endsAt = 0;
      state.total = phaseSeconds();
      state.remaining = state.total;
      save();
      render();
      showAlarm(
        wasLong ? "Long break finished" : "Short break finished",
        wasLong
          ? "Cycle complete. Start a fresh set of focus sessions."
          : "Ready for your next focus session."
      );
    }

    completing = false;
  }

  function tick() {
    if (state.status !== "running") return;
    const seconds = remainingNow();
    render();
    if (seconds <= 0) finishPhase();
  }

  function renderContext() {
    let taskLabel = "No specific task";
    if (state.taskId && el.taskSelect) {
      const option = Array.from(el.taskSelect.options).find(function (item) {
        return item.value === state.taskId;
      });
      if (option) {
        taskLabel = option.dataset.title || option.textContent.trim();
      }
    }
    let courseLabel = "No course";
    if (state.courseId && el.courseSelect) {
      const option = Array.from(el.courseSelect.options).find(function (item) {
        return item.value === state.courseId;
      });
      if (option) {
        courseLabel = option.dataset.code || option.textContent.trim();
      }
    }
    if (el.contextTask) el.contextTask.textContent = taskLabel;
    if (el.contextCourse) el.contextCourse.textContent = courseLabel;
  }

  function renderDots() {
    if (!el.dots) return;
    el.dots.innerHTML = "";
    for (let index = 0; index < state.sessions; index += 1) {
      const dot = document.createElement("span");
      dot.className = "pomodoro-dot";
      if (index < state.focusDone) dot.classList.add("is-done");
      if (
        state.mode === "focus" &&
        index === state.focusDone &&
        state.status !== "idle"
      ) {
        dot.classList.add("is-current");
      }
      el.dots.appendChild(dot);
    }
  }

  function renderCycleLabel() {
    if (!el.cycleLabel) return;
    if (state.mode === "focus") {
      const position = Math.min(state.focusDone + 1, state.sessions);
      el.cycleLabel.textContent =
        "Focus session " +
        position +
        " of " +
        state.sessions +
        " before a long break";
    } else if (state.mode === "long") {
      el.cycleLabel.textContent =
        "Long break · " +
        state.focusDone +
        " of " +
        state.sessions +
        " focus sessions complete";
    } else {
      el.cycleLabel.textContent =
        "Short break · " +
        state.focusDone +
        " of " +
        state.sessions +
        " focus sessions complete";
    }
  }

  function render() {
    const seconds = remainingNow();
    const total = Math.max(1, state.total || phaseSeconds());
    const engaged = isEngaged();

    if (el.stage) {
      el.stage.dataset.phase = state.mode;
      el.stage.classList.toggle("is-engaged", engaged);
      el.stage.classList.toggle("is-running", state.status === "running");
    }
    if (el.display) el.display.textContent = format(seconds);
    if (el.phase) el.phase.textContent = phaseLabel();
    if (el.description) el.description.textContent = phaseDescription();
    if (el.status) el.status.textContent = statusLabel();
    if (el.progress) {
      el.progress.style.width =
        Math.min(100, Math.max(0, (1 - seconds / total) * 100)) + "%";
    }
    if (el.start) el.start.textContent = startLabel();
    if (el.reset) el.reset.hidden = !engaged;
    if (el.context) el.context.hidden = !engaged;
    el.collapsibles.forEach(function (node) {
      node.hidden = engaged;
    });

    renderContext();
    renderDots();
    renderCycleLabel();
  }

  function setSelectValue(select, value) {
    if (!select) return "";
    const target = String(value || "");
    const exists = Array.from(select.options).some(function (option) {
      return option.value === target;
    });
    select.value = exists ? target : "";
    return select.value;
  }

  function highlightTaskRows() {
    document.querySelectorAll(".focus-task").forEach(function (row) {
      const button = row.querySelector("[data-focus-task]");
      row.classList.toggle(
        "is-selected",
        Boolean(button && button.dataset.focusTask === String(state.taskId))
      );
    });
  }

  function syncInputs() {
    if (el.focusInput) el.focusInput.value = state.focusMin;
    if (el.shortInput) el.shortInput.value = state.shortMin;
    if (el.longInput) el.longInput.value = state.longMin;
    if (el.sessionsInput) el.sessionsInput.value = state.sessions;
    state.taskId = setSelectValue(el.taskSelect, state.taskId);
    state.courseId = setSelectValue(el.courseSelect, state.courseId);
    highlightTaskRows();
  }

  function updateSettingsFromInputs(normalize) {
    const fields = [
      ["focusInput", "focusMin"],
      ["shortInput", "shortMin"],
      ["longInput", "longMin"],
      ["sessionsInput", "sessions"],
    ];
    fields.forEach(function (pair) {
      const input = el[pair[0]];
      const key = pair[1];
      if (!input) return;
      const parsed = parseInt(input.value, 10);
      if (Number.isFinite(parsed)) {
        state[key] = clamp(parsed, LIMITS[key][0], LIMITS[key][1]);
      }
      if (normalize) input.value = state[key];
    });
    if (state.mode === "focus" && state.status === "idle" && state.focusDone === 0) {
      state.total = phaseSeconds();
      state.remaining = state.total;
    }
    save();
    render();
  }

  function onStartClick() {
    if (state.status === "running") {
      pause();
    } else if (state.status === "paused") {
      resume();
    } else {
      if (state.mode === "focus" && state.focusDone === 0) {
        updateSettingsFromInputs(true);
      }
      begin();
    }
  }

  function selectTaskCourseFromRow(button) {
    if (isEngaged()) return;
    const taskId = button.getAttribute("data-focus-task") || "";
    const courseId = button.getAttribute("data-focus-course") || "";
    if (el.taskSelect) {
      const option = Array.from(el.taskSelect.options).find(function (item) {
        return item.value === String(taskId);
      });
      if (option) el.taskSelect.value = option.value;
    }
    if (el.courseSelect) {
      const option = courseId
        ? Array.from(el.courseSelect.options).find(function (item) {
            return item.value === String(courseId);
          })
        : null;
      if (option) el.courseSelect.value = option.value;
    }
    state.taskId = el.taskSelect ? el.taskSelect.value : "";
    state.courseId = el.courseSelect ? el.courseSelect.value : "";
    save();
    render();
  }

  if (el.start) el.start.addEventListener("click", onStartClick);
  if (el.reset) el.reset.addEventListener("click", reset);

  if (el.dismiss) {
    el.dismiss.addEventListener("click", function () {
      if (window.IndexAudio) window.IndexAudio.stopAlarm();
      if (el.overlay) el.overlay.hidden = true;
    });
  }

  [el.focusInput, el.shortInput, el.longInput, el.sessionsInput].forEach(
    function (input) {
      if (!input) return;
      input.addEventListener("input", function () {
        updateSettingsFromInputs(false);
      });
      input.addEventListener("change", function () {
        updateSettingsFromInputs(true);
      });
    }
  );

  if (el.taskSelect) {
    el.taskSelect.addEventListener("change", function () {
      state.taskId = el.taskSelect.value || "";
      const option = el.taskSelect.selectedOptions[0];
      if (option && option.dataset.course && el.courseSelect) {
        const match = Array.from(el.courseSelect.options).find(function (item) {
          return item.value === option.dataset.course;
        });
        if (match) {
          el.courseSelect.value = match.value;
          state.courseId = match.value;
        }
      }
      save();
      render();
    });
  }

  if (el.courseSelect) {
    el.courseSelect.addEventListener("change", function () {
      state.courseId = el.courseSelect.value || "";
      save();
      renderContext();
    });
  }

  document.querySelectorAll("[data-focus-task]").forEach(function (button) {
    button.addEventListener("click", function () {
      selectTaskCourseFromRow(button);
    });
  });

  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) tick();
  });

  window.addEventListener("storage", function (event) {
    if (event.key !== KEY || !event.newValue) return;
    try {
      const next = JSON.parse(event.newValue);
      if (next && next.status === "idle" && state.status === "running") {
        state.status = "idle";
        if (MODES.indexOf(next.mode) !== -1) state.mode = next.mode;
        state.focusDone = clamp(
          Math.round(Number(next.focusDone) || 0),
          0,
          state.sessions
        );
        state.total = Number(next.total) || phaseSeconds();
        state.remaining = Number(next.remaining);
        if (!Number.isFinite(state.remaining)) state.remaining = state.total;
        render();
      }
    } catch (error) {
      /* ignore corrupt state */
    }
  });

  syncInputs();
  if (!isEngaged()) {
    state.total = phaseSeconds();
    state.remaining = state.total;
  }
  save();

  if (state.status === "running") {
    const seconds = remainingNow();
    if (seconds <= 0) {
      render();
      finishPhase();
    } else {
      render();
      }
  } else {
    render();
  }

  window.setInterval(tick, 500);
})();
