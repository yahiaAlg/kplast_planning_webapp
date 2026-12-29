/* Product → sheet → strategy: each list only offers what fits the choice above it. */
(function () {
  "use strict";
  var data = JSON.parse(document.getElementById("compat").textContent);
  var product = document.getElementById("id_product"), sheet = document.getElementById("id_sheet");
  var strategy = document.getElementById("id_strategy"), unit = document.getElementById("id_unit");
  var all = document.getElementById("show-all") || {checked: true}, note = document.getElementById("unit-note");
  var saved = new Map();
  [product, sheet, strategy].forEach(function (s) { saved.set(s, Array.from(s.options)); });

  function rows() { return data.combos.filter(function (c) { return all.checked || c[3]; }); }
  // Keep the current value if still offered; pick it automatically when only one remains.
  function offer(select, allowed, waiting) {
    var current = select.value;
    var options = saved.get(select).filter(function (o) { return !o.value || allowed.has(o.value); });
    select.replaceChildren.apply(select, options);
    options[0].textContent = waiting || "---------";
    select.disabled = Boolean(waiting);
    select.value = allowed.has(current) ? current : (allowed.size === 1 ? Array.from(allowed)[0] : "");
  }
  function values(list, i) { return new Set(list.map(function (c) { return c[i]; })); }

  function update() {
    var list = rows();
    offer(product, values(list, 0));
    var forProduct = list.filter(function (c) { return c[0] === product.value; });
    offer(sheet, values(forProduct, 1), product.value ? "" : "Choisissez d’abord un produit");
    var own = data.products[product.value] && data.products[product.value].sheet;
    if (!sheet.value && Array.from(sheet.options).some(function (o) { return o.value === own; })) sheet.value = own;
    var forPair = forProduct.filter(function (c) { return c[1] === sheet.value; });
    offer(strategy, values(forPair, 2), sheet.value ? "" : "Choisissez d’abord une feuille");

    var info = data.products[product.value];
    var piece = info && info.geometry === "disc" ? "Disques" : "Flans";
    if (unit) unit.querySelector('option[value="blanks"]').textContent = piece;
    if (note) note.textContent = info ? "1 " + piece.slice(0, -1).toLowerCase() + " = " + info.cans + " boîte(s)." : "";
  }

  // A saved or re-posted choice without a template must stay visible.
  var chosen = [product.value, sheet.value, strategy.value];
  if (chosen.every(Boolean) && !rows().some(function (c) {
    return c[0] === chosen[0] && c[1] === chosen[1] && c[2] === chosen[2];
  })) all.checked = true;

  [product, sheet].forEach(function (select) {
    select.addEventListener("quick:added", function (e) {
      e.preventDefault();
      saved.get(select).push(e.detail.option);
      fetch(location.href).then(function (r) { return r.text(); }).then(function (html) {
        var found = new DOMParser().parseFromString(html, "text/html").getElementById("compat");
        if (found) data = JSON.parse(found.textContent);
        update();
        if (e.detail.chosen) {
          select.value = e.detail.option.value;
          select.dispatchEvent(new Event("change", {bubbles: true}));
        }
      });
    });
  });
  product.addEventListener("change", function () { sheet.value = ""; });
  [product, sheet, all].forEach(function (s) { if (s.addEventListener) s.addEventListener("change", update); });
  window.strategyLabel = function (code) {
    var found = saved.get(strategy).find(function (o) { return o.value === code; });
    return found ? found.textContent : code;
  };
  window.chooseStrategy = function (code) {
    if (!saved.get(strategy).some(function (o) { return o.value === code; })) return;
    if (!rows().some(function (c) { return c[0] === product.value && c[1] === sheet.value && c[2] === code; })) {
      all.checked = true; update();
    }
    strategy.value = code;
  };
  update();
})();
