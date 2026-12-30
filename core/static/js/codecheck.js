/* Live code check while typing (FS §5.7, update 3.5). The server decides again on submit; this
   only shows what it will say. An incomplete or invalid set (400) shows nothing.
   An exact match fills the empty soudure values and marks them; a new codification says what
   was looked for and offers to create it. */
(function () {
  "use strict";
  var box = document.getElementById("live-check"), form = document.getElementById("dimensions");
  if (!box || !form || !window.fetch) return;
  var timer, turn = 0;
  function line(tag, text) { var n = document.createElement(tag); n.textContent = text; box.appendChild(n); return n; }

  function unmark(input) {
    delete input.dataset.auto;
    var note = input.parentNode.querySelector(".auto-note");
    if (note) note.remove();
  }
  // Values filled by a match answered the previous input: they go when it changes.
  function drop() {
    [].forEach.call(form.querySelectorAll("[data-auto]"), function (input) { input.value = ""; unmark(input); });
  }
  function fill(report) {
    Object.keys(report.fill || {}).forEach(function (name) {
      var input = form.elements[name];
      // never a box holding a value, being typed in, or emptied by hand
      if (!input || input.value.trim() || input === document.activeElement || input.dataset.hand) return;
      input.value = report.fill[name];
      input.dataset.auto = "1";
      var note = input.parentNode.appendChild(document.createElement("div"));
      note.className = "auto-note form-text";
      note.textContent = "Rempli automatiquement d’après " + (report.entry.code || "l’entrée trouvée") + ".";
    });
  }

  function show(report) {
    box.textContent = "";
    box.className = "alert alert-" + (report.kind === "match" ? "success" : "warning");
    line("strong", report.title);
    line("div", report.message);
    if (report.searched) line("div", "Recherché : " + report.searched);
    if (report.entry) line("div", (report.entry.code || "Sans code") + " · " + report.entry.designation);
    report.differences.concat(report.hints, report.notices).forEach(function (x) { line("div", x.message); });
    if (report.can_create) {  // goes on to the check and confirmation steps, like "Vérifier"
      var create = line("button", "Créer cette entrée");
      create.className = "btn btn-primary mt-2";
    }
    box.hidden = false;
  }
  function check() {
    var mine = ++turn, data = new FormData(form);
    if (box.dataset.material) data.append("material", box.dataset.material);
    fetch(box.dataset.url, {method: "POST", body: data, credentials: "same-origin"})
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (report) {
        if (mine !== turn) return;
        if (!report) { box.hidden = true; return; }
        show(report);
        fill(report);
      })
      .catch(function () { if (mine === turn) box.hidden = true; });
  }
  function schedule() {
    ++turn;
    box.hidden = true;
    clearTimeout(timer);
    timer = setTimeout(check, 400);
  }
  form.addEventListener("input", function (e) {
    if (e.target.dataset.auto) unmark(e.target);  // now typed
    else drop();
    e.target.dataset.hand = "1";
    schedule();
  });
  form.addEventListener("recheck", function () { drop(); schedule(); });
  if (form.elements.diameter && form.elements.diameter.value) check();
})();
