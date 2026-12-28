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
