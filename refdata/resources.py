"""django-import-export resources: CSV tables, and the batch check of article codes."""
from __future__ import annotations

from typing import Any, Callable, Mapping, TypeVar
from decimal import Decimal
from import_export.fields import Field
from tablib import Dataset
from django.db.models import QuerySet
from engine import psf
from refdata import workbook
from refdata.models import CatalogueVersion, CuttingProduct, LayoutTemplate, RegisterItem, Sheet, SourceDocument
_T = TypeVar("_T")
from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from import_export import fields, instance_loaders, resources

from engine import psf
from refdata.models import CuttingProduct, RegisterItem, Sheet
from refdata.specs import product_code, sheet_code


class _TableResource(resources.ModelResource):
    """Keeps Python values: core.exports writes decimals and neutralises formulas."""
    titles: dict[str, Any] = {}  # headers of columns that are not model fields

    def export_field(self, field: Field, instance: Any, **kwargs: Any) -> Any:
        name = self.get_field_name(field)
        computed = getattr(self, f"dehydrate_{name}", None)
        if computed:
            return computed(instance)
        display = getattr(instance, f"get_{name}_display", None)
        return str(display()) if display else getattr(instance, name)

    def get_export_headers(self, selected_fields: Any = None) -> list[str]:
        return [str(self.titles.get(name) or self._meta.model._meta.get_field(name).verbose_name)
                for name in self.get_export_order()]

    def table(self, queryset: QuerySet[Any]) -> tuple[list[str], list[Any]]:
        """(header, rows) for core.exports.csv_response."""
        data = self.export(queryset=queryset)
        return data.headers, list(data)


class SheetResource(_TableResource):
    area = fields.Field()
    mass = fields.Field()
    titles = {"area": _("surface (m²)"), "mass": _("masse (kg)")}

    class Meta:
        model = Sheet
        fields = export_order = (
            "internal_id", "dimension_code", "nature", "grade", "thickness", "profile", "width",
            "length", "height", "mean_width", "bounding_width", "scroll_depth",
            "rolling_direction", "status", "version", "area", "mass")

    def dehydrate_area(self, sheet: Sheet) -> Decimal:
        return (sheet.area_mm2 / 10**6).quantize(sheet.thickness)

    def dehydrate_mass(self, sheet: Sheet) -> Decimal:
        return sheet.mass_kg.quantize(sheet.thickness)


class CuttingProductResource(_TableResource):
    class Meta:
        model = CuttingProduct
        fields = export_order = (
            "code", "geometry", "role", "cut_reference", "diameter", "can_height",
            "welding_height", "blank_length", "inside_diameter", "blank_diameter",
            "cans_per_blank", "reserve_band", "status", "version")


class RegisterItemResource(_TableResource):
    linked_sheets = fields.Field()
    linked_products = fields.Field()
    titles = {"linked_sheets": _("feuilles"), "linked_products": _("produits")}

    class Meta:
        model = RegisterItem
        fields = export_order = (
            "ref", "source", "location", "original", "conflicting", "impact", "applied",
            "decision", "status", "linked_sheets", "linked_products")

    def dehydrate_linked_sheets(self, item: RegisterItem) -> str:
        return ", ".join(str(sheet) for sheet in item.sheets.all())

    def dehydrate_linked_products(self, item: RegisterItem) -> str:
        return ", ".join(str(product) for product in item.products.all())


class ArticleCodeResource(resources.Resource):
    """FS §5.5: each imported code is parsed and checked against the catalogue and the sheet
    and product named on its row. A failing code is rejected and listed, never corrected.
    The data model has no article table, so nothing is stored."""

    class Meta:
        import_id_fields = ()
        instance_loader_class = instance_loaders.BaseInstanceLoader
        skip_diff = True

    def __init__(self, catalogue: psf.Catalogue, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.catalogue = catalogue
        self.sheets = {s.internal_id: s for s in Sheet.objects.select_related("dimension_code")}
        self.products = {p.code: p for p in
                         CuttingProduct.objects.select_related("cut_reference")}
        self.accepted: list[Any] = []

    def get_instance(self, instance_loader: Any, row: Any) -> None:
        return None

    def init_instance(self, row: Any = None) -> SimpleNamespace:
        return SimpleNamespace(pk=None)

    def save_instance(self, instance: Any, is_create: bool, row: Any, **kwargs: Any) -> None:
        pass

    def _target(self, row: Any, name: str, known: Mapping[str, Any], convert: Callable[[Any], _T], errors: list[ValidationError]) -> _T | None:
        value = row.get(name, "")
        if not value:
            return None
        if value not in known:
            errors.append(ValidationError(_("Référence inconnue : %(v)s"), code="E-INPUT",
                                          params={"v": value}))
            return None
        return convert(known[value])

    def before_import_row(self, row: Any, **kwargs: Any) -> None:
        rows = workbook.listed(row["code"].upper(), row.get("sheet") or "", row.get("product") or "")
        if rows:  # workbook codes are accepted as written
            names = {r["designation"] for r in rows}
            self.accepted.append({"line": row["line"], "code": rows[0]["code"],
                                  "designation": " / ".join(sorted(names))})
            return
        errors: list[ValidationError] = []
        sheet = self._target(row, "sheet", self.sheets, sheet_code, errors)
        product = self._target(row, "product", self.products, product_code, errors)
        parsed = psf.parse(row["code"].upper(), self.catalogue, sheet, product)
        errors += [ValidationError(f"{s.name} {s.value} : {s.message}",
                                   code=psf.ERROR_CODES.get(s.name, "E-CODE"))
                   for s in parsed.segments if not s.valid]
        if errors:
            raise ValidationError(errors)
        self.accepted.append({"line": row["line"], "code": parsed.code,
                              "designation": parsed.designation})

    def check(self, dataset: Dataset) -> dict[str, Any]:
        """JSON-safe report. `dataset` columns: line, code, sheet, product."""
        # raise_errors would also stop at the first rejected code; crashes are re-raised below.
        result = self.import_data(dataset, dry_run=True, raise_errors=False)
        if result.has_errors():
            errors = result.base_errors or result.row_errors()[0][1]
            raise errors[0].error
        rejected = []
        for invalid in result.invalid_rows:
            row = dict(zip(dataset.headers, dataset[invalid.number - 1]))
            rejected.append({**row, "errors": [
                {"code": e.code, "message": str(message)}
                for e in invalid.error.error_list for message in e]})
        return {"total": len(dataset), "accepted": self.accepted, "rejected": rejected}
