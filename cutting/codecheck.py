"""The words of the code check (FS §5.7), shared by wizard step 3 and the live JSON check.
The warning is never only a colour: it names the field, the typed value and the known value."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from cutting import entries
from cutting.display import LABELS
from cutting.explain import num
from engine import match
from refdata.models import PsfEntry

TITLES = {
    match.MATCH: (gettext_lazy("Entrée trouvée"), gettext_lazy(
        "Les valeurs saisies correspondent à une entrée enregistrée.")),
    match.CLOSE: (gettext_lazy("Erreur de saisie probable"), gettext_lazy(
        "Une seule dimension diffère d’une entrée enregistrée.")),
    match.SAME_PART: (gettext_lazy("Erreur de saisie probable ou nouvelle variante"), gettext_lazy(
        "Même feuille et même pièce qu’une entrée, avec d’autres dimensions.")),
    match.NEW: (gettext_lazy("Nouvelle codification"), gettext_lazy(
        "La codification ne correspond à aucune entrée existante : "
        "erreur de saisie ou nouvelle entrée PSF.")),
}
HINTS = {
    "H-SWAP": gettext_lazy("La longueur et la largeur du flan semblent inversées."),
    "H-BOUNDING-WIDTH": gettext_lazy(
        "La largeur hors tout (B) semble saisie à la place de la largeur moyenne (Ws)."),
    "H-FLAN-LENGTH": gettext_lazy("La longueur BBL est peu plausible pour ce diamètre."),
    "H-FLAN-HEIGHT": gettext_lazy("La hauteur du flan est peu plausible pour la hauteur de boîte."),
    "H-BLANK": gettext_lazy("Le diamètre du flan est peu plausible pour ce diamètre de boîte."),
}
FIELDS = {
    "thickness": gettext_lazy("Épaisseur"),
    "sheet_width": gettext_lazy("Largeur de feuille"),
    "sheet_length": gettext_lazy("Longueur de feuille"),
    "diameter": gettext_lazy("Diamètre"),
    "can_height": gettext_lazy("Hauteur boîte"),
    "flan_height": "Hw",
    "flan_length": "BBL",
    "cans_per_blank": gettext_lazy("Boîtes par flan"),
    "blank_diameter": gettext_lazy("Diamètre du flan"),
    "grade": gettext_lazy("Nuance / trempe"),
    "reserve_band": gettext_lazy("Réserve de soudure"),
    "overlap": gettext_lazy("Recouvrement"),
}


SIMPLE_HINTS = {
    "H-BOUNDING-WIDTH": gettext_lazy(
        "La largeur hors tout semble saisie à la place de la longueur moyenne de la feuille."),
    "H-FLAN-LENGTH": gettext_lazy("La largeur du flan est peu plausible pour ce diamètre."),
    "H-FLAN-HEIGHT": gettext_lazy(
        "La longueur du flan est peu plausible pour la hauteur de boîte."),
    "H-BLANK": gettext_lazy(
        "Le diamètre de la coupe circulaire est peu plausible pour ce diamètre de boîte."),
}


def notices(d: entries.Dimensioning, entry: PsfEntry) -> list[match.Difference]:
    """Temper and soudure values that differ: shown, without changing the result."""
    body = d.part == "body"
    return match.notices(
        {"grade": d.material.grade, "reserve_band": d.reserve_band if body else None,
         "overlap": d.overlap},
        {"grade": entry.sheet.grade, "reserve_band": entry.product.reserve_band,
         "overlap": entry.product.overlap_info})


def _value(value: Any) -> str:
    if value is None:
        return "—"
    return value if isinstance(value, str) else num(value)


def _difference(difference: match.Difference, simple: bool,
                cans: tuple[int, int]) -> dict[str, str]:
    """`cans` per flan of the typed and of the known values: simplified figures are per can."""
    values: list[Any] = [difference.typed, difference.known]
    if simple and difference.field == "flan_height":
        values = [None if v is None else v / u for v, u in zip(values, cans)]
    label = str((simple and LABELS.get(difference.field)) or FIELDS[difference.field])
    typed, known = map(_value, values)
    return {"field": difference.field, "label": label, "typed": typed, "known": known,
            "message": _("%(label)s : saisi %(typed)s, enregistré %(known)s") % {
                "label": label, "typed": typed, "known": known}}


def confirmation(d: entries.Dimensioning, simple: bool = False) -> dict[str, Any]:
    """What the confirmation of a new entry shows and asks (FS §10.2): the closest entry, its
    differences, and `retype`, the values to type again. `matched` when one now matches."""
    typed, entry, matched = entries.closest_entry(d)
    differences = match.differing(typed, entry.dimension_set()) if entry else ()
    fields = [x.field for x in differences] or (
        ["flan_height", "flan_length"] if d.part == "body" else ["blank_diameter"])
    cans = (d.cans_per_blank, entry.product.cans_per_blank if entry else 1)
    retype = {name: getattr(typed, name) for name in fields}
    if simple and retype.get("flan_height") is not None:
        retype["flan_height"] /= d.cans_per_blank
    return {"matched": matched, "closest": entry,
            "differences": [_difference(x, simple, cans) for x in differences],
            "retype": retype}


def report(d: entries.Dimensioning, result: match.CheckResult,
           entry: PsfEntry | None, simple: bool = False) -> dict[str, Any]:
    """JSON-ready result of `entries.check_code`; `entry` is the one it found."""
    title, message = TITLES[result.kind]
    found = None
    cans = (d.cans_per_blank, entry.product.cans_per_blank if entry else 1)
    if entry:
        height = entry.product.can_height
        found = {"id": entry.pk, "code": entry.article_code, "designation": entry.designation,
                 "can_height": None if height is None else num(height),
                 "status": entry.status}
    return {
        "kind": result.kind, "title": str(title), "message": str(message), "entry": found,
        # On a match these are the values the stored ones replace.
        "differences": [_difference(x, simple, cans) for x in result.differences] if entry else [],
        "hints": [{"code": h.code, "field": h.field, "message": str((simple and SIMPLE_HINTS.get(h.code)) or HINTS[h.code])}
                  for h in result.hints],
        "notices": [_difference(x, simple, cans) for x in notices(d, entry)] if entry else [],
        "can_use": entry is not None, "can_keep": result.kind != match.MATCH}
