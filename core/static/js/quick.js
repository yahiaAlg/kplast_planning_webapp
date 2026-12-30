/* + beside a select: the record's form in a popup; the new record is selected on return.
   Without this script the + is a plain link to the full form. A script that caches a select's
   options cancels the "quick:added" event and selects the value itself. */
(function () {
  "use strict";
  var dialog, body, heading, target, url;
  function build() {
    dialog = document.createElement("dialog");
    dialog.className = "popup quick-popup";
    dialog.innerHTML = '<div class="d-flex align-items-center mb-3"><h2 class="me-auto mb-0"></h2>' +
      '<button type="button" class="btn-close" data-quick-close aria-label="Fermer"></button></div><div></div>';
    heading = dialog.querySelector("h2");
    body = dialog.lastElementChild;
    dialog.addEventListener("click", function (e) {
      if (e.target.closest("[data-quick-close]")) dialog.close();
    });
    dialog.addEventListener("submit", submit);
    document.body.appendChild(dialog);
  }
  function show(html) {
    body.innerHTML = html;
    window.enhanceFields(body);
    var first = body.querySelector("input:not([type=hidden]),select,textarea");
    if (first) first.focus();
  }
  function fail() {
    var p = document.createElement("p");
    p.className = "text-danger";
    p.textContent = "La demande a échoué. Vérifiez la connexion et vos droits, puis réessayez.";
    body.prepend(p);
  }
  function submit(e) {
    e.preventDefault();
    var button = body.querySelector("form .btn-primary");
    button.disabled = true;
    fetch(url, {method: "POST", body: new FormData(e.target), headers: {"X-Requested-With": "fetch"}})
      .then(function (r) {
        if (r.status === 400) return r.text().then(show);
        if (!r.ok || r.redirected) throw new Error(r.status);
        return r.json().then(add);
      })
      .catch(function () { button.disabled = false; fail(); });
  }
  function add(item) {
    // every select fed by the same list gets the option (format parts, demand rows)
    // templates too: lines added later must offer the new record
    var templates = Array.from(document.querySelectorAll("template"), function (t) { return t.content; });
    [document].concat(templates).forEach(function (scope) {
     scope.querySelectorAll('[data-quick="' + url + '"]').forEach(function (link) {
      var select = scope.getElementById(link.dataset.target);
      if (!select) return;
      var option = new Option(item.label, item.value);
      Object.keys(item.attrs).forEach(function (k) { option.setAttribute(k, item.attrs[k]); });
      select.add(option);
      var event = new CustomEvent("quick:added", {bubbles: true, cancelable: true,
        detail: {option: option, chosen: select === target}});
      if (select.dispatchEvent(event) && select === target) {
        option.selected = true;
        select.dispatchEvent(new Event("change", {bubbles: true}));
      }
     });
    });
    dialog.close();
    if (target) target.focus();
  }
  document.addEventListener("click", function (e) {
    var link = e.target.closest("a[data-quick]");
    if (!link || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (!window.HTMLDialogElement) return;
    e.preventDefault();
    if (!dialog) build();
    url = link.dataset.quick;
    target = document.getElementById(link.dataset.target);
    heading.textContent = link.dataset.title;
    body.textContent = "Chargement…";
    dialog.showModal();
    fetch(url, {headers: {"X-Requested-With": "fetch"}})
      .then(function (r) {
        if (!r.ok || r.redirected) throw new Error(r.status);
        return r.text().then(show);
      })
      .catch(function () { body.textContent = ""; fail(); });
  });
})();
