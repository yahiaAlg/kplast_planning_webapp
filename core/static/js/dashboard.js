(function () {
  "use strict";
  var data = JSON.parse(document.getElementById("charts").textContent), drawn = [];
  // Charts sit above a table of the same figures (DS §8: charts never replace figures).
  function draw(id, series, horizontal) {
    var box = document.getElementById(id);
    box.textContent = "";
    if (!series.labels.length) { box.textContent = "Aucun travail planifié."; return; }
    var css = getComputedStyle(document.documentElement);
    function token(n) { return css.getPropertyValue(n).trim(); }
    var frame = box.appendChild(document.createElement("div"));
    frame.style.cssText = "position:relative;height:220px";
    var canvas = frame.appendChild(document.createElement("canvas"));
    canvas.setAttribute("aria-hidden", "true");
    var scale = {ticks: {color: token("--text-secondary")}, grid: {color: token("--border")}};
    drawn.push(new Chart(canvas, {type: "bar",
      data: {labels: series.labels, datasets: [{data: series.values.map(Number), backgroundColor: token("--accent")}]},
      options: {indexAxis: horizontal ? "y" : "x", maintainAspectRatio: false, animation: false,
        plugins: {legend: {display: false}}, scales: {x: scale, y: scale}}}));
    var table = box.appendChild(document.createElement("table"));
    table.className = "table table-sm mt-2";
    series.labels.forEach(function (label, i) {
      var tr = table.insertRow();
      tr.insertCell().textContent = label;
      var cell = tr.insertCell();
      cell.className = "text-end";
      cell.textContent = Number(series.values[i]).toLocaleString("fr-FR", {minimumFractionDigits: 2});
    });
  }
  function render() {
    drawn.splice(0).forEach(function (c) { c.destroy(); });
    draw("utilization", data.utilization_by_product, true);
    draw("mass", data.mass_by_sheet, false);
  }
  render();
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", render);
})();
