/* Live code check while typing (FS §5.7). The server decides again at step 3; this only shows
   what it will say. An incomplete or invalid set (400) shows nothing. */
(function () {
  "use strict";
  var box = document.getElementById("live-check"), form = document.getElementById("dimensions");
  if (!box || !form || !window.fetch) return;
  var timer, turn = 0;
  function line(tag, text) { var n = document.createElement(tag); n.textContent = text; box.appendChild(n); return n; }
  function show(report) {
    box.textContent = "";
    box.className = "alert alert-" + (report.kind === "match" ? "success" : "warning");
    line("strong", report.title);
    line("div", report.message);
    if (report.entry) line("div", (report.entry.code || "Sans code") + " · " + report.entry.designation);
    report.differences.concat(report.hints, report.notices).forEach(function (x) { line("div", x.message); });
    box.hidden = false;
  }
  function check() {
    var mine = ++turn, data = new FormData(form);
    data.append("material", box.dataset.material);
    fetch(box.dataset.url, {method: "POST", body: data, credentials: "same-origin"})
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (report) {
        if (mine !== turn) return;
        if (report) show(report); else box.hidden = true;
      })
      .catch(function () { if (mine === turn) box.hidden = true; });
  }
  form.addEventListener("input", function () {
    ++turn; box.hidden = true; clearTimeout(timer); timer = setTimeout(check, 400);
  });
  if (form.elements.diameter && form.elements.diameter.value) check();
})();
