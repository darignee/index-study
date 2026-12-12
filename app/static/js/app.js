/* Shared UI helpers: confirmations, collapsible fields, flashcards,
   quiz builder, volume read-outs and small time-savers. */
(function () {
  "use strict";

  /* ---------- Custom destructive-action dialog ---------- */

  const dialog = document.getElementById("confirmDialog");
  const dialogTitle = document.getElementById("confirmTitle");
  const dialogText = document.getElementById("confirmText");
  const dialogNote = document.getElementById("confirmNote");
  const dialogAction = document.getElementById("confirmAction");
  const dialogIcon = document.getElementById("confirmIcon");
  const dialogIconWrap = document.getElementById("confirmIconWrap");
  let pendingForm = null;
  let lastFocused = null;

  function closeDialog() {
    if (!dialog) return;
    dialog.hidden = true;
    document.body.classList.remove("confirm-open");
    if (lastFocused && typeof lastFocused.focus === "function") {
      lastFocused.focus();
    }
    pendingForm = null;
  }

  function openDialog(form) {
    if (!dialog) return;
    pendingForm = form;
    lastFocused = document.activeElement;
    const danger = form.getAttribute("data-confirm-variant") === "danger";
    dialogTitle.textContent =
      form.getAttribute("data-confirm-title") ||
      (danger ? "Delete permanently?" : "Move to Recently Deleted?");
    dialogText.textContent =
      form.getAttribute("data-confirm") || "Are you sure you want to delete this?";
    dialogNote.textContent =
      form.getAttribute("data-confirm-note") ||
      (danger
        ? "This action cannot be undone."
        : "You can restore it later from Recently Deleted.");
    dialogAction.textContent =
      form.getAttribute("data-confirm-action") ||
      (danger ? "Delete Permanently" : "Move to Recently Deleted");
    dialogAction.className = "btn " + (danger ? "btn-danger" : "btn-primary");
    dialogIcon.className =
      "bi " + (form.getAttribute("data-confirm-icon") || "bi-trash3");
    dialogIconWrap.classList.toggle("is-danger", danger);
    dialog.hidden = false;
    document.body.classList.add("confirm-open");
    dialogAction.focus();
  }

  if (dialog) {
    document.addEventListener("submit", function (event) {
      const form = event.target;
      if (!(form instanceof HTMLFormElement)) return;
      if (!form.hasAttribute("data-confirm")) return;
      event.preventDefault();
      openDialog(form);
    });

    dialog.querySelectorAll("[data-confirm-cancel]").forEach(function (button) {
      button.addEventListener("click", closeDialog);
    });

    dialogAction.addEventListener("click", function () {
      if (!pendingForm) return;
      const form = pendingForm;
      pendingForm = null;
      dialog.hidden = true;
      document.body.classList.remove("confirm-open");
      HTMLFormElement.prototype.submit.call(form);
    });

    document.addEventListener("keydown", function (event) {
      if (dialog.hidden) return;
      if (event.key === "Escape") {
        event.preventDefault();
        closeDialog();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = dialog.querySelectorAll(
        "button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled])"
      );
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    });
  }

  /* Course resource type: link vs file upload. */
  document.querySelectorAll("[data-resource-kind]").forEach(function (select) {
    const form = select.closest("form");
    if (!form) return;
    function sync() {
      form.querySelectorAll("[data-resource-field]").forEach(function (field) {
        const active = field.getAttribute("data-resource-field") === select.value;
        field.hidden = !active;
        field.querySelectorAll("input").forEach(function (input) {
          input.required = active && input.type !== "file";
        });
      });
    }
    select.addEventListener("change", sync);
    sync();
  });

  /* Flashcard viewer. The page injects its card data after this script,
     so wiring waits for DOMContentLoaded. */
  function setupFlashcards() {
    const card = document.getElementById("flashcard");
    if (!card || !Array.isArray(window.FLASHCARDS) || !window.FLASHCARDS.length) return;
    const fronts = window.FLASHCARDS;
    const backs = window.FLASHCARD_BACKS || [];
    const ids = window.FLASHCARD_IDS || [];
    const frontEl = document.getElementById("cardFront");
    const backEl = document.getElementById("cardBack");
    const counter = document.getElementById("cardCounter");
    const prev = document.getElementById("cardPrev");
    const next = document.getElementById("cardNext");
    let index = 0;
    const reviewed = new Set();

    function recordReview(nextIndex) {
      const cardId = ids[nextIndex];
      if (!cardId || reviewed.has(cardId)) return;
      reviewed.add(cardId);
      const meta = document.querySelector('meta[name="csrf-token"]');
      const token = meta ? meta.getAttribute("content") : "";
      fetch("/quizzes/flashcards/" + cardId + "/review", {
        method: "POST",
        headers: { "X-CSRF-Token": token },
      }).catch(function () {});
    }

    function show(nextIndex, flip) {
      index = (nextIndex + fronts.length) % fronts.length;
      frontEl.textContent = fronts[index];
      backEl.textContent = backs[index] || "";
      card.classList.toggle("is-flipped", Boolean(flip));
      if (counter) {
        counter.textContent = "Card " + (index + 1) + " of " + fronts.length;
      }
      recordReview(index);
    }

    function flip() {
      card.classList.toggle("is-flipped");
      recordReview(index);
    }

    card.addEventListener("click", flip);
    card.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        flip();
      }
      if (event.key === "ArrowRight") show(index + 1);
      if (event.key === "ArrowLeft") show(index - 1);
    });
    if (prev) prev.addEventListener("click", function () { show(index - 1); });
    if (next) next.addEventListener("click", function () { show(index + 1); });
    show(0, false);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", setupFlashcards);
  } else {
    setupFlashcards();
  }

  /* Quiz builder: clone a blank question block. */
  const builder = document.getElementById("quizQuestions");
  const template = document.getElementById("questionTemplate");
  if (builder && template) {
    const addButton = document.getElementById("addQuestion");
    const blank = template.content.querySelector(".quiz-question");

    function renumber() {
      builder.querySelectorAll(".quiz-question").forEach(function (block, position) {
        const label = block.querySelector(".quiz-question-num");
        if (label) label.textContent = "Question " + (position + 1);
      });
    }

    function addQuestion() {
      const clone = blank.cloneNode(true);
      clone.querySelectorAll("input, textarea").forEach(function (input) {
        if (input.type !== "button") input.value = "";
      });
      clone.querySelectorAll("select").forEach(function (select) { select.value = "0"; });
      const remove = clone.querySelector(".remove-question");
      if (remove) {
        remove.addEventListener("click", function () {
          if (builder.querySelectorAll(".quiz-question").length > 1) {
            clone.remove();
            renumber();
          }
        });
      }
      builder.appendChild(clone);
      renumber();
      const first = clone.querySelector("textarea, input[type='text']");
      if (first) first.focus();
    }

    if (addButton) addButton.addEventListener("click", addQuestion);
    builder.querySelectorAll(".remove-question").forEach(function (button) {
      button.addEventListener("click", function () {
        if (builder.querySelectorAll(".quiz-question").length > 1) {
          button.closest(".quiz-question").remove();
          renumber();
        }
      });
    });
    renumber();
  }

  /* Volume read-outs. */
  [["alarmVolume", "alarmVolumeOut"], ["ambientVolume", "ambientVolumeOut"], ["bgMusicVolume", "bgMusicVolumeOut"]].forEach(
    function (pair) {
      const input = document.getElementById(pair[0]);
      const output = document.getElementById(pair[1]);
      if (!input || !output) return;
      input.addEventListener("input", function () {
        output.textContent = input.value + "%";
      });
    }
  );

  /* Simple elapsed-time counter on quizzes. */
  const quizTimer = document.querySelector("[data-quiz-timer]");
  if (quizTimer) {
    const start = Date.now();
    const field = document.querySelector("[data-quiz-duration]");
    const render = function () {
      const total = Math.round((Date.now() - start) / 1000);
      const minutes = String(Math.floor(total / 60)).padStart(2, "0");
      const seconds = String(total % 60).padStart(2, "0");
      quizTimer.textContent = minutes + ":" + seconds;
    };
    render();
    setInterval(render, 1000);
    const form = quizTimer.closest("form") || document.querySelector("[data-quiz-form]");
    if (form && field) {
      form.addEventListener("submit", function () {
        field.value = Math.round((Date.now() - start) / 1000);
      });
    }
  }

  /* Fade flash messages out after a while. */
  document.querySelectorAll(".flash-stack .alert").forEach(function (alert) {
    setTimeout(function () {
      if (window.bootstrap && bootstrap.Alert) {
        bootstrap.Alert.getOrCreateInstance(alert).close();
      }
    }, 7000);
  });
})();
