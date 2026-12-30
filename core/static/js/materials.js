/* Wizard step 1: the article list follows the four filters as they are typed (update 3.5).
   One answer is selected; a choice made by hand is kept while it still answers. Without this
   script "Filtrer" does the narrowing, and the server checks the choice on submit anyway. */
(function () {
  "use strict";
  var filters = document.getElementById("material-filter"), box = document.getElementById("material-found");
  var select = document.getElementById("id_material");
  if (!filters || !box || !select || !window.fetch) return;
  var sizes = [filters.elements.thickness, filters.elements.width];
  var empty = select.options[0].cloneNode(true);
  var timer, turn = 0, auto = false;  // auto: the selected article was chosen by this script

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }
  function alertBox(kind, message) {
    box.textContent = "";
    var alert = box.appendChild(make("div", "alert alert-" + kind + " mt-2 mb-0"));
    alert.appendChild(make("div", "", message));
    return alert;
  }
  function actions(alert) { return alert.appendChild(make("div", "d-flex flex-wrap align-items-center gap-2 mt-2")); }
  // "0", "0,0" or "12," are on their way to a value
  function unfinished() {
    return sizes.some(function (input) { return /^0+([.,]0*)?$|[.,]$/.test(input.value.trim()); });
  }

  function pick(pair) {
    filters.elements.thickness.value = pair.thickness;
    filters.elements.width.value = pair.width;
    search();
    select.focus();
  }

  function show(found) {
    var kept = auto ? "" : select.value;
    var options = found.materials.map(function (m) { return new Option(m.label, m.value); });
    select.replaceChildren.apply(select, [empty.cloneNode(true)].concat(options));
    var offered = options.some(function (o) { return o.value === kept; });
    if (found.match) {
      select.value = found.match;
      auto = String(found.match) !== kept;
    } else {
      select.value = offered ? kept : "";
      auto = false;
    }
    box.textContent = "";
    if (!found.message) return;
    var alert = alertBox(found.match ? "success" : found.materials.length ? "info" : "warning", found.message);
    if (found.closest.length) {
      var near = actions(alert);
      near.appendChild(make("span", "", "Tailles les plus proches :"));
      found.closest.forEach(function (pair) {
        var button = near.appendChild(make("button", "btn btn-outline-secondary", pair.label));
        button.type = "button";
        button.addEventListener("click", function () { pick(pair); });
      });
    }
    if (found.add) {
      // same hooks as the + beside the select (quick.js); a plain link to the form otherwise
      var link = actions(alert).appendChild(make("a", "btn btn-outline-secondary"));
      link.href = found.add.page;
      link.dataset.quick = found.add.popup;
      link.dataset.target = select.id;
      link.dataset.title = "Ajouter : Matière première";
      link.appendChild(make("i", "bx bx-plus")).setAttribute("aria-hidden", "true");
      link.appendChild(document.createTextNode(" Ajouter cette matière"));
    }
  }

  function search() {
    var mine = ++turn;
    if (unfinished()) return;
    fetch(box.dataset.url + "?" + new URLSearchParams(new FormData(filters)), {credentials: "same-origin"})
      .then(function (r) { return r.ok || r.status === 400 ? r.json() : null; })
      .then(function (found) {
        if (mine !== turn || !found) return;
        if (found.error) alertBox("warning", found.error.message); else show(found);
      })
      .catch(function () {});  // offline or signed out: "Filtrer" still works
  }

  filters.addEventListener("input", function () {
    ++turn;
    clearTimeout(timer);
    box.textContent = "";
    if (auto) { select.value = ""; auto = false; }  // it answered the previous values
    timer = setTimeout(search, 300);
  });
  select.addEventListener("change", function () { auto = false; });
  select.addEventListener("quick:added", function (e) {
    ++turn;
    clearTimeout(timer);
    auto = false;
    alertBox("success", "Matière ajoutée et sélectionnée : " + e.detail.option.textContent);
  });
  // also after "Filtrer" or the back button, when the boxes are already filled
  window.addEventListener("pageshow", function () {
    if ([].some.call(filters.elements, function (f) { return f.name && f.value.trim(); })) search();
  });
})();
