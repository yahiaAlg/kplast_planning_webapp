"""Smart detection while typing (update 3.5): what the screens show before anything is sent.
The server decides again on submit."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from typing import Any, cast
from urllib.parse import urlencode

from django.contrib.auth.models import User
from django.urls import reverse
from django.utils.translation import gettext as _, ngettext

from core.permissions import can
from cutting import entries
from cutting.codecheck import FIELDS
from cutting.display import LABELS
from cutting.planning import sheet_shape
from engine import match
from engine.material import sheet_width
from engine.types import EngineError
from refdata import lists
from refdata.models import PsfEntry, RawMaterial, Sheet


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


# --- Entries proposed while dimensions are typed (S4-S9) -------------------------------------
PARTS = {"body": "Corps 3 pièces", "drd": "DRD", "end": "END", "eoe": "EOE"}
MARGINS: dict[str, tuple[str, ...]] = {Sheet.MarginMode.PERCENT: ("margin_percent",), Sheet.MarginMode.BOTH: ("margin_left",),
           Sheet.MarginMode.EACH: ("margin_left", "margin_right")}


def _number(raw: object) -> Decimal | None:
    """A value being typed: None while it is not readable yet."""
    try:
        value = Decimal(str(raw or "").strip().replace(",", "."))
    except InvalidOperation:
        return None
    return value if value.is_finite() and 0 < value < 10**6 else None


def _label(name: str, simple: bool) -> str:
    return str((simple and LABELS.get(name)) or FIELDS[name])


def _shown(value: object) -> str:
    return _typed(value) if isinstance(value, Decimal) else str(value)


def per_can(values: match.DimensionSet) -> match.DimensionSet:
    """Simplified mode: Hw is read and typed per can."""
    if values.flan_height is None:
        return values
    return replace(values, flan_height=values.flan_height / (values.cans_per_blank or 1))


def summary(values: match.DimensionSet, simple: bool) -> str:
    """One line naming the typed or stored dimensions; what is not known is left out."""
    found = [PARTS[values.part]]
    if values.diameter is not None:
        found.append(f"Ø{_typed(values.diameter)}")
    if values.can_height is not None:
        found.append(f"h {_typed(values.can_height)}")
    for name, label in (("flan_height", _("flan") if simple else "Hw"),
                        ("flan_length", "×" if simple else "BBL"),
                        ("blank_diameter", _("flan Ø"))):
        value = getattr(values, name)
        if value is not None:
            found.append(f"{label} {_typed(value)}")
    if values.cans_per_blank and values.cans_per_blank > 1:
        found.append(_("%d boîtes par flan") % values.cans_per_blank)
    sheet = [_typed(v) for v in (values.thickness, values.sheet_width, values.sheet_length)
             if v is not None]
    if sheet:
        found.append(_("feuille %s mm") % " × ".join(sheet))
    return " · ".join(found)


def _typed_set(data: Mapping[str, Any], article: RawMaterial | None) -> match.DimensionSet:
    """What is typed so far. The article, when chosen, gives the steel, thickness and width,
    and a bundle its whole sheet."""
    part = str(data.get("part") or "body")
    cans = str(data.get("cans_per_blank") or "")
    values: dict[str, Any] = {
        name: _number(data.get(name)) for name in (
            "thickness", "sheet_width", "sheet_length", "diameter", "can_height",
            "flan_height", "flan_length", "blank_diameter")}
    values.update(part=part if part in PARTS else "body", nature=str(data.get("nature") or ""),
                  cans_per_blank=int(cans) if cans in ("1", "2") else None)
    if article:
        values.update(nature=article.nature, thickness=Decimal(article.thickness))
        if article.supply_form == RawMaterial.SupplyForm.BUNDLE:
            sheet = article.sheets.exclude(status=Sheet.Status.ARCHIVED).order_by("pk").first()
            _shape, width, length = sheet_shape(sheet) if sheet else ("", None, None)
            values.update(sheet_width=width, sheet_length=length)
        else:
            try:
                values["sheet_width"] = sheet_width(
                    Decimal(article.width), str(data.get("margin_mode") or "none"),
                    _number(data.get("margin_percent")),
                    _number(data.get("margin_left")) or Decimal(0),
                    _number(data.get("margin_right")) or Decimal(0))
            except EngineError:  # margins still being typed
                values["sheet_width"] = Decimal(article.width)
    return match.DimensionSet(**values)


def _fill(entry: PsfEntry, known: match.DimensionSet, article: RawMaterial | None
          ) -> dict[str, str]:
    """The form values of an entry, in the order the screen must set them. The screen ignores
    the names it has no field for."""
    body = known.part == "body"
    sheet, product = entry.sheet, entry.product
    values: dict[str, Any] = {"part": known.part}
    if article is None:
        values.update(nature=known.nature, thickness=known.thickness,
                      sheet_width=known.sheet_width)
    values.update({name: getattr(known, name) for name in (
        "diameter", "can_height", "sheet_length")})
    values["profile"] = sheet.profile
    if article and sheet.raw_material_id == article.pk and sheet.margin_mode in MARGINS:
        values["margin_mode"] = sheet.margin_mode
        values.update({name: getattr(sheet, name) for name in MARGINS[sheet.margin_mode]})
    values.update({name: getattr(known, name) for name in (
        "flan_height", "flan_length", "cans_per_blank", "blank_diameter")})
    if body:
        values.update(reserve_band=product.reserve_band, overlap=product.overlap_info)
    return {name: _shown(value) for name, value in values.items() if value not in (None, "")}


def soudure(entry: PsfEntry) -> dict[str, str]:
    """Reserve and overlap of a body entry: what an exact match fills (S8)."""
    values = {"reserve_band": entry.product.reserve_band, "overlap": entry.product.overlap_info}
    return {name: _shown(value) for name, value in values.items() if value is not None}


def _differences(typed: match.DimensionSet, known: match.DimensionSet, fixed: tuple[str, ...],
                 simple: bool) -> tuple[list[str], list[str]]:
    """(against what was typed, against what the chosen article fixes)."""
    changed, imposed = [], []
    if typed.part != known.part:
        changed.append(_("Type de pièce : saisi %(typed)s, enregistré %(known)s") % {
            "typed": PARTS[typed.part], "known": PARTS[known.part]})
    for name in match.NUMERIC:
        a, b = getattr(typed, name), getattr(known, name)
        if a is None or b is None or a == b:
            continue
        words = {"label": _label(name, simple), "typed": _shown(a), "known": _shown(b)}
        if name in fixed:
            imposed.append(_("%(label)s : %(known)s (matière choisie : %(typed)s)") % words)
        else:
            changed.append(_("%(label)s : saisi %(typed)s, enregistré %(known)s") % words)
    return changed, imposed


def suggestions(data: Mapping[str, Any], article: RawMaterial | None, field: str,
                simple: bool) -> dict[str, Any]:
    """The entries proposed under `field` (one of `match.SUGGESTED`). `data` is incomplete by
    nature: what cannot be read is left out."""
    text = str(data.get(field) or "").strip()
    typed = _typed_set(data, article)
    fixed: tuple[str, ...] = ()
    if article:
        bundle = article.supply_form == RawMaterial.SupplyForm.BUNDLE
        fixed = ("thickness", "sheet_width", *(("sheet_length",) if bundle else ()))
    own_width = article is not None and str(data.get("margin_mode") or "none") == "none"

    live = {e.pk: e for e in PsfEntry.objects.exclude(status=PsfEntry.Status.ARCHIVED)
            .select_related("sheet", "product__cut_reference")}
    known = {}
    for pk, entry in live.items():
        values = entry.dimension_set()
        if simple:
            values = per_can(values)
        # an entry cut from the chosen coil with margins is on the same sheet until they are typed
        if (own_width and article and typed.sheet_width is not None
                and entry.sheet.raw_material_id == article.pk):
            compared = replace(values, sheet_width=typed.sheet_width)
        else:
            compared = values
        known[pk] = (values, compared)

    found = []
    for key in match.suggest(typed, [(k, v[1]) for k, v in known.items()], field, text):
        values, compared = known[cast(int, key)]
        entry = live[cast(int, key)]
        changed, imposed = _differences(typed, compared, fixed, simple)
        found.append({
            "id": entry.pk, "code": entry.article_code or _("Sans code"),
            "designation": entry.designation, "values": summary(values, simple),
            "differs": changed + imposed, "imposed": imposed,
            "fill": _fill(entry, values, article)})
    message = "" if found or not text else _("Aucune entrée proche pour %(label)s %(value)s.") % {
        "label": _label(field, simple), "value": text}
    return {"field": field, "suggestions": found, "message": message}
