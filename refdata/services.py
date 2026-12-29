"""Raw material registration and validation (FS §3, §6.3). Atomic and role-checked; audit entries
come from the model signals."""
from __future__ import annotations

from typing import Any

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _

from core.context import acting_as
from core.errors import ServiceError
from core.permissions import require
from engine.codify import dimension_key
from refdata.models import DimensionCode, RawMaterial, Sheet

MATERIAL_FIELDS = frozenset((
    "article_code", "supply_form", "description", "nature", "grade", "thickness", "width",
    "sheet_length", "profile", "scroll_depth", "sheets_per_bundle", "declared_count",
    "declared_product", "hs_code"))


def duplicates(material: RawMaterial) -> QuerySet[RawMaterial]:
    """Other articles of the same supply form, steel, temper and size (FS §6.3)."""
    same = RawMaterial.objects.filter(
        supply_form=material.supply_form, nature=material.nature, grade=material.grade,
        thickness=material.thickness, width=material.width)
    if material.supply_form == RawMaterial.SupplyForm.BUNDLE:
        same = same.filter(sheet_length=material.sheet_length)
    return same.exclude(pk=material.pk)


def register_material(user: User, *, confirm_duplicate: bool = False,
                      **fields: Any) -> RawMaterial:
    """Saved as `draft`. A bundle gets its sheet record with it. `confirm_duplicate` says the
    user has seen the existing article (see `duplicates`)."""
    require(user, "register_material")
    if unknown := set(fields) - MATERIAL_FIELDS:
        raise TypeError(f"Unexpected fields: {', '.join(sorted(unknown))}")
    taken = ServiceError("E-DUPLICATE-CODE", _("Ce code article existe déjà."), "article_code")
    material = RawMaterial(**fields)
    with acting_as(user), transaction.atomic():
        code = (material.article_code or "").strip()
        if code and RawMaterial.objects.filter(article_code=code).exists():
            raise taken
        try:
            material.full_clean()
        except ValidationError as error:
            errors = getattr(error, "error_dict", {})
            field = next((f for f in errors if f != "__all__"), "")
            raise ServiceError("E-INPUT", error.messages[0], field, 400) from None
        existing = duplicates(material).first()
        if existing and not confirm_duplicate:
            raise ServiceError("E-DUPLICATE", _("Un article identique existe déjà : %s. "
                                                "Confirmez pour en créer un autre.") % existing)
        try:
            with transaction.atomic():
                material.save()
        except IntegrityError:  # the same code saved meanwhile
            raise taken from None
        if material.supply_form == RawMaterial.SupplyForm.BUNDLE:
            _bundle_sheet(material)
    return material


def _bundle_sheet(material: RawMaterial) -> Sheet:
    scroll = material.profile == Sheet.Profile.SCROLL
    size = {"height" if scroll else "width": material.width,
            "mean_width" if scroll else "length": material.sheet_length}
    sheet = Sheet(
        internal_id=f"SH-F-{material.pk}", raw_material=material, nature=material.nature,
        grade=material.grade, thickness=material.thickness, profile=material.profile,
        profile_value=material.profile_value,
        scroll_depth=material.scroll_depth, dimension_code=_size_code(material), **size)
    sheet.full_clean()
    sheet.save()
    return sheet


def _size_code(material: RawMaterial) -> DimensionCode | None:
    """The dimension code a sheet of the same size already carries (FS §5.2)."""
    wanted = dimension_key(material.thickness, material.width, material.sheet_length)
    for sheet in Sheet.objects.filter(
            dimension_code__isnull=False, thickness=material.thickness).select_related(
            "dimension_code").order_by("dimension_code__code", "pk"):
        scroll = sheet.profile == Sheet.Profile.SCROLL
        if wanted == dimension_key(sheet.thickness, sheet.height if scroll else sheet.width,
                                   sheet.mean_width if scroll else sheet.length):
            return sheet.dimension_code
    return None


def validate_material(user: User, material: RawMaterial) -> RawMaterial:
    """Methods or Administrator: the article, and a bundle's sheet, become `active`."""
    require(user, "validate_entries")
    with acting_as(user), transaction.atomic():
        locked = RawMaterial.objects.select_for_update().get(pk=material.pk)
        if locked.status != RawMaterial.Status.DRAFT:
            raise ServiceError("E-STATE", _("Action impossible dans l'état actuel."))
        locked.status = RawMaterial.Status.ACTIVE
        locked.save(update_fields=["status", "updated_at"])
        if locked.supply_form == RawMaterial.SupplyForm.BUNDLE:
            for sheet in locked.sheets.filter(status=Sheet.Status.DRAFT):
                sheet.status = Sheet.Status.ACTIVE
                sheet.save(update_fields=["status", "updated_at"])
    return locked


def set_material_archived(user: User, material: RawMaterial, archived: bool) -> RawMaterial:
    """Methods or Administrator. A restored article is a `draft` again, to be validated."""
    require(user, "edit_reference")
    with acting_as(user), transaction.atomic():
        locked = RawMaterial.objects.select_for_update().get(pk=material.pk)
        if (locked.status == RawMaterial.Status.ARCHIVED) == archived:
            raise ServiceError("E-STATE", _("Action impossible dans l'état actuel."))
        locked.status = RawMaterial.Status.ARCHIVED if archived else RawMaterial.Status.DRAFT
        locked.save(update_fields=["status", "updated_at"])
    return locked


def correct_declared_count(user: User, material: RawMaterial, count: int) -> RawMaterial:
    """A bundle's declared pieces per sheet, one of the ways out of a mismatch (FS §6.5).
    Methods or Administrator."""
    require(user, "edit_reference")
    with acting_as(user), transaction.atomic():
        locked = RawMaterial.objects.select_for_update().get(pk=material.pk)
        if locked.status == RawMaterial.Status.ARCHIVED or locked.declared_product_id is None:
            raise ServiceError("E-STATE", _("Action impossible dans l'état actuel."))
        locked.declared_count = count
        try:
            locked.full_clean()
        except ValidationError as error:
            raise ServiceError("E-INPUT", error.messages[0], "declared_count", 400) from None
        locked.save(update_fields=["declared_count", "updated_at"])
    return locked
