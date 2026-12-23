"""Read interface for later phase modules (requirements §15)."""
from __future__ import annotations

from typing import Any
from cutting.models import CuttingJob, PlanRevision
from cutting.models import PlanRevision


def released_plan(job: str, rev: int) -> dict[str, Any]:
    """`job` is the job number. Raises PlanRevision.DoesNotExist if not released."""
    revision = PlanRevision.objects.get(job__number=job, rev=rev, released_at__isnull=False)
    result = revision.snapshot["plan"]["result"]
    return {"sheet": revision.snapshot["references"]["sheet"]["internal_id"],
            "psf_code": revision.psf_code,
            "blanks": result["sheets"] * result["pieces_per_sheet"],
            "sheets": result["sheets"], "mass": result["mass_kg"]}
