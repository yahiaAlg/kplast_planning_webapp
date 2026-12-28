/* Simplified drawing: touching (or clicking) a piece shows its number and size. */
(function () {
  "use strict";
  var out = document.getElementById("piece-info"), chosen = null;
  if (!out) return;
  document.querySelectorAll(".plan .piece").forEach(function (piece) {
    piece.addEventListener("click", function () {
      if (chosen) chosen.setAttribute("fill-opacity", "0");
      chosen = piece;
      piece.setAttribute("fill-opacity", "0.2");
      out.textContent = "Pièce " + piece.dataset.n + " : " + piece.dataset.size;
    });
  });
})();
