/* Zoom, pan and piece inspection (DS §7). Only the viewBox and label sizes change: values stay as drawn.
   Wheel zooms at the pointer, drag pans, pinch zooms on touch, double-click enlarges. */
(function () {
  "use strict";
  var host = document.getElementById("viewport"), source = document.getElementById("geometry");
  if (!host || !source) return;
  var svg = host.querySelector("svg"), geometry = JSON.parse(source.textContent);
  var MIN = 0.5, MAX = 40, LABEL = 13, LABEL_MAX = 30;
  var drawn = svg.getAttribute("viewBox").split(" ").map(Number), base = drawn.slice(), box = drawn.slice();
  var texts = Array.from(svg.querySelectorAll("text")).map(function (t) {
    var turned = t.hasAttribute("transform");
    return {el: t, turned: turned, x: Number(t.getAttribute("x")), y: Number(t.getAttribute("y")),
      lift: Number(t.dataset.lift || 0),
      span: t.dataset.span ? t.dataset.span.split(" ").map(Number) : null};
  });
  var arrow = svg.querySelector("marker");
  var pieces = Array.from(svg.querySelectorAll(".blank")), current = -1;
  var level = document.getElementById("zoom-level");

  function zoomLevel() { return base[2] / box[2]; }

  function draw() {
    var rect = svg.getBoundingClientRect();
    if (!rect.width) return;
    var zoom = zoomLevel(), perUnit = Math.min(rect.width / box[2], rect.height / box[3]);
    /* Labels grow with the zoom (square root, so they never swallow the plan). */
    var screen = zoom >= 1 ? Math.min(LABEL_MAX, LABEL * Math.sqrt(zoom)) : Math.max(8, LABEL * zoom);
    var size = screen / perUnit;
    svg.setAttribute("viewBox", box.join(" "));
    texts.forEach(function (t) {
      t.el.setAttribute("font-size", size);
      t.el.setAttribute("stroke-width", size / 4);
      var x = t.x, y = t.y;
      if (t.lift) { // keep a dimension label just off its line at every zoom
        if (t.turned) x = t.x + t.lift - size / 3; else y = t.y + t.lift - size / 3;
        /* Slide along the line so a partly visible dimension still shows its value. */
        var from = t.turned ? box[1] : box[0], to = from + (t.turned ? box[3] : box[2]);
        var low = Math.max(t.span[0], from), high = Math.min(t.span[1], to);
        var middle = (t.span[0] + t.span[1]) / 2;
        if (high > low) middle = (low + high) / 2;
        if (t.turned) y = middle; else x = middle;
        /* A label half cut by the frame is nudged inside it. */
        var near = t.turned ? box[0] : box[1], far = near + (t.turned ? box[2] : box[3]);
        var across = t.turned ? x : y;
        if (across > near - size && across < far + size) across = Math.min(far - size * 0.4, Math.max(near + size, across));
        if (t.turned) x = across; else y = across;
        t.el.setAttribute("x", x);
        t.el.setAttribute("y", y);
        if (t.turned) t.el.setAttribute("transform", "rotate(-90 " + x + " " + y + ")");
      }
    });
    svg.querySelectorAll("#layer-paint text").forEach(function (t) {
      t.setAttribute("font-size", size);
      t.setAttribute("stroke-width", size / 4);
    });
    arrow.setAttribute("markerWidth", size * 0.6);
    arrow.setAttribute("markerHeight", size * 0.6);
    level.textContent = Math.round(zoom * 100) + " %";
  }

  /* The viewBox takes the shape of the frame, so zooming uses the whole frame. */
  function fit() {
    var rect = svg.getBoundingClientRect();
    if (!rect.width) return;
    var w = drawn[2], h = drawn[3], ratio = rect.width / rect.height;
    if (w / h < ratio) w = h * ratio; else h = w / ratio;
    base = [drawn[0] - (w - drawn[2]) / 2, drawn[1] - (h - drawn[3]) / 2, w, h];
    box = base.slice();
    draw();
  }

  function toPlan(clientX, clientY) {
    var point = new DOMPoint(clientX, clientY).matrixTransform(svg.getScreenCTM().inverse());
    return [point.x, point.y];
  }

  /* Zoom keeping the plan point under (clientX, clientY) still; the centre without one. */
  function zoomBy(factor, clientX, clientY) {
    var zoom = Math.min(MAX, Math.max(MIN, zoomLevel() * factor));
    var w = base[2] / zoom, h = base[3] / zoom;
    var at = clientX === undefined ? [box[0] + box[2] / 2, box[1] + box[3] / 2] : toPlan(clientX, clientY);
    var k = w / box[2];
    box = [at[0] - (at[0] - box[0]) * k, at[1] - (at[1] - box[1]) * k, w, h];
    draw();
  }

  function pan(dx, dy) { box[0] += dx; box[1] += dy; draw(); }

  function select(index) {
    if (current >= 0) pieces[current].classList.remove("selected");
    current = (index + pieces.length) % pieces.length;
    var el = pieces[current], i = Number(el.dataset.i), k = Number(el.dataset.k);
    el.classList.add("selected");
    svg.querySelectorAll("#layer-labels text").forEach(function (t) {
      t.classList.toggle("selected-label", t.textContent === i + "." + k);
    });
    var flan = geometry.flans.find(function (f) { return f.n === i && f.m === k; });
    var disc = geometry.discs.find(function (d) { return d.i === i && d.k === k; });
    document.getElementById("piece").textContent = flan
      ? "Flan " + i + "." + k + " : x = " + flan.x + " mm, y = " + flan.y + " mm, " + flan.w + " × " + flan.h + " mm"
      : "Disque " + i + "." + k + " : centre x = " + disc.x + " mm, y = " + disc.y + " mm, D = " + disc.d + " mm";
  }

  /* Magnify around a zone until its narrow side is readable, even a 2.5 mm band. */
  function zoomTo(x, y, w, h) {
    var rect = svg.getBoundingClientRect();
    var zoom = Math.min(MAX, Math.max(1, 70 / (Math.min(w, h) * rect.width / base[2])));
    var width = base[2] / zoom, height = base[3] / zoom;
    box = [x + w / 2 - width / 2, y + h / 2 - height / 2, width, height];
    draw();
  }
  window.PlanView = {svg: svg, host: host, geometry: geometry, draw: draw, fit: fit, zoomTo: zoomTo,
    dragged: function () { return moved >= 5; }};

  var actions = {"in": function () { zoomBy(1.4); }, out: function () { zoomBy(1 / 1.4); }, fit: fit};
  document.querySelectorAll("[data-zoom]").forEach(function (b) { b.addEventListener("click", actions[b.dataset.zoom]); });

  host.addEventListener("wheel", function (e) {
    e.preventDefault();
    var unit = e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 300 : 1; // lines and pages to pixels
    var delta = Math.max(-300, Math.min(300, e.deltaY * unit));
    zoomBy(Math.exp(-delta * (e.ctrlKey ? 0.01 : 0.0018)), e.clientX, e.clientY);
  }, {passive: false});

  var pointers = new Map(), moved = 0;
  function spread() {
    var p = Array.from(pointers.values());
    return {d: Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]), x: (p[0][0] + p[1][0]) / 2, y: (p[0][1] + p[1][1]) / 2};
  }
  host.addEventListener("pointerdown", function (e) {
    if (e.pointerType === "mouse" && e.button === 2) return;
    if (e.button === 1) e.preventDefault(); // middle button pans instead of auto-scrolling
    if (!pointers.size) moved = 0;
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
  });
  function release(e) {
    pointers.delete(e.pointerId);
    if (!pointers.size) host.classList.remove("dragging");
  }
  window.addEventListener("pointerup", release);
  window.addEventListener("pointercancel", release);
  window.addEventListener("pointermove", function (e) {
    var last = pointers.get(e.pointerId);
    if (!last) return;
    var before = pointers.size === 2 ? spread() : null;
    var dx = e.clientX - last[0], dy = e.clientY - last[1];
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    moved += Math.abs(dx) + Math.abs(dy);
    if (moved >= 5) host.classList.add("dragging");
    var scale = svg.getScreenCTM().a;
    if (before) {
      var after = spread();
      moved += 5;
      pan(-(after.x - before.x) / scale, -(after.y - before.y) / scale);
      if (before.d) zoomBy(after.d / before.d, after.x, after.y);
    } else if (pointers.size === 1) pan(-dx / scale, -dy / scale);
  });
  svg.addEventListener("click", function (e) {
    var index = pieces.indexOf(e.target);
    if (index >= 0 && moved < 5) select(index);
  });
  host.addEventListener("dblclick", function (e) { e.preventDefault(); zoomBy(2, e.clientX, e.clientY); });

  host.addEventListener("keydown", function (e) {
    var step = box[2] / 10, keys = {"+": actions["in"], "=": actions["in"], "-": actions.out, "0": fit,
      ArrowLeft: function () { pan(-step, 0); }, ArrowRight: function () { pan(step, 0); },
      ArrowUp: function () { pan(0, -step); }, ArrowDown: function () { pan(0, step); },
      n: function () { select(current + 1); }, p: function () { select(current < 0 ? -1 : current - 1); }};
    if (keys[e.key]) { e.preventDefault(); keys[e.key](); }
  });

  /* Hovering or choosing a legend entry lights up its dimension, and the reverse. */
  var legend = Array.from(document.querySelectorAll("[data-legend]")), pinned = "";
  function mark(id) {
    svg.querySelectorAll(".dim").forEach(function (g) { g.classList.toggle("on", g.dataset.dim === id); });
    legend.forEach(function (b) { b.classList.toggle("on", b.dataset.legend === id); });
  }
  legend.forEach(function (b) {
    var id = b.dataset.legend;
    b.addEventListener("mouseenter", function () { mark(id); });
    b.addEventListener("focus", function () { mark(id); });
    b.addEventListener("mouseleave", function () { mark(pinned); });
    b.addEventListener("blur", function () { mark(pinned); });
    b.addEventListener("click", function () {
      pinned = pinned === id ? "" : id;
      b.setAttribute("aria-pressed", pinned === id);
      fit();
      mark(pinned);
    });
  });
  svg.querySelectorAll(".dim").forEach(function (g) {
    g.addEventListener("pointerenter", function () { mark(g.dataset.dim); });
    g.addEventListener("pointerleave", function () { mark(pinned); });
  });

  var width = 0;
  new ResizeObserver(function () {
    if (host.clientWidth !== width) { width = host.clientWidth; fit(); }
  }).observe(host);
})();
