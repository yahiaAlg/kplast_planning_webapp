"""Calculation with database references: preview, comparison and snapshots."""
from __future__ import annotations

from typing import Any, Mapping
from decimal import Decimal
from django.db.models import QuerySet
from cutting.models import Approval, CuttingJob, LayoutTemplate, PlanRevision
from refdata.models import CuttingProduct, Sheet
from engine.types import TemplateParams
import hashlib
import json
from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _

from core.audit import serialize
from core.errors import ServiceError, engine_message
from core.models import ReferenceModel
from engine import psf
from engine.plan import PlanResult, calculate, compare, computed_params
from engine.types import EngineError
from refdata import compatibility
from refdata.models import LayoutTemplate
from refdata.specs import (product_code, product_spec, published_catalogue,
                           register_warnings, sheet_code, sheet_spec, template_params)

Status = ReferenceModel.Status


@dataclass
class Built:
    plan: PlanResult
    template: LayoutTemplate | None
    psf_code: str
    designation: str
    catalogue_version: int | None


def _templates(product: CuttingProduct, sheet: Sheet, strict: bool) -> QuerySet[LayoutTemplate]:
    found = LayoutTemplate.objects.filter(product=product, sheet=sheet)
    found = (found.filter(status=Status.ACTIVE) if strict
             else found.exclude(status=Status.ARCHIVED))
    return found.order_by("status", "-version")


def _base_template(templates: QuerySet[LayoutTemplate]) -> LayoutTemplate:
    base = templates.filter(validation="drawing").first() or templates.first()
    if base is None:
        raise ServiceError("E-TEMPLATE", _("Aucun gabarit pour ce produit sur cette feuille."),
                           "sheet_id", 422)
    return base


def resolve_params(product: CuttingProduct, sheet: Sheet, strategy: str, strict: bool) -> tuple[LayoutTemplate | None, TemplateParams]:
    """The strategy's own template, else web and margins of the drawing template."""
    templates = _templates(product, sheet, strict)
    exact = templates.filter(strategy=strategy).first()
    if exact:
        return exact, template_params(exact)
    return None, computed_params(template_params(_base_template(templates)))


def reference_warnings(strict: bool, *records: Any) -> list[dict[str, str]]:
    """Archived is always refused; draft is refused for jobs, flagged in previews."""
    warnings = []
    for record in filter(None, records):
        if record.status == Status.ARCHIVED or (strict and record.status != Status.ACTIVE):
            raise ServiceError("E-REF", _("Référence non active : %(ref)s") % {"ref": record},
                               status=400)
        if record.status == Status.DRAFT:
            warnings.append({"code": "W-DRAFT-REF", "severity": "warning"})
    return warnings[:1]


def build_plan(product: CuttingProduct, sheet: Sheet, strategy: str, quantity: int | None = None, reject: Decimal | int = 0, unit: str = "blanks", strict: bool = False) -> Built:
    if strict and compatibility.is_blocked(product, sheet):
        raise ServiceError("E-COMPAT", compatibility.BLOCKED_MESSAGE, "sheet_id", 422)
    template, params = resolve_params(product, sheet, strategy, strict)
    warnings = reference_warnings(strict, product, sheet, template)
    try:
        plan = calculate(sheet_spec(sheet), product_spec(product), params, strategy,
                         quantity, reject, unit)
    except EngineError as error:
        raise ServiceError.from_engine(error) from error

    number, catalogue = published_catalogue()
    parsed, code_warnings = None, [{"code": "W-NOCODE", "severity": "warning"}]
    if catalogue:
        try:
            parsed, code_warnings = psf.for_plan(
                catalogue, sheet_code(sheet), product_code(product), strategy)
        except EngineError as error:  # calculable, but not releasable
            code_warnings = [{"code": error.code, "severity": "warning"}]
    plan.warnings += warnings + code_warnings + register_warnings([product], [sheet])
    return Built(plan, template, parsed.code if parsed else "",
                 parsed.designation if parsed else "", number)


def preview(**inputs: Any) -> dict[str, Any]:
    """Body of POST calc/preview/."""
    built = build_plan(**inputs)
    return {**built.plan.to_dict(), "catalogue_version": built.catalogue_version,
            "psf_code": built.psf_code or None}


def compare_layouts(product: CuttingProduct, sheet: Sheet, quantity: int | None = None, reject: Decimal | int = 0, unit: str = "blanks", strict: bool = False) -> dict[str, Any]:
    """Body of POST calc/compare/."""
    base = _base_template(_templates(product, sheet, strict))
    warnings = reference_warnings(strict, product, sheet, base)
    try:
        report = compare(sheet_spec(sheet), product_spec(product), template_params(base),
                         quantity, reject, unit, template_strategy=base.strategy)
    except EngineError as error:
        raise ServiceError.from_engine(error) from error
    for entry in report["entries"]:
        if "error" in entry:
            failure = entry["error"]
            failure["message"] = engine_message(failure["code"], "", failure["message"])
    return {**report, "warnings": warnings + register_warnings([product], [sheet])}


def build_snapshot(revision: PlanRevision, built: Built) -> dict[str, Any]:
    product, sheet, template = revision.product, revision.sheet, built.template
    drawing = (template.drawing if template else None) or sheet.source_document
    records = {"product": product, "sheet": sheet, "template": template,
               "cut_reference": product.cut_reference,
               "dimension_code": sheet.dimension_code, "drawing": drawing}
    return {
        "job": revision.job.number, "rev": revision.rev,
        "inputs": {"strategy": revision.strategy, "quantity": revision.quantity,
                   "reject_allowance": str(revision.reject_allowance),
                   "unit": revision.job.unit},
        "references": {k: serialize(v) if v else None for k, v in records.items()},
        "catalogue_version": built.catalogue_version,
        "psf_code": built.psf_code, "designation": built.designation,
        "plan": built.plan.to_dict(),
        "comparison": compare_layouts(product, sheet, revision.quantity,
                                      revision.reject_allowance, revision.job.unit, strict=True),
    }


def digest(snapshot: Mapping[str, Any]) -> str:
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()
