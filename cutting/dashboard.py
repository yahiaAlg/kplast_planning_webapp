"""Dashboard figures (FS §13, DS §8). Read-only; numbers come from frozen snapshots."""
from __future__ import annotations

from typing import Any
from decimal import Decimal
from collections import defaultdict
from decimal import Decimal

from django.db.models import Count

from cutting.models import CuttingJob, PlanRevision
from refdata.models import RegisterItem

S = CuttingJob.Status
# "Planned": jobs whose current plan is approved, released or already executed.
PLANNED = (S.APPROVED, S.RELEASED, S.EXECUTED)
CENT = Decimal("0.01")


def _average(values: list[Decimal]) -> str | None:
    return str((sum(values, Decimal(0)) / len(values)).quantize(CENT)) if values else None


def _planned_rows() -> list[list[Any]]:
    """Latest revision of each planned job: (product, sheet, sheets, mass, utilization)."""
    rows = (PlanRevision.objects.filter(job__status__in=PLANNED, snapshot__isnull=False)
            .order_by("job_id", "-rev")
            .values_list("job_id", "product__code", "sheet__internal_id", "snapshot__plan__result__sheets",
                         "snapshot__plan__result__mass_kg",
                         "snapshot__plan__result__utilization_pct"))
    latest: dict[int, list[Any]] = {}
    for job_id, *row in rows:
        latest.setdefault(job_id, row)  # first row per job is its highest revision
    return list(latest.values())


def dashboard_data() -> dict[str, Any]:
    counts = dict(CuttingJob.objects.values_list("status").annotate(Count("pk")).order_by())
    sheets, mass, utilizations = 0, Decimal(0), []
    by_product = defaultdict(list)
    by_sheet: defaultdict[Any, Decimal] = defaultdict(Decimal)
    for product, sheet, count, kg, utilization in _planned_rows():
        sheets += count or 0
        mass += Decimal(kg or 0)
        by_sheet[sheet] += Decimal(kg or 0)
        if utilization:
            utilizations.append(Decimal(utilization))
            by_product[product].append(Decimal(utilization))
    open_items = RegisterItem.objects.filter(status=RegisterItem.Status.OPEN)
    return {
        "jobs_by_status": [{"status": value, "label": str(label), "count": counts.get(value, 0)}
                           for value, label in S.choices],
        "planned_sheets": sheets, "planned_mass_kg": str(mass.quantize(CENT)),
        "average_utilization": _average(utilizations),
        "open_register_count": open_items.count(), "open_register_items": open_items,
        # Chart.js series: pass through json_script; decimals are strings.
        "charts": {
            "utilization_by_product": {
                "labels": sorted(by_product),
                "values": [_average(by_product[k]) for k in sorted(by_product)]},
            "mass_by_sheet": {
                "labels": sorted(by_sheet),
                "values": [str(by_sheet[k].quantize(CENT)) for k in sorted(by_sheet)]}},
    }
