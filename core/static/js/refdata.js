(function () {
  "use strict";
  document.querySelectorAll("[data-unit]").forEach(function (i) {
    var l = document.querySelector('label[for="' + i.id + '"]');
    if (l) l.append(" (" + i.dataset.unit + ")");
  });
  document.querySelectorAll("form[data-confirm]").forEach(function (f) {
    f.addEventListener("submit", function (e) { if (!confirm(f.dataset.confirm)) e.preventDefault(); });
  });
  // Show only the dimensions that apply to the chosen sheet profile or product geometry.
  [["id_profile", {rect: ["width", "length"], scroll: ["height", "mean_width", "bounding_width", "scroll_depth"]}],
   ["id_geometry", {rectangle: ["welding_height", "blank_length"], disc: ["blank_diameter"]}]].forEach(function (rule) {
    var select = document.getElementById(rule[0]);
    if (!select || !select.form || select.form.method !== "post") return;
    function sync() {
      Object.keys(rule[1]).forEach(function (key) {
        rule[1][key].forEach(function (name) {
          var input = document.getElementById("id_" + name);
          if (input) input.closest(".col-md-6").hidden = !!select.value && select.value !== key;
        });
      });
    }
    select.addEventListener("change", sync); sync();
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
    document.querySelectorAll('select[name$="-role"]').forEach(function (role) {
      var product = role.form.elements[role.name.replace(/role$/, "product")];
      function update() {
        limit(product, role.value ? Object.keys(roles).filter(function (id) { return roles[id] === role.value; }) : null);
      }
      // Picking the only product is wanted when the role changes, not on a saved empty (bought) part.
      var stored = product.value;
      role.addEventListener("change", update);
      update();
      product.value = stored;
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
