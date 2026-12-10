/* Shared UI helpers: confirmations, collapsible fields, flashcards,
   quiz builder, volume read-outs and small time-savers. */
(function () {
  "use strict";

  /* Ask before destructive POSTs. */
  document.addEventListener("submit", function (event) {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    const message = form.getAttribute("data-confirm");
    if (message && !window.confirm(message)) {
      event.preventDefault();
    }
  });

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
    const frontEl = document.getElementById("cardFront");
    const backEl = document.getElementById("cardBack");
    const counter = document.getElementById("cardCounter");
    const prev = document.getElementById("cardPrev");
    const next = document.getElementById("cardNext");
    let index = 0;

    function show(nextIndex, flip) {
      index = (nextIndex + fronts.length) % fronts.length;
      frontEl.textContent = fronts[index];
      backEl.textContent = backs[index] || "";
      card.classList.toggle("is-flipped", Boolean(flip));
      if (counter) {
        counter.textContent = "Card " + (index + 1) + " of " + fronts.length;
      }
    }

    function flip() {
      card.classList.toggle("is-flipped");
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
  [["alarmVolume", "alarmVolumeOut"], ["ambientVolume", "ambientVolumeOut"]].forEach(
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
