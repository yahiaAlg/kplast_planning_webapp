"""What a page shows in the Simplifié mode (FS §11.5), from a snapshot only."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Mapping, cast

from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from cutting.drawing import render_simple
from cutting.explain import simple_explain, simple_figures, simple_table


# The workbook's words for what is typed. A flan's "Longueur" is Hw per can, its "Largeur" BBL.
LABELS = {
    "thickness": gettext_lazy("Épaisseur"),
    "sheet_width": gettext_lazy("Largeur (feuille)"),
    "sheet_length": gettext_lazy("Longueur (feuille)"),
    "can_height": gettext_lazy("Hauteur boîte"),
    "margin_mode": gettext_lazy("Marges latérales"),
    "flan_height": gettext_lazy("Dimension flan : Longueur"),
    "flan_length": gettext_lazy("Dimension flan : Largeur"),
    "blank_diameter": gettext_lazy("Coupe circulaire : Diamètre"),
    "reserve_band": gettext_lazy("Largeur de soudure (bande réservée)"),
    "overlap": gettext_lazy("Recouvrement de soudure"),
}


def is_simple(user: Any) -> bool:
    profile = getattr(user, "profile", None)
    return bool(profile and profile.effective_display_mode == "simple")


def convert(values: Mapping[str, Any], show: bool) -> dict[str, Any]:
    """Typed strings between Hw (stored) and Hw per can (shown): `show` divides, else
    multiplies. An incomplete or wrong value is left as typed, for the form to refuse."""
    out = {name: values.get(name) for name in values}
    try:
        cans = int(out.get("cans_per_blank") or 1)
        length = Decimal(cast(str, out["flan_height"]))
        if abs(length.adjusted()) < 9:  # a huge exponent would write a huge string
            length = length / cans if show else length * cans
            out["flan_height"] = f"{length.normalize():f}"
    except (KeyError, TypeError, ValueError, ArithmeticError):
        pass
    return out


def simple_view(snapshot: Mapping[str, Any], title: str, grey: bool = False) -> dict[str, Any]:
    computed = snapshot["plan"]["data_status"] == "computed"
    return {"svg": mark_safe(render_simple(snapshot, title, grey)),  # render_simple escapes its text
            "figures": simple_figures(snapshot), "table": simple_table(snapshot),
            "explain": simple_explain(snapshot),
            "status": _("Calculé, non vérifié sur plan") if computed
            else _("Vérifié sur plan technique")}
