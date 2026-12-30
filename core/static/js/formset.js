/* Add and delete lines of a Django formset. A deleted line is hidden and its DELETE box ticked,
   not removed: the form numbers stay continuous and Django skips it. */
(function () {
  "use strict";
  document.querySelectorAll("[data-formset]").forEach(function (box) {
    function field(name) { return document.getElementById("id_" + box.dataset.formset + "-" + name); }
    var rows = box.querySelector("[data-rows]"), add = box.querySelector("[data-add-row]");
    var total = field("TOTAL_FORMS");
    var min = Number(field("MIN_NUM_FORMS").value), max = Number(field("MAX_NUM_FORMS").value);
    function live() { return rows.querySelectorAll("[data-row]:not(.d-none)"); }
    function refresh() {
      var count = live().length;
      add.disabled = count >= max;
      live().forEach(function (row) { row.querySelector("[data-delete-row]").disabled = count <= min; });
    }
    add.addEventListener("click", function () {
      var n = Number(total.value);
      var html = box.querySelector("template").innerHTML.replaceAll("__prefix__", n);
      rows.insertAdjacentHTML("beforeend", html);
      total.value = n + 1;
      refresh();
      rows.lastElementChild.dispatchEvent(new CustomEvent("formset:added", {bubbles: true}));
    });
    rows.addEventListener("click", function (event) {
      var button = event.target.closest("[data-delete-row]");
      if (!button) return;
      var row = button.closest("[data-row]");
      row.querySelector('input[name$="-DELETE"]').checked = true;
      row.classList.add("d-none");
      refresh();
      add.focus();
    });
    refresh();
  });
})();
