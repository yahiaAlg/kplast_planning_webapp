(function () {
  "use strict";
  document.querySelectorAll(".sidebar a").forEach(function (a) {
    if (a.getAttribute("href") !== location.pathname) return;
    a.setAttribute("aria-current", "page");
    if (a.closest("details")) a.closest("details").open = true;
  });
  var rail = document.getElementById("rail"), root = document.documentElement;
  // the narrow icon rail has no headings to click, so every group stays open there
  function openGroups() { if ("rail" in root.dataset) document.querySelectorAll(".sidebar details").forEach(function (d) { d.open = true; }); }
  openGroups();
  if (rail) {
    rail.setAttribute("aria-pressed", String("rail" in root.dataset));
    rail.addEventListener("click", function () {
      var on = root.toggleAttribute("data-rail");
      rail.setAttribute("aria-pressed", String(on));
      openGroups();
      try { localStorage.setItem("rail", on ? "1" : "0"); } catch (e) {}
    });
  }
  // Field behaviour, also applied to the quick-add popup: `mm` hints, and only the dimensions
  // that apply to the chosen profile, geometry or supply form.
  var SHAPES = {
    profile: {rect: ["width", "length"], scroll: ["height", "mean_width", "bounding_width", "scroll_depth"]},
    geometry: {rectangle: ["welding_height", "blank_length"], disc: ["blank_diameter"]},
    supply_form: {coil: [], bundle: ["sheet_length", "profile", "scroll_depth", "sheets_per_bundle", "declared_count", "declared_product"]}
  };
  window.enhanceFields = function (scope) {
    scope.querySelectorAll("[data-unit]").forEach(function (i) {
      var l = scope.querySelector('label[for="' + i.id + '"]');
      if (l) l.append(" (" + i.dataset.unit + ")");
    });
    scope.querySelectorAll('form[method="post"]').forEach(function (form) {
      var selects = Object.keys(SHAPES).map(function (n) { return form.elements[n]; })
        .filter(function (s) { return s && s.tagName === "SELECT"; });
      if (!selects.length) return;
      function sync() {
        var hidden = {};
        selects.forEach(function (select) {
          var chosen = select.selectedOptions[0];
          var value = chosen && (chosen.dataset.base || chosen.value);
          var rule = SHAPES[select.name];
          Object.keys(rule).forEach(function (key) {
            rule[key].forEach(function (name) {
              // only a sheet has both shapes; an article keeps its width whatever its profile
              if (select.name === "profile" && !form.elements.mean_width && name !== "scroll_depth") return;
              hidden[name] = hidden[name] || (!!value && value !== key);
            });
          });
        });
        Object.keys(hidden).forEach(function (name) {
          // not form.elements[name]: a field may be called "length"
          var input = form.querySelector('[name="' + name + '"]'), box = input && input.closest(".col-md-6");
          if (box) box.hidden = hidden[name];
        });
      }
      form.addEventListener("change", sync); sync();
    });
  };
  window.enhanceFields(document);

  var motion = window.gsap && !matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Sign-in illustration: blanks settle into a zig-zag nest. Decorative, not a computed plan.
  var nest = document.getElementById("nest");
  if (nest) {
    var r = 31, px = 65, py = px * Math.sqrt(3) / 2;
    for (var row = 0; row < 7; row++) {
      for (var col = 0; col < 6 - (row % 2); col++) {
        var c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        c.setAttribute("cx", 37 + col * px + (row % 2) * px / 2);
        c.setAttribute("cy", 41 + row * py);
        c.setAttribute("r", r);
        nest.appendChild(c);
      }
    }
    if (motion) gsap.from("#nest circle", {opacity: 0, scale: 0.6, transformOrigin: "center",
      duration: 0.35, stagger: 0.025, ease: "power2.out"});
  }
})();
