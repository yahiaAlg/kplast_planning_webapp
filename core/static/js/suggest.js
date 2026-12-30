/* Entries proposed under the dimension being typed (update 3.5). Picking one fills the empty
   boxes; a box holding another value is listed with a button to replace it. */
(function () {
  "use strict";
  var form = document.getElementById("dimensions"), panel = document.getElementById("picked");
  var check = document.getElementById("live-check");
  if (!form || !form.dataset.suggest || !panel || !window.fetch) return;
  var list = make("ul", "suggest-list"), anchor = make("div", "suggest-anchor");
  var status = make("div", "visually-hidden");
  var owner = null, items = [], active = -1, turn = 0, timer, picked = null;
  list.id = "suggestions";
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", "Entrées proposées");
  list.hidden = true;
  anchor.appendChild(list);
  status.setAttribute("role", "status");
  form.appendChild(status);

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }
  function point(value) { return String(value).trim().replace(",", "."); }
  function same(a, b) {
    var x = point(a), y = point(b);
    return x === y || (x !== "" && y !== "" && Number(x) === Number(y));
  }

  function close() {
    ++turn;
    clearTimeout(timer);
    list.hidden = true;
    items = [];
    active = -1;
    if (owner) {
      owner.setAttribute("aria-expanded", "false");
      owner.removeAttribute("aria-activedescendant");
    }
  }
  function highlight(i) {
    active = i;
    [].forEach.call(list.children, function (li, n) { li.setAttribute("aria-selected", String(n === i)); });
    owner.setAttribute("aria-activedescendant", "suggestion-" + i);
    list.children[i].scrollIntoView({block: "nearest"});
  }
  function show(found) {
    items = found.suggestions;
    active = -1;
    list.replaceChildren();
    items.forEach(function (s, i) {
      var li = list.appendChild(make("li", ""));
      li.id = "suggestion-" + i;
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", "false");
      li.appendChild(make("strong", "", s.code + " · " + s.designation));
      li.appendChild(make("div", "", s.values));
      if (s.differs.length) li.appendChild(make("div", "suggest-differs", s.differs.join(" · ")));
      li.addEventListener("click", function () { pick(s); });
    });
    if (!items.length) {
      if (!found.message) return close();
      list.appendChild(make("li", "suggest-none", found.message)).setAttribute("role", "presentation");
    }
    list.hidden = false;
    owner.setAttribute("aria-expanded", "true");
    owner.removeAttribute("aria-activedescendant");
    status.textContent = items.length ? items.length + " entrée(s) proposée(s)" : found.message;
    list.scrollIntoView({block: "nearest"});  // on a phone the box is often at the bottom
  }

  function search(input) {
    var mine = ++turn, data = new FormData(form);
    data.append("field", input.name);
    if (check.dataset.material) data.append("material", check.dataset.material);
    fetch(form.dataset.suggest, {method: "POST", body: data, credentials: "same-origin"})
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (found) {
        if (mine === turn && found && document.activeElement === input) show(found);
      })
      .catch(function () {});  // offline or signed out: the screen works without
  }
  function open(input) {
    close();
    owner = input;
    input.parentNode.insertBefore(anchor, input.nextSibling);
    if (input.value.trim()) timer = setTimeout(search, 200, input);
  }

  // A box filled here is no longer one filled by an exact match.
  function set(input, value) {
    delete input.dataset.auto;
    var note = input.parentNode.querySelector(".auto-note");
    if (note) note.remove();
    input.value = value;
    input.dispatchEvent(new Event("change", {bubbles: true}));  // shows the fields that apply
  }
  function words(input, value) {
    if (input.tagName !== "SELECT") return value;
    var option = [].find.call(input.options, function (o) { return o.value === value; });
    return option ? option.textContent : value;
  }

  function render() {
    panel.hidden = !picked;
    panel.textContent = "";
    if (!picked) return;
    panel.appendChild(make("strong", "", "Entrée choisie : " + picked.code + " · " + picked.designation));
    var differs = 0;
    Object.keys(picked.fill).forEach(function (name) {
      var input = form.elements[name], known = picked.fill[name];
      if (!input || !input.value.trim() || same(input.value, known)) return;
      var field = input.closest("[data-name]");
      if (field && field.hidden) return;
      differs++;
      var row = panel.appendChild(make("div", "suggest-row"));
      var label = input.labels[0].textContent;
      row.appendChild(make("span", "", label + " : saisi " + words(input, input.value) +
        ", enregistré " + words(input, known)));
      var button = row.appendChild(make("button", "btn btn-outline-secondary", "Remplacer"));
      button.type = "button";
      button.setAttribute("aria-label", "Remplacer " + label + " par " + words(input, known));
      button.addEventListener("click", function () {
        set(input, known);
        render();
        form.dispatchEvent(new Event("recheck"));
      });
    });
    picked.imposed.forEach(function (text) { panel.appendChild(make("div", "", text)); });
    if (!differs) panel.appendChild(make("div", "", "Les champs vides sont remplis d’après cette entrée."));
  }

  function pick(s) {
    var typing = owner, text = point(typing.value);
    close();
    Object.keys(s.fill).forEach(function (name) {
      var input = form.elements[name], known = s.fill[name];
      if (!input) return;
      var empty = !input.value.trim() || input.dataset.auto ||
        (name === "margin_mode" && input.value === "none" && !input.dataset.hand);
      // the box being typed in is completed when the text begins the value
      var completes = input === typing && point(known).indexOf(text) === 0;
      if (empty || completes) set(input, known);
    });
    picked = s;
    render();
    form.dispatchEvent(new Event("recheck"));
  }

  ["flan_height", "flan_length", "diameter", "can_height", "sheet_length"].forEach(function (name) {
    var input = form.elements[name];
    if (!input) return;
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-controls", list.id);
    input.setAttribute("aria-expanded", "false");
    input.addEventListener("input", function () { open(input); });
    input.addEventListener("focus", function () { open(input); });
    input.addEventListener("click", function () { if (list.hidden) open(input); });
    input.addEventListener("blur", close);
    input.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (list.hidden) open(input);
        else if (items.length) {
          var down = e.key === "ArrowDown";
          highlight(active < 0 ? (down ? 0 : items.length - 1) : (active + (down ? 1 : -1) + items.length) % items.length);
        }
      } else if (e.key === "Enter" && !list.hidden && active >= 0) {
        e.preventDefault();  // without a choice, Enter submits as before
        pick(items[active]);
      } else if (e.key === "Escape" && !list.hidden) {
        e.preventDefault();
        close();
      }
    });
  });
  // the box keeps the focus while the list is clicked or tapped
  list.addEventListener("mousedown", function (e) { e.preventDefault(); });
  form.addEventListener("input", render);
})();
