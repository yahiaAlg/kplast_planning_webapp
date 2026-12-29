/* Sort buttons and a filter row on every table[data-table].
   data-table="": the rows of the page are sorted and filtered here. A header without text, or with
   data-nosort, gets no control; a cell's data-sort replaces its text for sorting.
   data-table="server": paginated list; the headers with data-col are sent to the server
   (core/tables.py) and only the rows and page links are replaced. */
(function () {
  "use strict";
  function fold(text) {  // same rules as core/tables.py
    return text.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
      .replace(/,/g, ".").replace(/\s+/g, " ").trim().replace(/(\d) (?=\d)/g, "$1");
  }
  function sortValue(cell) {
    var text = fold(cell.dataset.sort || cell.textContent), m;
    if (!text || text === "—") return null;
    if ((m = text.match(/^(?:(\d\d)\/)?(\d\d)\/(\d{4})/))) return Number(m[3] + m[2] + (m[1] || "00"));
    if ((m = text.match(/^-?\d+(\.\d+)?(?=$| ?%| [^\d\/])/))) return Number(m[0]);
    return text;
  }
  function compare(a, b) {
    var na = typeof a === "number", nb = typeof b === "number";
    if (na && nb) return a - b;
    if (na !== nb) return na ? -1 : 1;
    return a.localeCompare(b, "fr", {numeric: true});
  }

  document.querySelectorAll("table[data-table]").forEach(function (table) {
    var server = table.dataset.table === "server", body = table.tBodies[0];
    var head = table.tHead && table.tHead.rows[0];
    if (!head || !body) return;
    // a lone cell is the "nothing here" message
    var rows = Array.from(body.rows).filter(function (r) { return r.cells.length > 1; });
    if (!server && !rows.length) return;
    var params = new URLSearchParams(location.search);
    var sort = server ? params.get("sort") || "" : "";
    var filterRow = document.createElement("tr"), inputs = [], columns = [];
    filterRow.className = "table-filters";

    Array.from(head.cells).forEach(function (th, index) {
      var cell = filterRow.appendChild(document.createElement("th"));
      var label = th.textContent.trim();
      var key = server ? th.dataset.col : (label && !th.hasAttribute("data-nosort") ? String(index) : "");
      if (!key) return;
      var button = document.createElement("button");
      button.type = "button";
      button.className = "sort-btn";
      button.append(label, document.createElement("i"));
      th.textContent = "";
      th.append(button);
      button.addEventListener("click", function () {
        sort = sort === key ? "-" + key : sort === "-" + key ? "" : key;
        mark();
        apply();
      });
      var input = document.createElement("input");
      input.type = "search";
      input.className = "form-control form-control-sm";
      input.placeholder = "…";
      input.setAttribute("aria-label", "Filtrer : " + label);
      if (server) input.value = params.get("f_" + key) || "";
      input.addEventListener("input", function () { later(); });
      cell.append(input);
      inputs.push({key: key, index: index, input: input});
      columns.push({key: key, th: th, icon: button.lastChild});
    });
    if (!columns.length) return;
    table.tHead.append(filterRow);

    function mark() {
      columns.forEach(function (c) {
        var state = sort === c.key ? "ascending" : sort === "-" + c.key ? "descending" : "none";
        c.th.setAttribute("aria-sort", state);
        c.icon.className = "bx " + {none: "bx-sort-alt-2", ascending: "bx-up-arrow-alt", descending: "bx-down-arrow-alt"}[state];
      });
    }
    mark();

    var timer;
    function later() {
      clearTimeout(timer);
      timer = setTimeout(apply, server ? 350 : 0);
    }

    var none;
    function applyHere() {
      var wanted = inputs.map(function (c) { return {index: c.index, text: fold(c.input.value)}; })
        .filter(function (c) { return c.text; });
      var order = rows.slice(), index = Number(sort.replace("-", "")), down = sort.charAt(0) === "-";
      if (sort) order.sort(function (a, b) {
        var x = sortValue(a.cells[index]), y = sortValue(b.cells[index]);
        if (x === null || y === null) return (x === null) - (y === null);  // empty cells last
        return down ? compare(y, x) : compare(x, y);
      });
      var shown = 0;
      order.forEach(function (row) {
        row.hidden = !wanted.every(function (c) { return fold(row.cells[c.index].textContent).indexOf(c.text) >= 0; });
        if (!row.hidden) shown++;
        body.append(row);
      });
      if (!none) {
        none = body.insertRow();
        none.insertCell().colSpan = head.cells.length;
        none.cells[0].textContent = "Aucun résultat.";
      }
      body.append(none);
      none.hidden = shown > 0;
    }

    var request = 0;
    function address() {
      var url = new URL(location.href);
      url.searchParams.delete("page");
      if (sort) url.searchParams.set("sort", sort); else url.searchParams.delete("sort");
      inputs.forEach(function (c) {
        if (c.input.value.trim()) url.searchParams.set("f_" + c.key, c.input.value.trim());
        else url.searchParams.delete("f_" + c.key);
      });
      return url;
    }
    function applyThere() {
      var url = address(), mine = ++request;
      history.replaceState(null, "", url);
      fetch(url).then(function (r) {
        if (!r.ok || r.redirected) throw new Error(r.status);
        return r.text();
      }).then(function (html) {
        if (mine !== request) return;  // a newer keystroke is on its way
        var page = new DOMParser().parseFromString(html, "text/html");
        var found = page.querySelector('table[data-table="server"]');
        if (!found) throw new Error("no table");
        body.replaceChildren.apply(body, Array.from(found.tBodies[0].rows));
        var old = table.closest("section").querySelector("[data-pager]");
        if (old) old.remove();
        var pager = page.querySelector("[data-pager]");
        if (pager) table.closest("section").append(pager);
      }).catch(function () { location.assign(url); });
    }
    function apply() { if (server) applyThere(); else applyHere(); }

    // the filter form above the list keeps the column sort and filters
    if (server) document.querySelectorAll('main form[method="get"]').forEach(function (form) {
      form.addEventListener("formdata", function (e) {
        address().searchParams.forEach(function (value, name) {
          if (name === "sort" || name.indexOf("f_") === 0) e.formData.set(name, value);
        });
      });
    });
  });
})();
