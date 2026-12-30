"""Smart detection while typing (update 3.5): what the screens show before anything is sent.
The server decides again on submit."""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any
from urllib.parse import urlencode

from django.contrib.auth.models import User
from django.urls import reverse
from django.utils.translation import gettext as _, ngettext

from core.permissions import can
from engine import match
from refdata import lists
from refdata.models import RawMaterial


def _typed(value: Decimal) -> str:
    """As typed in a French screen: decimal comma, no trailing zeros."""
    return f"{value.normalize():f}".replace(".", ",")


def _searched(values: Mapping[str, Any]) -> str:
    """"0,15 × 926 mm", followed by the form and steel type when chosen."""
    thickness, width = values.get("thickness"), values.get("width")
    if thickness is not None and width is not None:
        size = f" {_typed(thickness)} × {_typed(width)} mm"
    elif thickness is not None:
        size = _(" d’épaisseur %s mm") % _typed(thickness)
    elif width is not None:
        size = _(" de largeur %s mm") % _typed(width)
    else:
        size = ""
    chosen = []
    if supply_form := values.get("supply_form"):
        chosen.append(str(RawMaterial.SupplyForm(supply_form).label))
    if nature := values.get("nature"):
        chosen.append(lists.label(lists.NATURE, nature))
    return size + (f" ({', '.join(chosen)})" if chosen else "")


def _add_links(values: Mapping[str, Any]) -> dict[str, str]:
    """The article form filled with the typed values: in the popup, or as a page."""
    typed = {name: f"{v.normalize():f}" if isinstance(v, Decimal) else v
             for name, v in values.items() if v not in (None, "")}
    return {
        "popup": f"{reverse('core:quick_add', args=['refdata.rawmaterial'])}?{urlencode(typed)}",
        "page": f"{reverse('refdata:material_create')}?{urlencode({**typed, 'next': 'wizard'})}"}


def materials(user: User, values: Mapping[str, Any]) -> dict[str, Any]:
    """`values`: cleaned `MaterialFilterForm` data. `match` is set on a single answer to a
    search; `closest` and `add` only when nothing answers it."""
    values = {name: values.get(name) for name in ("supply_form", "nature", "thickness", "width")}
    searched = any(v not in (None, "") for v in values.values())
    live = RawMaterial.objects.exclude(status=RawMaterial.Status.ARCHIVED).filter(
        **{name: values[name] for name in ("supply_form", "nature") if values[name]})
    articles = list(live.order_by("designation", "pk"))
    thickness, width = values["thickness"], values["width"]
    keys = set(match.size_matches(thickness, width,
                                  [(a.pk, a.thickness, a.width) for a in articles]))
    found = [a for a in articles if a.pk in keys]
    result: dict[str, Any] = {
        "materials": [{"value": a.pk, "label": str(a)} for a in found],
        "match": None, "message": "", "closest": [], "add": None}
    if not searched:
        return result
    if len(found) == 1:
        result["match"] = found[0].pk
        result["message"] = _("Matière trouvée et sélectionnée : %s") % found[0]
    elif found:
        result["message"] = ngettext(
            "%d matière correspond : choisissez dans la liste.",
            "%d matières correspondent : choisissez dans la liste.", len(found)) % len(found)
    else:
        result["message"] = _("Aucune matière%s") % _searched(values)
        result["closest"] = [
            {"thickness": _typed(t), "width": _typed(w), "label": f"{_typed(t)} × {_typed(w)} mm"}
            for t, w in match.closest_sizes(thickness, width,
                                            [(a.thickness, a.width) for a in articles])]
        if can(user, "register_material"):
            result["add"] = _add_links(values)
    return result
