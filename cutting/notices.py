"""Former-code and declared-count notices (FS §5.9, §6.5). Derived on each call, never
stored: only "Garder l'ancien code" is recorded. `actions` are those the user may take."""
from __future__ import annotations

from dataclasses import dataclass

from django.contrib.auth.models import User
from django.utils.translation import gettext_lazy as _

from core.errors import ServiceError
from core.permissions import can
from cutting import services
from cutting.models import DismissedNotice, PlanRevision
from cutting.planning import (build_plan, entry_of, former_code_on, last_move, sheet_shape,
                              variant_of)
from engine.defaults import default_layout
from engine.plan import calculate
from engine.types import EngineError
from refdata.models import CatalogueVersion, CuttingProduct, PsfEntry, RawMaterial, Sheet
from refdata.specs import product_spec, sheet_spec

S = services.S
UNRELEASED = (S.DRAFT, S.CALCULATED, S.SUBMITTED, S.APPROVED)


@dataclass(frozen=True)
class CodeNotice:
    entry: PsfEntry
    former: str
    current: str
    catalogue_version: int  # the one that moved the code
    actions: tuple[str, ...]  # "update" or "transform", "keep"

    @property
    def message(self) -> str:
        return _("Code modifié : %(old)s → %(new)s (catalogue v%(version)s). L'ancien code "
                 "reste valable.") % {"old": self.former, "new": self.current,
                                      "version": self.catalogue_version}


@dataclass(frozen=True)
class CountNotice:
    material: RawMaterial
    declared: int
    computed: int
    actions: tuple[str, ...]  # "correct_count", "correct_dimensions", "add_entry"
    entry: PsfEntry | None = None  # the one a layout variant would be added to

    @property
    def message(self) -> str:
        return _("Nombre déclaré %(declared)s, calculé %(computed)s.") % {
            "declared": self.declared, "computed": self.computed}


def _count_actions(user: User) -> tuple[str, ...]:
    correct = ("correct_count",) if can(user, "edit_reference") else ()
    return (*correct, "correct_dimensions", "add_entry")


def _code_notice(entry: PsfEntry, move_pk: int, former: str, since: int,
                 revision: PlanRevision | None, actions: tuple[str, ...]) -> list[CodeNotice]:
    if DismissedNotice.objects.filter(former_code_id=move_pk, revision=revision).exists():
        return []
    moved = CatalogueVersion.objects.filter(
        published_at__isnull=False, number__gt=since).order_by("number").first()
    if moved is None:  # the later version was deleted: there is no move to announce
        return []
    return [CodeNotice(entry, former, entry.article_code, moved.number, actions)]


def order_notices(user: User, revision: PlanRevision) -> list[CodeNotice | CountNotice]:
    """Actions are offered on the job's current revision only."""
    job = revision.job
    current = revision.pk == job.current_revision.pk
    found: list[CodeNotice | CountNotice] = []
    carried = former_code_on(revision)
    if carried:
        entry, move = carried
        actions: tuple[str, ...] = ()
        if current and can(user, "create_jobs"):
            if job.status in services.UPDATABLE:
                actions = ("update", "keep")
            elif job.status in services.TRANSFORMABLE:
                actions = ("transform", "keep")
        found += _code_notice(entry, move.pk, revision.psf_code,
                              move.catalogue_version.number, revision, actions)
    # The mismatch concerns Planners and Methods, until release.
    if current and job.status in UNRELEASED and can(user, "create_jobs"):
        differs = services.count_difference(revision)
        material = revision.sheet.raw_material
        if differs and material:
            found.append(CountNotice(material, differs["declared"], differs["computed"],
                                     _count_actions(user),
                                     entry_of(revision.product, revision.sheet)))
    return found


def entry_notices(user: User, entry: PsfEntry) -> list[CodeNotice]:
    move = last_move(entry)
    if move is None or move.code == entry.article_code:
        return []
    actions = ("keep",) if can(user, "create_jobs") else ()
    return _code_notice(entry, move.pk, move.code, move.catalogue_version.number, None, actions)


def _computed(product: CuttingProduct, sheet: Sheet) -> int | None:
    """Pieces per sheet (N x u) an order would get: from the saved entry and its variant, else
    with the default parameters. None when it cannot be calculated."""
    entry = entry_of(product, sheet)
    try:
        if entry:
            variant = variant_of(entry, sheet)
            template = variant.template if variant else entry.template
            strategy = template.strategy if template else default_layout(
                product.cut_reference.part_kind, product.diameter, sheet.profile)[0]
            count = build_plan(product, sheet, strategy).plan.layout.count
        else:
            strategy, params = default_layout(
                product.cut_reference.part_kind, product.diameter, sheet.profile)
            count = calculate(sheet_spec(sheet), product_spec(product), params,
                              strategy).layout.count
    except (ServiceError, EngineError):
        return None
    return count * product.cans_per_blank


def _matched_otherwise(product: CuttingProduct, sheet: Sheet, declared: int) -> bool:
    """A saved entry of the same part (type, diameter, can height) with other dimensions gives
    the declared count on this sheet (FS §6.5, third action)."""
    same_part = PsfEntry.objects.exclude(status=PsfEntry.Status.ARCHIVED).exclude(
        product=product).filter(
        product__diameter=product.diameter, product__can_height=product.can_height,
        sheet__nature=sheet.nature, sheet__thickness=sheet.thickness
    ).select_related("sheet", "product__cut_reference")
    return any(
        e.product.cut_reference.part_kind == product.cut_reference.part_kind
        and sheet_shape(e.sheet) == sheet_shape(sheet)
        and _computed(e.product, sheet) == declared for e in same_part)


def material_notices(user: User, material: RawMaterial) -> list[CountNotice]:
    product, declared = material.declared_product, material.declared_count
    if (product is None or declared is None or material.status == RawMaterial.Status.ARCHIVED
            or not can(user, "create_jobs")):
        return []
    sheet = material.sheets.exclude(status=Sheet.Status.ARCHIVED).order_by("pk").first()
    if sheet is None:
        return []
    computed = _computed(product, sheet)
    if computed is None or computed == declared or _matched_otherwise(product, sheet, declared):
        return []
    return [CountNotice(material, declared, computed, _count_actions(user),
                        entry_of(product, sheet))]
