"""Adapters from reference models to pure engine specs."""
from __future__ import annotations

from engine.numbers import ZERO

from typing import Any, Iterable
from refdata import lists
from refdata import workbook
from refdata.models import CatalogueVersion, CuttingProduct, LayoutTemplate, RegisterItem, Sheet, SourceDocument
from engine import psf
from engine.types import EngineError, ProductSpec, SheetSpec, TemplateParams
from refdata.models import CatalogueVersion, LayoutTemplate, RegisterItem


def sheet_spec(sheet: Sheet) -> SheetSpec:
    return SheetSpec(
        profile=sheet.profile, thickness=sheet.thickness, width=sheet.width,
        length=sheet.length, height=sheet.height, mean_width=sheet.mean_width,
        scroll_depth=sheet.scroll_depth,
        rolling_direction=sheet.rolling_direction or "length")


def product_spec(product: CuttingProduct) -> ProductSpec:
    return ProductSpec(
        geometry=product.geometry, welding_height=product.welding_height,
        blank_length=product.blank_length, inside_diameter=product.inside_diameter,
        blank_diameter=product.blank_diameter, cans_per_blank=product.cans_per_blank,
        reserve_band=product.reserve_band)


def template_params(template: LayoutTemplate) -> TemplateParams:
    names = ("t1", "t2", "web", "margin_side", "margin_top", "scroll_depth",
             "n", "m", "columns", "rows", "expected_count")
    return TemplateParams(
        min_edge_clearance=template.min_edge_clearance or ZERO,
        drawing_validated=template.validation == template.Validation.DRAWING,
        **{name: getattr(template, name) for name in names})


def published_catalogue() -> tuple[int | None, psf.Catalogue | None]:
    """(version number, psf.Catalogue) of the latest published version, or (None, None)."""
    version = (CatalogueVersion.objects.filter(published_at__isnull=False)
               .order_by("-number").first())
    if version is None:
        return None, None
    return version.number, psf.Catalogue(
        dimensions=dict(version.dimensioncodes.values_list("code", "label")),
        cuts={c.cut: (c.ref_type, c.label_fr) for c in version.cutreferences.all()},
        natures=lists.psf_natures())


def sheet_code(sheet: Sheet) -> psf.SheetCode:
    found = sheet.dimension_code  # a proposed place is not a code yet (BR-20)
    code = found.code if found and found.version.published_at else None
    return psf.SheetCode(code, sheet.nature)  # type: ignore[arg-type]  # engine: no strict Optional


def product_code(product: CuttingProduct) -> psf.ProductCode:
    return psf.ProductCode(product.cut_reference.ref_type, product.cut_reference.cut)


def register_warnings(products: Iterable[CuttingProduct] = (), sheets: Iterable[Sheet] = ()) -> list[dict[str, str]]:
    """Open register items touching the records (W-SRC)."""
    open_items = RegisterItem.objects.filter(status=RegisterItem.Status.OPEN)
    refs = set(open_items.filter(products__in=products).values_list("ref", flat=True))
    refs |= set(open_items.filter(sheets__in=sheets).values_list("ref", flat=True))
    return [{"code": "W-SRC", "register": ref, "severity": "warning"} for ref in sorted(refs)]


def browse_codes(catalogue: psf.Catalogue | None) -> list[dict[str, Any]]:
    """One row per (sheet, product, execution) of the active templates."""
    if catalogue is None:
        return []
    rows = {}
    templates = LayoutTemplate.objects.filter(status=LayoutTemplate.Status.ACTIVE).select_related(
        "sheet__dimension_code", "product__cut_reference").order_by(
        "sheet__internal_id", "product__code", "strategy")
    for t in templates:
        try:
            parsed, warnings = psf.for_plan(
                catalogue, sheet_code(t.sheet), product_code(t.product), t.strategy)
        except EngineError as error:
            parsed, warnings = None, [{"code": error.code}]
        execution = psf.EXECUTION_BY_STRATEGY[t.strategy]
        rows[t.sheet_id, t.product_id, execution] = {
            "sheet": t.sheet, "product": t.product,
            "code": parsed.code if parsed else "",
            "designation": parsed.designation if parsed else "",
            "warning": warnings[0]["code"] if warnings else ""}
        line = workbook.line(t.product.code, t.sheet.internal_id)
        if line:
            rows[t.sheet_id, t.product_id, execution].update(
                code=line["code"], designation=line["designation"], warning="")
    return list(rows.values())
