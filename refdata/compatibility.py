"""Which products may be cut from which sheets. In order of precedence:
1. impossible: no strategy accepts the pair, or one piece is larger than the sheet;
2. the recorded decision (Compatibility: allowed or blocked);
3. an active layout template: compatible without anything to enter;
4. otherwise not compatible.
An allowed pair without a template has PSF codes but cannot be calculated yet (E-TEMPLATE)."""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from core.models import ReferenceModel
from engine import psf
from engine.registry import STRATEGIES
from refdata.models import Compatibility, CuttingProduct, LayoutTemplate, Sheet
from refdata.specs import product_spec, sheet_spec

IMPOSSIBLE, BLOCKED, TEMPLATE, DECLARED, NONE = "impossible", "blocked", "template", "declared", "none"
COMPATIBLE = (TEMPLATE, DECLARED)
BLOCKED_MESSAGE = _("Paire produit / feuille bloquée dans les compatibilités.")


def strategies(product: CuttingProduct, sheet: Sheet) -> list[str]:
    """Strategy codes the engine accepts for the pair; none if the piece does not fit."""
    if not physically_fits(product, sheet):
        return []
    spec, blank = sheet_spec(sheet), product_spec(product)
    return [code for code, s in STRATEGIES.items() if s.supports(spec, blank)]


def blocked_pairs() -> set[tuple[int, int]]:
    return set(Compatibility.objects.filter(state=Compatibility.State.BLOCKED)
               .values_list("product_id", "sheet_id"))


def is_blocked(product: CuttingProduct, sheet: Sheet) -> bool:
    return Compatibility.objects.filter(product=product, sheet=sheet,
                                        state=Compatibility.State.BLOCKED).exists()


def psf_data(cuts: Mapping[str, tuple[str, str]]) -> dict[str, Any]:
    """Cascading lists of the PSF page: what each sheet accepts and what each record fixes."""
    products, sheets = records()
    pairs: dict[str, dict[str, list[str]]] = {}
    for row in matrix(products, sheets):
        for cell in row["cells"]:
            if cell["state"] in COMPATIBLE:
                executions = {psf.EXECUTION_BY_STRATEGY[s]
                              for s in strategies(row["product"], cell["sheet"])}
                pairs.setdefault(str(cell["sheet"].pk), {})[str(row["product"].pk)] = sorted(executions)
    codes = dict(Sheet.objects.exclude(dimension_code=None)
                 .values_list("pk", "dimension_code__code"))
    return {
        "pairs": pairs,
        "sheets": {str(s.pk): [codes.get(s.pk, ""), s.nature] for s in sheets},
        "products": {str(p.pk): [p.cut_reference.ref_type, p.cut_reference.cut] for p in products},
        "cuts": {cut: ref_type for cut, (ref_type, _label) in cuts.items()},
    }


def physically_fits(product: CuttingProduct, sheet: Sheet) -> bool:
    spec, blank = sheet_spec(sheet), product_spec(product)
    if not any(s.supports(spec, blank) for s in STRATEGIES.values()):
        return False
    if sheet.profile == Sheet.Profile.SCROLL:
        sides = (sheet.height, max(sheet.mean_width, sheet.bounding_width or sheet.mean_width))
    else:
        sides = (sheet.width, sheet.length)
    if product.geometry == CuttingProduct.Geometry.DISC:
        piece = (product.blank_diameter, product.blank_diameter)
    else:
        piece = (product.welding_height, product.blank_length)
    return all(p <= s for p, s in zip(sorted(piece), sorted(sides)))  # type: ignore[type-var,operator]


def evaluate(product: CuttingProduct, sheet: Sheet, decision: str, templated: bool) -> str:
    if not physically_fits(product, sheet):
        return IMPOSSIBLE
    if decision == Compatibility.State.BLOCKED:
        return BLOCKED
    if templated:
        return TEMPLATE
    return DECLARED if decision == Compatibility.State.ALLOWED else NONE


def records() -> tuple[list[CuttingProduct], list[Sheet]]:
    archived = ReferenceModel.Status.ARCHIVED
    return (list(CuttingProduct.objects.exclude(status=archived)
                 .select_related("cut_reference").order_by("code")),
            list(Sheet.objects.exclude(status=archived).order_by("internal_id")))


def matrix(products: Iterable[CuttingProduct], sheets: Iterable[Sheet]) -> list[dict[str, Any]]:
    """One row per product, one cell per sheet."""
    sheets = list(sheets)
    templated = set(LayoutTemplate.objects.filter(status=LayoutTemplate.Status.ACTIVE)
                    .values_list("product_id", "sheet_id"))
    decisions = {(c.product_id, c.sheet_id): c.state for c in Compatibility.objects.all()}
    rows = []
    for product in products:
        cells = []
        for sheet in sheets:
            key = (product.pk, sheet.pk)
            decision, has_template = decisions.get(key, ""), key in templated
            cells.append({"sheet": sheet, "decision": decision, "templated": has_template,
                          "state": evaluate(product, sheet, decision, has_template)})
        rows.append({"product": product, "cells": cells})
    return rows


def compatible_pairs() -> set[tuple[int, int]]:
    """(product pk, sheet pk) of every usable pair: the source of the cascading lists."""
    return {(row["product"].pk, cell["sheet"].pk) for row in matrix(*records())
            for cell in row["cells"] if cell["state"] in COMPATIBLE}


@transaction.atomic
def save_decisions(choices: Mapping[tuple[int, int], str]) -> int:
    """`""` returns a pair to automatic. Row by row, so the audit signals fire."""
    current = {(c.product_id, c.sheet_id): c
               for c in Compatibility.objects.select_for_update()}
    changed = 0
    for (product_id, sheet_id), state in choices.items():
        row = current.get((product_id, sheet_id))
        if state == (row.state if row else ""):
            continue
        if row is None:
            Compatibility.objects.create(product_id=product_id, sheet_id=sheet_id, state=state)
        elif not state:
            row.delete()
        else:
            row.state = state
            row.save()
        changed += 1
    return changed
