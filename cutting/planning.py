"""Calculation with database references: preview, comparison and snapshots."""
from __future__ import annotations

from typing import Any, Mapping
from decimal import Decimal
from django.db.models import QuerySet
from cutting.models import Approval, CuttingJob, LayoutTemplate, OrderEntry, PlanRevision
from refdata import workbook
from refdata.models import (CuttingProduct, FormerCode, LayoutVariant, PsfEntry, Sheet,
                            dimension_set)
from engine.types import TemplateParams
import hashlib
import json
from dataclasses import dataclass, replace

from django.utils.translation import gettext_lazy as _

from core.audit import serialize
from core.errors import ServiceError, engine_message
from core.models import ReferenceModel
from engine import psf
from engine.balance import count_check
from engine.defaults import default_layout
from engine.plan import PlanResult, calculate, compare, computed_params
from engine.registry import STRATEGIES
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
    # A variant's parameters apply to its own entry only (variant_of).
    found = LayoutTemplate.objects.filter(product=product, sheet=sheet,
                                          layout_variants__isnull=True)
    found = (found.filter(status=Status.ACTIVE) if strict
             else found.exclude(status=Status.ARCHIVED))
    return found.order_by("status", "-version")


def _base_template(templates: QuerySet[LayoutTemplate]) -> LayoutTemplate:
    base = templates.filter(validation="drawing").first() or templates.first()
    if base is None:
        raise ServiceError("E-TEMPLATE", _("Aucun gabarit pour ce produit sur cette feuille."),
                           "sheet_id", 422)
    return base


def entry_of(product: CuttingProduct, sheet: Sheet) -> PsfEntry | None:
    """The live entry of the pair, else the one of the same dimensions saved on another
    article's sheet (FS §5.6). There is at most one: identical sets are saved once."""
    live = PsfEntry.objects.exclude(status=Status.ARCHIVED).select_related("sheet", "template")
    return (live.filter(product=product, sheet=sheet).first()
            or live.filter(product=product, sheet__profile=sheet.profile,
                           fingerprint=dimension_set(sheet, product).fingerprint()).first())


def same_entry(entry: PsfEntry, product: CuttingProduct, sheet: Sheet) -> bool:
    """Whether an order on this pair is still an order of the entry."""
    return entry.product_id == product.pk and (
        entry.sheet_id == sheet.pk or entry_of(product, sheet) == entry)


def variant_of(entry: PsfEntry | None, sheet: Sheet) -> LayoutVariant | None:
    """The entry's layout variant on this sheet's bundle article (FS §6.5)."""
    if entry is None:
        return None
    return LayoutVariant.objects.filter(
        entry=entry, template__sheet=sheet).select_related("template").first()


def _source_sheet(entry: PsfEntry | None, product: CuttingProduct, sheet: Sheet,
                  strict: bool) -> Sheet:
    """Where the templates come from: the entry's sheet, unless this one has its own drawing."""
    if entry and not _templates(product, sheet, strict).filter(validation="drawing").exists():
        return entry.sheet
    return sheet


def _record_warnings(strict: bool, entry: PsfEntry | None, variant: LayoutVariant | None,
                     product: CuttingProduct, sheet: Sheet,
                     template: LayoutTemplate | None) -> list[dict[str, str]]:
    """A draft variant, or a draft sheet of another article, is calculable with a warning
    even for an active entry; release refuses it."""
    lenient: list[Any] = [variant.template] if variant else []
    if entry and sheet.pk != entry.sheet_id:
        lenient.append(sheet)
    others = [r for r in (product, sheet, template, entry) if r not in lenient]
    return (reference_warnings(strict, *others) + reference_warnings(False, *lenient))[:1]


def sheet_shape(sheet: Sheet) -> tuple[str, Decimal, Decimal]:
    """Profile and size: (SW, SL), or (H, Ws) of a scroll sheet."""
    if sheet.profile == Sheet.Profile.SCROLL:
        return sheet.profile, sheet.height, sheet.mean_width  # type: ignore[return-value]
    return sheet.profile, sheet.width, sheet.length  # type: ignore[return-value]


def last_move(entry: PsfEntry) -> FormerCode | None:
    """The former code left by the shift that gave the entry its present code."""
    return entry.former_codes.select_related("catalogue_version").order_by(
        "-catalogue_version__number", "-pk").first()


def former_code_on(revision: PlanRevision) -> tuple[PsfEntry, FormerCode] | None:
    """(entry, last move) when the revision carries a code its entry has left (FS §5.9).
    A code is read with its catalogue version: a reused one is not a former one."""
    if not revision.psf_code:
        return None
    link = OrderEntry.objects.filter(revision=revision).select_related("entry").first()
    entry = link.entry if link else entry_of(revision.product, revision.sheet)
    if entry is None or revision.psf_code == entry.article_code:
        return None
    calculated = (revision.snapshot or {}).get("catalogue_version") or 0
    if not entry.former_codes.filter(
            code=revision.psf_code, catalogue_version__number__gte=calculated).exists():
        return None
    move = last_move(entry)
    assert move is not None
    return entry, move


def _needs_active(entry: PsfEntry | None, strict: bool) -> bool:
    """A draft entry is ordered with its draft records; release refuses them."""
    return strict and not (entry and entry.status == Status.DRAFT)


def resolve_params(product: CuttingProduct, sheet: Sheet, strategy: str, strict: bool,
                   own: LayoutTemplate | None = None) -> tuple[LayoutTemplate | None, TemplateParams]:
    """The strategy's own template, else web and margins of the drawing template."""
    templates = _templates(product, sheet, strict)
    exact = templates.filter(strategy=strategy).first()
    if own and own.strategy == strategy and own.status != Status.ARCHIVED:
        exact = own  # a manual entry keeps its own technical parameters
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


def material_warnings(sheet: Sheet) -> list[dict[str, str]]:
    """A draft article is calculable with a warning; release needs it active (FS §6.3)."""
    material = sheet.raw_material
    if material is None:  # sheet not linked to an article yet
        return []
    if material.status == Status.ARCHIVED:
        raise ServiceError("E-REF", _("Référence non active : %(ref)s") % {"ref": material},
                           status=400)
    return ([{"code": "W-DRAFT-MATERIAL", "severity": "warning"}]
            if material.status == Status.DRAFT else [])


def count_mismatch(sheet: Sheet, product: CuttingProduct, pieces_per_sheet: int,
                   cans_per_blank: int) -> tuple[int, int] | None:
    """(declared, computed), both as N x u, when the bundle's declared count for this part
    differs from the layout (FS §6.5, BR-26)."""
    material = sheet.raw_material
    if material is None or material.declared_product_id != product.pk:
        return None
    declared, computed = material.declared_count, pieces_per_sheet * cans_per_blank
    if declared is None or count_check(declared, computed) != "mismatch":
        return None
    return declared, computed


def build_plan(product: CuttingProduct, sheet: Sheet, strategy: str, quantity: int | None = None, reject: Decimal | int = 0, unit: str = "blanks", strict: bool = False) -> Built:
    if strict and compatibility.is_blocked(product, sheet):
        raise ServiceError("E-COMPAT", compatibility.BLOCKED_MESSAGE, "sheet_id", 422)
    entry = entry_of(product, sheet)
    manual = entry if entry and entry.origin == PsfEntry.Origin.MANUAL else None
    strict = _needs_active(entry, strict)
    variant = variant_of(entry, sheet)
    own = variant.template if variant else manual.template if manual else None
    template, params = resolve_params(
        product, _source_sheet(entry, product, sheet, strict), strategy, strict, own)
    warnings = _record_warnings(strict, entry, variant, product, sheet, template)
    try:
        plan = calculate(sheet_spec(sheet), product_spec(product), params, strategy,
                         quantity, reject, unit)
    except EngineError as error:
        raise ServiceError.from_engine(error) from error
    warnings += material_warnings(sheet)
    differs = count_mismatch(sheet, product, plan.layout.count, product.cans_per_blank)
    if differs:
        warnings.append({"code": "W-COUNT", "severity": "warning",
                         "declared": str(differs[0]), "computed": str(differs[1])})

    number, catalogue = published_catalogue()
    parsed, code_warnings = None, [{"code": "W-NOCODE", "severity": "warning"}]
    if catalogue:
        try:
            parsed, code_warnings = psf.for_plan(
                catalogue, sheet_code(sheet), product_code(product), strategy)
        except EngineError as error:  # calculable, but not releasable
            code_warnings = [{"code": error.code, "severity": "warning"}]
    code, designation = (parsed.code, parsed.designation) if parsed else ("", "")
    line = workbook.line(product.code, sheet.internal_id) or (
        workbook.line(product.code, entry.sheet.internal_id) if entry else None)
    if line:  # workbook code and wording win over the generated ones
        code, designation, code_warnings = line["code"], line["designation"], []
    elif manual:
        designation = manual.designation
        if manual.proposed_dimension or manual.proposed_cut or not manual.article_code:
            code, code_warnings = "", [{"code": "W-NOCODE", "severity": "warning"}]
        else:
            code, code_warnings = manual.article_code, []
    plan.warnings += warnings + code_warnings + register_warnings([product], [sheet])
    return Built(plan, template, code, designation, number)


def preview(**inputs: Any) -> dict[str, Any]:
    """Body of POST calc/preview/."""
    built = build_plan(**inputs)
    return {**built.plan.to_dict(), "catalogue_version": built.catalogue_version,
            "psf_code": built.psf_code or None}


def compare_layouts(product: CuttingProduct, sheet: Sheet, quantity: int | None = None, reject: Decimal | int = 0, unit: str = "blanks", strict: bool = False) -> dict[str, Any]:
    """Body of POST calc/compare/."""
    entry = entry_of(product, sheet)
    strict = _needs_active(entry, strict)
    variant = variant_of(entry, sheet)
    base = variant.template if variant else _base_template(
        _templates(product, _source_sheet(entry, product, sheet, strict), strict))
    warnings = _record_warnings(strict, entry, variant,
                                product, sheet, base)
    try:
        report = compare(sheet_spec(sheet), product_spec(product), template_params(base),
                         quantity, reject, unit, template_strategy=base.strategy)
    except EngineError as error:
        raise ServiceError.from_engine(error) from error
    for entry in report["entries"]:
        if "error" in entry:
            failure = entry["error"]
            failure["message"] = engine_message(failure["code"], "", failure["message"])
    warnings += material_warnings(sheet)
    return {**report, "warnings": warnings + register_warnings([product], [sheet])}


def estimate_on(entry: PsfEntry, sheet: Sheet, quantity: int | None = None,
                reject: Decimal | int = 0, unit: str = "cans") -> PlanResult:
    """Count of a saved entry's part on a bundle's sheet, of any size (FS §6.5,
    _Estimation par codification_). Nothing is saved."""
    product = entry.product
    variant = variant_of(entry, sheet)
    template = variant.template if variant else entry.template
    default, params = default_layout(
        product.cut_reference.part_kind, product.diameter, sheet.profile)
    strategy = default
    if template:
        strategy, params = template.strategy, template_params(template)
        if sheet_shape(template.sheet) != sheet_shape(sheet):
            # Counts fixed by a drawing hold for its own sheet size only.
            params = computed_params(params)
            if sheet.scroll_depth:
                params = replace(params, scroll_depth=sheet.scroll_depth)
    if not STRATEGIES[strategy].supports(sheet_spec(sheet), product_spec(product)):
        strategy = default
    try:
        return calculate(sheet_spec(sheet), product_spec(product), params, strategy,
                         quantity, reject, unit)
    except EngineError as error:
        raise ServiceError.from_engine(error) from error


def build_snapshot(revision: PlanRevision, built: Built) -> dict[str, Any]:
    product, sheet, template = revision.product, revision.sheet, built.template
    drawing = (template.drawing if template else None) or sheet.source_document
    records = {"product": product, "sheet": sheet, "template": template,
               "cut_reference": product.cut_reference,
               "dimension_code": sheet.dimension_code, "drawing": drawing,
               "raw_material": sheet.raw_material}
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
