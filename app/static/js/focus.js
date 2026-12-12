/* Focus Mode helpers. Timer behaviour itself lives in timer.js. */
(function () {
  "use strict";

  const course = document.getElementById("timerCourse");
  const task = document.getElementById("focusTask");
  const minutes = document.getElementById("studyMinutes");

  function selectCourse(courseId) {
    if (!course || !courseId) return;
    const option = Array.from(course.options).find(function (item) {
      return item.value === String(courseId);
    });
    if (!option) return;
    course.value = option.value;
    course.dispatchEvent(new Event("change", { bubbles: true }));
  }

  if (task) {
    task.addEventListener("change", function () {
      const option = task.selectedOptions[0];
      if (option && option.dataset.course) {
        selectCourse(option.dataset.course);
      }
    });
  }

  document.querySelectorAll("[data-focus-task]").forEach(function (button) {
    button.addEventListener("click", function () {
      const taskId = button.getAttribute("data-focus-task");
      const courseId = button.getAttribute("data-focus-course");
      if (task && taskId) {
        const option = Array.from(task.options).find(function (item) {
          return item.value === taskId;
        });
        if (option) task.value = option.value;
      }
      selectCourse(courseId);
      document.querySelectorAll(".focus-task").forEach(function (row) {
        row.classList.remove("is-selected");
      });
      const row = button.closest(".focus-task");
      if (row) row.classList.add("is-selected");
    });
  });

  document.querySelectorAll("[data-focus-preset]").forEach(function (button) {
    button.addEventListener("click", function () {
      if (!minutes) return;
      minutes.value = button.getAttribute("data-focus-preset");
      minutes.dispatchEvent(new Event("input", { bubbles: true }));
      document.querySelectorAll("[data-focus-preset]").forEach(function (item) {
        item.classList.toggle("is-active", item === button);
      });
    });
  });
})();
