"""Figures of a stored estimate. Quantities and costs come from its lines, never recomputed."""
from __future__ import annotations

from datetime import date

from typing import Any, Iterable
from estimation.models import Estimate, EstimateLine
from decimal import Decimal

from django.utils.translation import gettext as _

from estimation.models import Material
from estimation.services import priced_total
from refdata.models import CanFormat, CuttingProduct


def lines_of(estimate: Estimate) -> list[Any]:
    """Lines with `rate_version` / `price_version` as used: `line.rate.version` may be newer."""
    lines: list[Any] = list(estimate.lines.select_related("can_format").order_by(
        "month", "can_format__name", "part", "material", "pk"))
    rates, prices = (estimate.versions_used.get(k, {}) for k in ("rates", "prices"))
    for line in lines:
        line.rate_version = rates.get(str(line.rate_id))
        line.price_version = prices.get(str(line.unit_price_id))
    return lines


def demand_rows(estimate: Estimate) -> list[dict[str, Any]]:
    formats = CanFormat.objects.in_bulk([d["can_format"] for d in estimate.demand])
    return [{**d, "can_format": formats.get(d["can_format"])} for d in estimate.demand]


def cost_chart(lines: Iterable[EstimateLine]) -> dict[str, Any]:
    """Cost per month, stacked by material (DS §8). Unpriced lines are left out."""
    months = sorted({line.month for line in lines})
    costs: dict[str, dict[date, Decimal]] = {}
    for line in lines:
        if line.cost is not None:
            row = costs.setdefault(line.material, dict.fromkeys(months, Decimal(0)))
            row[line.month] += line.cost
    return {"labels": [f"{m:%Y-%m}" for m in months],
            "datasets": [{"material": code, "label": str(Material(code).label),
                          "data": [float(row[m]) for m in months]}
                         for code, row in costs.items()]}


def csv_table(estimate: Estimate) -> tuple[list[Any], list[Any]]:
    """Header and rows: materials and cost, then hours and load, warnings and versions."""
    used = estimate.versions_used
    parts = dict(CuttingProduct.Role.choices)
    header = [_("Mois"), _("Format"), _("Pièce"), _("Matière"), _("Quantité"), _("Unité"),
              _("Feuilles"), _("Prix"), _("Coût (DZD)"), _("Version taux"), _("Version prix"),
              _("Dont chute de marges")]
    rows = [[f"{line.month:%Y-%m}", line.can_format.name, line.get_part_display(),
             line.get_material_display(), line.quantity, line.unit, line.sheets, line.price,
             line.cost, line.rate_version, line.price_version, line.margin_scrap]
            for line in lines_of(estimate)]
    total = _("Sous-total partiel") if estimate.is_partial else _("Total")
    rows += [[total, "", "", "", "", "", "", "", priced_total(estimate)], [],
             [_("Mois"), _("Format"), _("Pièce"), _("Ressource"), _("Heures"), _("Charge")]]
    rows += [[r["month"], r["format"], parts.get(r["part"], ""), r["resource"], Decimal(r["hours"]),
              Decimal(r["load"])] for r in estimate.resources]
    rows += [[], [_("Avertissements")]]
    rows += [[w["code"], *(f"{k}={v}" for k, v in w.items() if k not in ("code", "severity"))]
             for w in estimate.warnings]
    rows += [[], [_("Estimation"), estimate.name],
             [_("Version du moteur"), used.get("engine_version")]]
    return header, rows
