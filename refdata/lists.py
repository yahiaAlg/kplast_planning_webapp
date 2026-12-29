"""Editable value lists (update 3.4): steel natures, sheet profiles, rolling directions.

Built-in values stay in code; added values are `ListValue` rows. `base` names the built-in value
whose calculation an added value follows, so the engine only ever reads built-ins, except for the
steel nature, whose code is the PSF digit."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

NATURE, PROFILE, DIRECTION = "nature", "profile", "direction"
TITLES = {NATURE: _("Natures d'acier"), PROFILE: _("Profils de feuille"),
          DIRECTION: _("Sens de laminage")}
BUILT_IN: dict[str, dict[str, Any]] = {
    NATURE: {"1": _("Fer blanc EN 10202"), "2": _("Fer chromé (ECCS/TFS) EN 10202")},
    PROFILE: {"rect": _("Rectangulaire"), "scroll": _("Zig-zag")},
    DIRECTION: {"length": _("Parallèle à la longueur"), "width": _("Parallèle à la largeur")},
}
STEEL_WORDS = {"1": "Fer Blanc", "2": "Fer ECCS"}  # designation wording of the built-ins
PSF_WORDS = {"1": "Fer blanc", "2": "Fer chromé"}


def _rows(name: str) -> Any:
    from refdata.models import ListValue  # models use this module for display
    return ListValue.objects.filter(list=name)


def added(name: str, keep: Any = None) -> list[Any]:
    """Added values on offer; `keep` stays listed although archived."""
    return [v for v in _rows(name).order_by("order", "label")
            if not v.archived or v.code == keep or v.pk == keep]


def label(name: str, code: Any) -> str:
    if code in BUILT_IN[name]:
        return str(BUILT_IN[name][code])
    found = _rows(name).filter(code=code).first() if code else None
    return found.label if found else str(code or "")


def base(name: str, code: str) -> str:
    if code in BUILT_IN[name]:
        return code
    found = _rows(name).filter(code=code).first()
    return found.base if found else ""


def nature_choices(keep: Any = None) -> list[tuple[str, Any]]:
    return [*BUILT_IN[NATURE].items(), *((v.code, v.label) for v in added(NATURE, keep))]


def steel_word(code: str) -> str:
    return STEEL_WORDS.get(str(code)) or label(NATURE, str(code))


def psf_natures() -> dict[str, str]:
    return {**PSF_WORDS, **{v.code: v.label for v in _rows(NATURE)}}
