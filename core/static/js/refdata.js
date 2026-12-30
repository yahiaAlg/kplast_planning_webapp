(function () {
  "use strict";
  document.addEventListener("submit", function (e) {
    var message = e.target.dataset.confirm;
    if (message && !confirm(message)) e.preventDefault();
  });
  // Post only the changed matrix cells (stays under Django's field limit).
  var matrix = document.getElementById("compat-form");
  if (matrix) {
    matrix.addEventListener("submit", function () {
      matrix.querySelectorAll("select").forEach(function (s) {
        var initial = Array.from(s.options).find(function (o) { return o.defaultSelected; });
        s.disabled = s.value === initial.value;
      });
    });
    window.addEventListener("pageshow", function () {
      matrix.querySelectorAll("select").forEach(function (s) { s.disabled = false; });
    });
  }
  // Keep the options whose value is allowed (null: all); pick the value when only one is left.
  var saved = new Map();
  function limit(select, allowed, empty) {
    if (!saved.has(select)) saved.set(select, Array.from(select.options));
    var current = select.value;
    var options = saved.get(select).filter(function (o) { return !o.value || !allowed || allowed.indexOf(o.value) >= 0; });
    select.replaceChildren.apply(select, options);
    if (options[0] && !options[0].value) options[0].textContent = empty || "---------";
    var kept = options.some(function (o) { return o.value === current; });
    select.value = allowed && allowed.length === 1 && options.some(function (o) { return o.value === allowed[0]; })
      ? allowed[0] : (kept ? current : (options[0] ? options[0].value : ""));
  }
  // PSF page: sheet → product → the values these two records fix.
  var psfData = document.getElementById("psf-compat");
  if (psfData) {
    var psf = JSON.parse(psfData.textContent);
    ["gen", "parse"].forEach(function (prefix) {
      function field(name) { return document.getElementById(prefix + "_" + name); }
      var sheet = field("sheet"), product = field("product");
      function update() {
        var accepted = sheet.value ? Object.keys(psf.pairs[sheet.value] || {}) : null;
        limit(product, accepted, accepted && !accepted.length ? "Aucun produit compatible" : "");
        if (prefix !== "gen") return;
        var s = psf.sheets[sheet.value], p = psf.products[product.value];
        limit(field("dimension"), s ? [s[0]] : null);
        limit(field("nature"), s ? [s[1]] : null);
        limit(field("ref_type"), p ? [p[0]] : null);
        var type = field("ref_type").value;
        limit(field("cut"), p ? [p[1]] : Object.keys(psf.cuts).filter(function (c) { return psf.cuts[c] === type; }));
        limit(field("execution"), s && p ? psf.pairs[sheet.value][product.value] || null : null);
      }
      [sheet, product, prefix === "gen" ? field("ref_type") : null].forEach(function (s) {
        if (s) s.addEventListener("change", update);
      });
      update();
    });
  }
  // Format parts: each product list only offers the products of the chosen role.
  var rolesData = document.getElementById("product-roles");
  if (rolesData) {
    var roles = JSON.parse(rolesData.textContent);
    var bind = function (role) {
      var product = role.form.elements[role.name.replace(/role$/, "product")];
      product.addEventListener("quick:added", function (e) {
        e.preventDefault();
        if (saved.has(product)) saved.get(product).push(e.detail.option);
        fetch(location.href).then(function (r) { return r.text(); }).then(function (html) {
          var found = new DOMParser().parseFromString(html, "text/html").getElementById("product-roles");
          if (found) Object.assign(roles, JSON.parse(found.textContent));
          update();
          if (e.detail.chosen) product.value = e.detail.option.value;
        });
      });
      function update() {
        limit(product, role.value ? Object.keys(roles).filter(function (id) { return roles[id] === role.value; }) : null);
      }
      // Picking the only product is wanted when the role changes, not on a saved empty (bought) part.
      var stored = product.value;
      role.addEventListener("change", update);
      update();
      product.value = stored;
    };
    document.querySelectorAll('select[name$="-role"]').forEach(bind);
    document.addEventListener("formset:added", function (e) {
      e.target.querySelectorAll('select[name$="-role"]').forEach(bind);
    });
  }
  var SEGMENTS = {family: "Famille", dimension: "Dimension", nature: "Nature", ref_type: "Type", cut: "Coupe", phase: "Phase", execution: "Exécution"};
  var WARNINGS = {"W-NOCODE": "Aucun code : dimension ou catalogue manquant.", "W-SRC": "Point à valider ouvert"};
  document.querySelectorAll("form[data-psf]").forEach(function (form) {
    var out = form.querySelector("[aria-live]");
    function line(text, css) {
      var p = document.createElement("div"); p.textContent = text; p.className = css || ""; out.append(p);
    }
    form.addEventListener("submit", function (event) {
      event.preventDefault(); out.textContent = "";
      fetch(form.dataset.psf, {method: "POST", body: new FormData(form), headers: {"X-Requested-With": "fetch"}})
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (d.error) return line(d.error.message, "text-danger");
          if (d.code) line(d.code + (d.valid ? " : valide" : " : non valide"), "fw-bold fs-5 " + (d.valid ? "text-success" : "text-danger"));
          if (d.designation) line(d.designation);
          d.segments.forEach(function (s) {
            line([SEGMENTS[s.name] || s.name, s.value, s.label, s.message].filter(Boolean).join(" · "), s.valid ? "" : "text-danger");
          });
          d.warnings.forEach(function (w) {
            line((WARNINGS[w.code] || w.code) + (w.register ? " : " + w.register : ""), "text-warning-emphasis");
          });
        })
        .catch(function () { line("La demande a échoué. Vérifiez la connexion puis réessayez.", "text-danger"); });
    });
  });
})();
