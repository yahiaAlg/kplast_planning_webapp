"""Estimate pins and machine lists: a gear only."""
from __future__ import annotations

from typing import Any

from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from core.quick import Quick, register


def _gear(title: Any, page: str) -> Quick:
    return Quick(title, lambda: reverse(f"estimation:{page}"))


def register_all() -> None:
    for key, title, page in (
            ("estimation.consumptionrate", _("Taux"), "rate_list"),
            ("estimation.unitprice", _("Prix"), "price_list"),
            ("estimation.machine", _("Machines"), "machine_list"),
            ("estimation.machineprofile", _("Profils"), "machine_list")):
        register(key, _gear(title, page))
