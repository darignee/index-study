/* Personal notes editor: lightweight rich-text toolbar and autosave. */
(function () {
  "use strict";

  const editor = document.getElementById("noteContent");
  const hidden = document.getElementById("noteContentInput");
  const form = document.getElementById("noteForm");
  if (!editor || !hidden || !form) return;

  const status = document.getElementById("noteSaveStatus");
  const titleInput = document.getElementById("noteTitle");
  const autosaveUrl = form.getAttribute("data-autosave-url") || "";

  function sync() {
    hidden.value = editor.innerHTML;
  }

  function token() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  document.querySelectorAll("[data-note-command]").forEach(function (button) {
    button.addEventListener("click", function () {
      const command = button.getAttribute("data-note-command");
      const value = button.getAttribute("data-note-value") || null;
      editor.focus();
      if (command === "createLink") {
        const url = window.prompt("Link URL", "https://");
        if (!url) return;
        document.execCommand("createLink", false, url);
      } else if (command === "checklist") {
        document.execCommand(
          "insertHTML",
          false,
          '<div class="note-check"><input type="checkbox" disabled> New checklist item</div>'
        );
      } else {
        document.execCommand(command, false, value);
      }
      sync();
      scheduleSave();
    });
  });

  let timer = null;
  function scheduleSave() {
    if (!autosaveUrl) return;
    if (status) status.textContent = "Saving…";
    if (timer) window.clearTimeout(timer);
    timer = window.setTimeout(autosave, 1200);
  }

  function autosave() {
    if (!autosaveUrl) return;
    sync();
    fetch(autosaveUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": token(),
      },
      body: JSON.stringify({
        title: titleInput ? titleInput.value : "",
        content: editor.innerHTML,
      }),
    })
      .then(function (response) {
        return response.ok ? response.json() : null;
      })
      .then(function (data) {
        if (status && data && data.ok) {
          status.textContent = "Saved " + data.updated_at;
        }
      })
      .catch(function () {
        if (status) status.textContent = "Could not autosave";
      });
  }

  editor.addEventListener("input", function () {
    sync();
    scheduleSave();
  });

  form.addEventListener("submit", function () {
    sync();
  });

  sync();
})();
