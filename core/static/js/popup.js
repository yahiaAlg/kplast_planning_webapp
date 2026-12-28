/* Popups that an outside click cannot close (FS §10.2). Without this script the dialog shows in
   the page. Escape is ignored; only a [data-dismiss] button closes one. Enter in a field does
   not submit, so saving a new codification is always a deliberate click. */
(function () {
  "use strict";
  document.querySelectorAll("dialog[data-popup]").forEach(function (d) {
    if (!d.showModal) return;
    var dismissed = false;
    d.removeAttribute("open");
    d.setAttribute("closedby", "none");
    d.showModal();
    d.addEventListener("cancel", function (e) { e.preventDefault(); });
    d.addEventListener("close", function () { if (!dismissed) d.showModal(); });
    d.querySelectorAll("[data-dismiss]").forEach(function (b) {
      b.addEventListener("click", function () { dismissed = true; d.close(); });
    });
    d.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && e.target.tagName === "INPUT") e.preventDefault();
    });
    var first = d.querySelector("[data-default]");
    if (first) first.focus({preventScroll: true});
    d.scrollTop = 0;
  });
})();
