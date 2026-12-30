/* Formula cards, hover tooltips and area colouring. Every figure comes from cutting/explain.py;
   this file only shows them and paints the plan. */
(function () {
  "use strict";
  var view = window.PlanView, source = document.getElementById("cards");
  if (!view || !source) return;
  var cards = JSON.parse(source.textContent), canvas = JSON.parse(document.getElementById("canvas").textContent);
  var svg = view.svg, geometry = view.geometry, tip = document.getElementById("tip");
  var NS = "http://www.w3.org/2000/svg", open = "";
  var facts = Array.from(document.querySelectorAll("[data-card]"));
  var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }
  function shape(tag, attrs, text) {
    var node = document.createElementNS(NS, tag);
    Object.keys(attrs).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /* Paint layer: under the dimensions, over the pieces. */
  var layer = shape("g", {id: "layer-paint"}), marks = shape("g", {});
  svg.insertBefore(layer, svg.querySelector("#layer-dimensions"));
  canvas.margins.forEach(function (m) {
    layer.appendChild(shape("rect", {x: m.box[0], y: m.box[1], width: m.box[2], height: m.box[3],
      "class": "margin", "data-margin": m.id, "vector-effect": "non-scaling-stroke"}));
  });
  layer.appendChild(marks);

  function mark(x, y, w, h, cls) {
    marks.appendChild(shape("rect", {x: x, y: y, width: w, height: h, "class": cls, "vector-effect": "non-scaling-stroke"}));
  }
  function count(x, y, value) {
    marks.appendChild(shape("text", {x: x, y: y, "text-anchor": "middle", "dominant-baseline": "central",
      "class": "count"}, value));
  }
  /* "How many across, how many down": number the first row and the first column. */
  function grid() {
    if (geometry.flans.length) {
      geometry.flans.forEach(function (f) {
        if (f.n !== 1 && f.m !== 1) return;
        mark(Number(f.x), Number(f.y), Number(f.w), Number(f.h), f.m === 1 ? "across" : "down");
        count(Number(f.x) + f.w / 2, Number(f.y) + f.h / 2, f.m === 1 ? f.n : f.m);
      });
      return;
    }
    geometry.discs.forEach(function (d) {
      if (d.i !== 0 && d.k !== 0) return;
      marks.appendChild(shape("circle", {cx: d.x, cy: d.y, r: d.d / 2, "class": d.i === 0 ? "across" : "down"}));
      count(d.x, d.y, d.i === 0 ? d.k + 1 : d.i + 1);
    });
  }
  /* Cut sequence: number each knife line. */
  function cuts() {
    geometry.cut_lines.forEach(function (c) {
      if (c.kind !== "strip" && c.kind !== "cross") return;
      if (c.kind === "strip") count(Number(c.from[0]), Number(c.to[1]) * 0.08, c.seq);
      else count(Number(c.to[0]) * 0.96, Number(c.from[1]), c.seq);
    });
  }

  function paint(card) {
    marks.textContent = "";
    svg.setAttribute("data-paint", (card && card.paint) || "");
    svg.querySelectorAll(".dim").forEach(function (g) {
      g.classList.toggle("lit", !!(card && card.dims && card.dims.indexOf(g.dataset.dim) >= 0));
    });
    layer.querySelectorAll(".margin").forEach(function (r) { r.classList.remove("chosen"); });
    if (card && card.paint === "grid") grid();
    if (card && card.paint === "cuts") cuts();
    view.draw();
  }

  function seePlan() {
    view.host.scrollIntoView({block: "nearest", behavior: still ? "auto" : "smooth"});
  }

  function detail(card) {
    var box = el("div", "calc");
    box.appendChild(el("p", "calc-result", card.summary));
    (card.steps || []).forEach(function (s) {
      var step = el("div", "calc-step");
      step.appendChild(el("span", "calc-label", s[0]));
      if (s[1]) step.appendChild(el("code", "calc-formula", s[1]));
      if (s[2]) step.appendChild(el("span", "calc-values", "= " + s[2]));
      step.appendChild(el("strong", "", (s[2] ? "= " : "") + s[3]));
      box.appendChild(step);
    });
    if (card.table) {
      var head = card.table.head, list = el("ul", "calc-table");
      card.table.rows.forEach(function (row) {
        var item = el("li"), line = el(row.zoom ? "button" : "div", "calc-row");
        var title = el("span", "calc-name");
        if (row.swatch) title.appendChild(el("i", "swatch swatch-" + row.swatch));
        title.appendChild(document.createTextNode(row.cells[0]));
        line.appendChild(title);
        row.cells.slice(1).forEach(function (cell, i) {
          var pair = el("span", "calc-cell");
          pair.appendChild(el("small", "", head[i + 1]));
          pair.appendChild(document.createTextNode(cell));
          line.appendChild(pair);
        });
        if (row.zoom) {
          line.type = "button";
          line.addEventListener("click", function () {
            layer.querySelectorAll(".margin").forEach(function (r) {
              r.classList.toggle("chosen", r.dataset.margin === row.dim);
            });
            view.zoomTo.apply(null, row.zoom);
            seePlan();
          });
        }
        item.appendChild(line);
        list.appendChild(item);
      });
      box.appendChild(list);
    }
    if (card.zoom) {
      var button = el("button", "btn btn-sm btn-outline-secondary me-2", card.zoom.label);
      button.type = "button";
      button.addEventListener("click", function () { view.zoomTo.apply(null, card.zoom.box); seePlan(); });
      box.appendChild(button);
    }
    if (card.paint && window.matchMedia("(max-width: 1199px)").matches) {
      var go = el("button", "btn btn-sm btn-outline-secondary", "Voir sur le plan");
      go.type = "button";
      go.addEventListener("click", seePlan);
      box.appendChild(go);
    }
    if (card.note) box.appendChild(el("p", "calc-note", card.note));
    return box;
  }

  function show(key) {
    document.querySelectorAll(".facts .calc").forEach(function (n) { n.remove(); });
    open = key;
    facts.forEach(function (b) { b.setAttribute("aria-expanded", b.dataset.card === key); });
    var card = cards[key];
    paint(card);
    if (!card) return;
    var button = facts.find(function (b) { return b.dataset.card === key; });
    if (button) button.parentNode.appendChild(detail(card));
    view.fit();
  }
  function toggle(key) { show(open === key ? "" : key); }

  /* Tooltip */
  function hint(title, lines, x, y) {
    tip.textContent = "";
    tip.appendChild(el("strong", "", title));
    lines.forEach(function (line) { if (line) tip.appendChild(el("span", "", line)); });
    tip.hidden = false;
    var w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = Math.max(8, Math.min(x + 14, window.innerWidth - w - 8)) + "px";
    tip.style.top = (y + 14 + h > window.innerHeight ? Math.max(8, y - h - 14) : y + 14) + "px";
  }
  function hide() { tip.hidden = true; }

  facts.forEach(function (b) {
    var card = cards[b.dataset.card];
    if (!card) return;
    function preview(x, y) {
      if (open === b.dataset.card) return hide();
      var last = card.steps && card.steps[card.steps.length - 1];
      hint(card.title, [card.summary, last && last[1], "Cliquez pour le détail"], x, y);
    }
    b.addEventListener("pointermove", function (e) { if (e.pointerType === "mouse") preview(e.clientX, e.clientY); });
    b.addEventListener("focus", function () {
      if (!b.matches(":focus-visible")) return;
      var r = b.getBoundingClientRect();
      preview(r.left + 40, r.bottom - 8);
    });
    b.addEventListener("pointerleave", hide);
    b.addEventListener("blur", hide);
    b.addEventListener("click", function () { hide(); toggle(b.dataset.card); });
  });

  /* What the pointer is on: [title, lines, card to open on click]. */
  function under(target) {
    var dim = target.closest(".dim");
    if (dim) {
      var legend = document.querySelector('[data-legend="' + dim.dataset.dim + '"]');
      if (legend) return [legend.querySelector("strong").textContent + " mm", [legend.querySelector("span").textContent]];
    }
    if (target.classList.contains("margin")) {
      var m = canvas.margins.find(function (x) { return x.id === target.dataset.margin; });
      return ["Chute : " + m.name.toLowerCase(), [m.text], "trim"];
    }
    if (target.classList.contains("blank")) {
      var flat = geometry.flans.length > 0;
      var name = (flat ? "Flan " : "Disque ") + target.dataset.i + "." + target.dataset.k;
      return [name, [canvas.piece]];
    }
    var parent = target.parentNode && target.parentNode.id;
    if (parent === "layer-reserved") return ["Réserve de soudure", [canvas.names.welding], "welding"];
    if (parent === "layer-skeleton") return ["Squelette", [canvas.names.skeleton], "skeleton"];
    if (parent === "layer-trim" && !geometry.flans.length) return ["Chute de rive", [canvas.names.edge_trim], "edge_trim"];
    return null;
  }
  if (!view.region) svg.addEventListener("pointermove", function (e) {
    if (e.buttons) return hide();
    var found = under(e.target);
    if (found) hint(found[0], found[1], e.clientX, e.clientY); else hide();
  });
  if (!view.region) svg.addEventListener("pointerleave", hide);
  view.host.addEventListener("wheel", hide, {passive: true});
  window.addEventListener("scroll", hide, {passive: true});
  (view.region ? view.host : svg).addEventListener("click", function (e) {
    if (view.dragged()) return;
    var found = view.region ? null : under(e.target);
    var key = view.region ? view.region(e) : found && found[2];
    if (key && cards[key] && open !== key) show(key);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    hide();
    if (open) show("");
  });
})();
