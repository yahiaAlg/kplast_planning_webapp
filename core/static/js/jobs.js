(function () {
  "use strict";
  var form = document.getElementById("job-form"), out = document.getElementById("comparison");
  var el = function (id) { return document.getElementById("id_" + id); };
  function add(parent, tag, text) {
    var node = document.createElement(tag); node.textContent = text; parent.append(node); return node;
  }
  document.getElementById("compare").addEventListener("click", function () {
    if (!el("product").value || !el("sheet").value) { out.textContent = "Choisissez d’abord un produit et une feuille."; return; }
    var data = new FormData();
    data.set("csrfmiddlewaretoken", form.querySelector("[name=csrfmiddlewaretoken]").value);
    data.set("product_id", el("product").selectedOptions[0].text);
    data.set("sheet_id", el("sheet").selectedOptions[0].text);
    data.set("quantity", el("quantity").value);
    data.set("reject_allowance", el("reject_allowance").value);
    data.set("unit", el("unit") ? el("unit").value : form.dataset.jobUnit);
    out.textContent = "Calcul en cours…";
    fetch(form.dataset.compare, {method: "POST", body: data})
      .then(function (r) { return r.json(); })
      .then(function (d) {
        out.textContent = "";
        if (d.error) return add(out, "div", d.error.message).className = "text-danger";
        var box = add(out, "div", ""); box.className = "table-responsive";
        var table = add(box, "table", ""); table.className = "table";
        var head = table.insertRow();
        ["Disposition", "Pièces", "Utilisation", "Feuilles", "Masse (kg)", ""].forEach(function (t) { add(head, "th", t); });
        d.entries.forEach(function (e) {
          var row = table.insertRow();
          add(row, "td", window.strategyLabel(e.strategy) + (e.strategy === d.best_among_evaluated ? " (meilleure évaluée)" : "")
            + (e.validation === "computed" ? " · non validé" : ""));
          if (e.error) { var cell = add(row, "td", e.error.message); cell.colSpan = 5; return; }
          [e.pieces_per_sheet, e.utilization_pct + " %", e.sheets ?? "—", e.mass_kg ?? "—"].forEach(function (v) { add(row, "td", v); });
          var button = add(add(row, "td", ""), "button", "Choisir");
          button.type = "button"; button.className = "btn btn-sm btn-outline-secondary";
          button.addEventListener("click", function () { window.chooseStrategy(e.strategy); });
        });
        d.warnings.forEach(function (w) {
          if (w.register) add(out, "div", "Point à valider ouvert : " + w.register);
        });
      })
      .catch(function () { out.textContent = "La comparaison a échoué. Vérifiez la connexion puis réessayez."; });
  });
})();
