/* One-question-at-a-time practice exam experience with optional countdown. */
(function () {
  "use strict";

  const form = document.getElementById("practiceForm");
  if (!form) return;

  const config = window.INDEX_PRACTICE || {};
  const questions = Array.from(form.querySelectorAll("[data-practice-question]"));
  const review = document.getElementById("practiceReview");
  const timerEl = document.getElementById("practiceTimer");
  const counterEl = document.getElementById("practiceCounter");
  const progressEl = document.getElementById("practiceProgress");
  const prevButton = document.getElementById("practicePrev");
  const nextButton = document.getElementById("practiceNext");
  const reviewButton = document.getElementById("practiceReviewButton");
  const durationField = document.getElementById("practiceDuration");
  const start = Date.now();
  let index = 0;
  let submitted = false;

  function answerFor(question) {
    const checked = question.querySelector("input[type=radio]:checked");
    return checked ? Number(checked.value) : null;
  }

  function render() {
    questions.forEach(function (question, position) {
      question.hidden = position !== index;
    });
    if (counterEl) counterEl.textContent = "Question " + (index + 1) + " of " + questions.length;
    if (progressEl) {
      progressEl.style.width = ((index + 1) / questions.length) * 100 + "%";
    }
    if (prevButton) prevButton.disabled = index === 0;
    if (nextButton) {
      nextButton.textContent = index === questions.length - 1 ? "Review answers" : "Next";
    }
    if (review) review.hidden = true;
  }

  function renderReview() {
    if (!review) {
      submit();
      return;
    }
    questions.forEach(function (question) { question.hidden = true; });
    const list = review.querySelector("[data-review-list]");
    if (list) {
      list.innerHTML = "";
      questions.forEach(function (question, position) {
        const answer = answerFor(question);
        const row = document.createElement("button");
        row.type = "button";
        row.className = "practice-review-row" + (answer === null ? " is-missing" : "");
        const prompt = question.getAttribute("data-prompt") || "Question " + (position + 1);
        row.innerHTML =
          '<span class="practice-review-index">' + (position + 1) + "</span>" +
          '<span class="practice-review-text"></span>' +
          '<span class="practice-review-state">' +
          (answer === null ? "No answer" : "Answered") +
          "</span>";
        row.querySelector(".practice-review-text").textContent = prompt;
        row.addEventListener("click", function () {
          index = position;
          render();
        });
        list.appendChild(row);
      });
    }
    review.hidden = false;
    if (counterEl) counterEl.textContent = "Review before submitting";
    if (progressEl) progressEl.style.width = "100%";
  }

  function submit() {
    if (submitted) return;
    submitted = true;
    if (durationField) {
      durationField.value = Math.round((Date.now() - start) / 1000);
    }
    form.submit();
  }

  if (prevButton) {
    prevButton.addEventListener("click", function () {
      if (index > 0) {
        index -= 1;
        render();
      }
    });
  }

  if (nextButton) {
    nextButton.addEventListener("click", function () {
      if (index < questions.length - 1) {
        index += 1;
        render();
      } else {
        renderReview();
      }
    });
  }

  if (reviewButton) {
    reviewButton.addEventListener("click", renderReview);
  }

  const submitButton = document.getElementById("practiceSubmit");
  if (submitButton) {
    submitButton.addEventListener("click", function (event) {
      event.preventDefault();
      submit();
    });
  }

  const limit = Number(config.timeLimitMinutes || 0);
  if (limit > 0 && timerEl) {
    const deadline = Date.now() + limit * 60000;
    const tick = function () {
      const remaining = Math.max(0, Math.round((deadline - Date.now()) / 1000));
      const minutes = String(Math.floor(remaining / 60)).padStart(2, "0");
      const seconds = String(remaining % 60).padStart(2, "0");
      timerEl.textContent = minutes + ":" + seconds;
      timerEl.classList.toggle("is-low", remaining <= 60);
      if (remaining <= 0 && !submitted) {
        submit();
      }
    };
    tick();
    window.setInterval(tick, 500);
  }

  questions.forEach(function (question) {
    question.querySelectorAll("input[type=radio]").forEach(function (input) {
      input.addEventListener("change", function () {
        question.classList.add("is-answered");
      });
    });
  });

  render();
})();
