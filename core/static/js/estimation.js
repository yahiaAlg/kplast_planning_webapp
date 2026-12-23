(function () {
  "use strict";
  var add = document.getElementById("add-row");
  if (add) add.addEventListener("click", function () {
    var total = document.getElementById("id_demand-TOTAL_FORMS"), n = Number(total.value);
    if (n >= 120) return;
    var html = document.getElementById("empty-row").innerHTML.replaceAll("__prefix__", n);
    document.getElementById("rows").insertAdjacentHTML("beforeend", html);
    total.value = n + 1;
  });
  var source = document.getElementById("chart");
  if (!source || !window.Chart) return;
  var data = JSON.parse(source.textContent);
  var colors = ["#0f766e", "#2563eb", "#b45309", "#7c3aed", "#be123c", "#15803d", "#0891b2", "#a16207", "#64748b", "#c026d3"];
  data.datasets.forEach(function (d, i) { d.backgroundColor = colors[i % colors.length]; });
  var chart = new Chart(document.getElementById("cost"), {type: "bar", data: data,
    options: {maintainAspectRatio: false, scales: {x: {stacked: true}, y: {stacked: true}}}});
  function theme() {
    var css = getComputedStyle(document.documentElement);
    chart.options.color = css.getPropertyValue("--text-secondary").trim();
    Object.values(chart.options.scales).forEach(function (s) {
      s.ticks = {color: chart.options.color}; s.grid = {color: css.getPropertyValue("--border").trim()};
    });
    chart.options.plugins.legend.labels.color = chart.options.color;
    chart.update();
  }
  theme();
  new MutationObserver(theme).observe(document.documentElement, {attributes: true, attributeFilter: ["data-bs-theme"]});
})();
