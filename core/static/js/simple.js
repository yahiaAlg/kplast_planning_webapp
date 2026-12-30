/* Simplified drawing: wheel, pinch and buttons zoom, drag pans; hovering or tapping shows a popover
   on the piece, soudure band, waste or dimension. Figures are read from the page, never recomputed. */
(function () {
  "use strict";
  var host = document.querySelector(".plan-simple"), out = document.getElementById("piece-info");
  if (!host) return;
  var svg = host.querySelector("svg"), level = document.getElementById("zoom-level");
  var drawn = svg.getAttribute("viewBox").split(" ").map(Number), box = drawn.slice(), MIN = 0.5, MAX = 40;
  var pieces = Array.from(svg.querySelectorAll(".piece")), chosen = null, lit = null, current = -1;
  svg.querySelectorAll(".piece title").forEach(function (t) { t.remove(); }); // no second, native tooltip

  var tip = document.getElementById("tip");
  svg.querySelectorAll(":scope > title").forEach(function (t) { t.remove(); }); // it covered the popover

  function figures(pattern) {
    return Array.from(document.querySelectorAll(".simple-figures .fact")).filter(function (d) {
      return pattern.test(d.querySelector(".fact-name").textContent);
    }).map(function (d) {
      return d.querySelector(".fact-name").textContent + " : " + d.querySelector(".fact-value").textContent.trim();
    });
  }
  function inside(selector, p) {
    return Array.from(svg.querySelectorAll(selector)).some(function (el) {
      var b = el.getBBox();
      return p.x >= b.x && p.x <= b.x + b.width && p.y >= b.y && p.y <= b.y + b.height;
    });
  }
  function describe(e) {
    var p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
    var dim = e.target.closest("#layer-dimensions > *");
    if (dim && dim.textContent.trim()) return ["Cote de la feuille ou de la pièce", dim.textContent.trim() + " mm"];
    if (inside("#layer-reserved rect", p)) return ["Soudure"].concat(figures(/soudure|recouvrement/i));
    if (e.target.classList.contains("piece")) return piece(e.target);
    var sheet = svg.querySelector("#layer-outline polygon");
    if (sheet.isPointInFill(p)) return ["Chute (matière perdue)"].concat(figures(/chute/i));
    return null;
  }
  function piece(el) {
    return ["Pièce " + el.dataset.n].concat(el.dataset.size.split(/, /), svg.getAttribute("aria-label"));
  }
  function light(el) {
    if (lit && lit !== chosen) lit.setAttribute("fill-opacity", "0");
    lit = el;
    if (el) el.setAttribute("fill-opacity", "0.2");
  }
  function show(lines, x, y) {
    if (!lines) { tip.hidden = true; return; }
    tip.replaceChildren.apply(tip, lines.map(function (text, i) {
      var line = document.createElement(i ? "span" : "strong");
      line.textContent = text;
      return line;
    }));
    tip.hidden = false;
    tip.style.left = Math.max(8, Math.min(x + 14, innerWidth - tip.offsetWidth - 8)) + "px";
    tip.style.top = Math.max(8, y + 14 + tip.offsetHeight > innerHeight ? y - tip.offsetHeight - 14 : y + 14) + "px";
  }
  function choose(el) {
    if (chosen) chosen.setAttribute("fill-opacity", "0");
    chosen = el; current = pieces.indexOf(el);
    el.setAttribute("fill-opacity", "0.2");
    out.textContent = "Pièce " + el.dataset.n + " : " + el.dataset.size;
  }

  function draw() {
    svg.setAttribute("viewBox", box.join(" "));
    level.textContent = Math.round(drawn[2] / box[2] * 100) + " %";
    tip.hidden = true;
  }
  function fit() { box = drawn.slice(); draw(); }
  function zoomBy(factor, x, y) {
    var zoom = Math.min(MAX, Math.max(MIN, drawn[2] / box[2] * factor)), k = drawn[2] / zoom / box[2];
    var at = x === undefined ? {x: box[0] + box[2] / 2, y: box[1] + box[3] / 2}
      : new DOMPoint(x, y).matrixTransform(svg.getScreenCTM().inverse());
    box = [at.x - (at.x - box[0]) * k, at.y - (at.y - box[1]) * k, box[2] * k, box[3] * k];
    draw();
  }
  function pan(dx, dy) { box[0] += dx; box[1] += dy; draw(); }

  function zoomTo(x, y, w, h) {
    var zoom = Math.min(MAX, Math.max(1, Math.min(drawn[2], drawn[3]) / 12 / Math.min(w, h)));
    var width = drawn[2] / zoom, height = drawn[3] / zoom;
    box = [x + w / 2 - width / 2, y + h / 2 - height / 2, width, height];
    draw();
  }
  /* The card a click on the plan opens: the soudure band or the waste. */
  function region(e) {
    var at = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
    if (inside("#layer-reserved rect", at)) return "f_soudure";
    if (e.target.classList.contains("piece")) return null;
    return svg.querySelector("#layer-sheet polygon").isPointInFill(at) ? "f_waste" : null;
  }
  /* For explain.js: the formula cards and the colouring. The popovers on the plan stay here. */
  window.PlanView = {svg: svg, host: host, geometry: JSON.parse(document.getElementById("geometry").textContent),
    draw: draw, fit: fit, zoomTo: zoomTo, region: region, dragged: function () { return moved >= 5; }};

  var actions = {"in": function () { zoomBy(1.4); }, out: function () { zoomBy(1 / 1.4); }, fit: fit};
  document.querySelectorAll("[data-zoom]").forEach(function (b) { b.addEventListener("click", actions[b.dataset.zoom]); });
  host.addEventListener("wheel", function (e) {
    e.preventDefault();
    var delta = Math.max(-300, Math.min(300, e.deltaY * (e.deltaMode === 1 ? 33 : 1)));
    zoomBy(Math.exp(-delta * (e.ctrlKey ? 0.01 : 0.0018)), e.clientX, e.clientY);
  }, {passive: false});
  host.addEventListener("dblclick", function (e) { e.preventDefault(); zoomBy(2, e.clientX, e.clientY); });

  var pointers = new Map(), moved = 0;
  function spread() {
    var p = Array.from(pointers.values());
    return {d: Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]), x: (p[0][0] + p[1][0]) / 2, y: (p[0][1] + p[1][1]) / 2};
  }
  host.addEventListener("pointerdown", function (e) {
    if (e.button === 2) return;
    if (!pointers.size) moved = 0;
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
  });
  function release(e) { pointers.delete(e.pointerId); if (!pointers.size) host.classList.remove("dragging"); }
  window.addEventListener("pointerup", release);
  window.addEventListener("pointercancel", release);
  window.addEventListener("pointermove", function (e) {
    var last = pointers.get(e.pointerId);
    if (!last) return;
    var before = pointers.size === 2 ? spread() : null, dx = e.clientX - last[0], dy = e.clientY - last[1];
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    moved += Math.abs(dx) + Math.abs(dy);
    if (moved >= 5) host.classList.add("dragging");
    var scale = svg.getScreenCTM().a;
    if (before) {
      var after = spread();
      moved += 5;
      pan(-(after.x - before.x) / scale, -(after.y - before.y) / scale);
      if (before.d) zoomBy(after.d / before.d, after.x, after.y);
    } else pan(-dx / scale, -dy / scale);
  });

  host.addEventListener("pointermove", function (e) {
    if (pointers.size || e.pointerType === "touch") return;
    light(e.target.classList.contains("piece") ? e.target : null);
    show(describe(e), e.clientX, e.clientY);
  });
  host.addEventListener("pointerleave", function (e) {
    if (e.pointerType !== "touch") { light(null); tip.hidden = true; }
  });
  host.addEventListener("click", function (e) {
    if (moved >= 5) return;
    if (e.target.classList.contains("piece")) choose(e.target);
    show(describe(e), e.clientX, e.clientY);
  });
  host.addEventListener("keydown", function (e) {
    var step = box[2] / 10, keys = {"+": actions["in"], "=": actions["in"], "-": actions.out, "0": fit,
      ArrowLeft: function () { pan(-step, 0); }, ArrowRight: function () { pan(step, 0); },
      ArrowUp: function () { pan(0, -step); }, ArrowDown: function () { pan(0, step); },
      n: function () { next(1); }, p: function () { next(-1); }, Escape: function () { tip.hidden = true; }};
    if (keys[e.key]) { e.preventDefault(); keys[e.key](); }
  });
  function next(by) {
    var el = pieces[(current + by + pieces.length) % pieces.length];
    choose(el);
    var r = el.getBoundingClientRect();
    show(piece(el), r.right, r.bottom);
  }
  window.addEventListener("scroll", function () { tip.hidden = true; }, {passive: true});
})();
