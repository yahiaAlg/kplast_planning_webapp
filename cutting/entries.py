"""Saving a new PSF entry, ordering from an entry and validating it (FS §5.6-§5.9, §10.1).

A new entry is a draft. Codes it only proposes are held in the reservation catalogue version
(number 0, never published) until it is validated."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, cast

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.audit import log_action
from core.context import acting_as
from core.errors import ServiceError
from core.permissions import require
from cutting import services
from cutting.models import CuttingJob, OrderEntry, PlanRevision
from cutting.planning import build_plan, digest, sheet_shape, variant_of
from engine import codify, match
from engine.balance import check_soudure
from engine.defaults import CANS_PER_BLANK, RESERVE_BAND, WELD_OVERLAP, default_layout
from engine.material import sheet_width
from engine.psf import EXECUTION_BY_STRATEGY, FAMILY, PHASE
from engine.types import EngineError
from refdata import lists
from refdata import workbook
from refdata.models import (RESERVED_VERSION, CatalogueVersion, CutReference, CuttingProduct,
                            DimensionCode, FormerCode, LayoutTemplate, LayoutVariant,
                            PsfEntry, RawMaterial, Sheet, Strategy, dimension_set)

Status = PsfEntry.Status
PARTS = ("body", "drd", "end", "eoe")
ROLES = {"body": "body", "drd": "body", "end": "bottom", "eoe": "top"}
CUT_LABELS = {"body": "3 pièces Ø{} mm", "drd": "DRD Ø{} mm", "end": "END {} mm",
              "eoe": "EOE {} mm"}
OVERRIDES = frozenset(("t1", "t2", "web", "margin_side", "margin_top", "min_edge_clearance",
                       "scroll_depth"))


@dataclass(frozen=True)
class Dimensioning:
    """What steps 1 and 2 collect. A bundle fixes the sheet, so its sheet fields stay empty
    (BR-24). `flan_height` is Hw, `flan_length` is BBL."""
    material: RawMaterial
    part: str
    diameter: Decimal
    can_height: Decimal | None = None
    sheet_length: Decimal | None = None  # SL, or Ws
    profile: str = ""  # empty: rect for bodies, scroll for discs
    margin_mode: str = "none"
    margin_percent: Decimal | None = None
    margin_left: Decimal = Decimal(0)
    margin_right: Decimal = Decimal(0)
    flan_height: Decimal | None = None
    flan_length: Decimal | None = None
    cans_per_blank: int = CANS_PER_BLANK
    blank_diameter: Decimal | None = None
    reserve_band: Decimal = RESERVE_BAND
    overlap: Decimal | None = None
    strategy: str = ""  # empty: the default of FS §9.5
    params: Mapping[str, Decimal] | None = None


def _invalid(message: Any, field: str = "") -> ServiceError:
    return ServiceError("E-INPUT", message, field, 400)


def _clean(record: models.Model) -> None:
    try:
        record.full_clean()
    except ValidationError as error:
        errors = getattr(error, "error_dict", {})
        field = next((f for f in errors if f != "__all__"), "")
        raise _invalid(error.messages[0], field) from None


def check_inputs(d: Dimensioning) -> None:
    if d.material.status == Status.ARCHIVED:
        raise ServiceError("E-REF", _("Référence non active : %(ref)s") % {"ref": d.material},
                           "material", 400)
    if d.part not in PARTS:
        raise _invalid(_("Type de pièce inconnu."), "part")
    needed = ["diameter"]
    needed += ["flan_height", "flan_length"] if d.part == "body" else ["blank_diameter"]
    if d.part in ("body", "drd"):
        needed.append("can_height")
    for name in needed:
        value = getattr(d, name)
        if value is None or value <= 0:
            raise _invalid(_("Valeur manquante ou invalide."), name)
    if d.cans_per_blank < 1:
        raise _invalid(_("Valeur manquante ou invalide."), "cans_per_blank")
    if d.strategy and d.strategy not in Strategy.values:
        raise _invalid(_("Stratégie inconnue."), "strategy")
    if set(d.params or ()) - OVERRIDES:
        raise _invalid(_("Paramètre technique inconnu."), "params")
    if d.part == "body":
        try:
            check_soudure(d.reserve_band, d.overlap)
        except EngineError as error:
            raise ServiceError.from_engine(error) from error


def _sheet_for(d: Dimensioning) -> Sheet:
    """The article's own sheet of that size, else a new unsaved draft one (coil only)."""
    material = d.material
    live = material.sheets.exclude(status=Status.ARCHIVED).order_by("pk")
    if material.supply_form == RawMaterial.SupplyForm.BUNDLE:
        if d.sheet_length or d.profile or d.margin_mode != Sheet.MarginMode.NONE:
            raise _invalid(_("Un fardeau fixe la feuille."), "sheet_length")
        sheet = live.first()
        if sheet is None:
            raise _invalid(_("Ce fardeau n'a pas de feuille."), "material")
        return sheet
    if d.sheet_length is None or d.sheet_length <= 0:
        raise _invalid(_("Valeur manquante ou invalide."), "sheet_length")
    profile = d.profile or (Sheet.Profile.RECT if d.part == "body" else Sheet.Profile.SCROLL)
    try:
        width = sheet_width(Decimal(material.width), d.margin_mode, d.margin_percent,
                            d.margin_left, d.margin_right)
    except EngineError as error:
        raise _invalid(_("Les marges doivent être positives et laisser une largeur utile."),
                       "margin_mode") from error
    scroll = profile == Sheet.Profile.SCROLL
    size = {"height" if scroll else "width": width,
            "mean_width" if scroll else "length": d.sheet_length}
    margins = {"margin_mode": d.margin_mode, "margin_percent": d.margin_percent,
               "margin_left": d.margin_left, "margin_right": d.margin_right}
    return live.filter(profile=profile, **size, **margins).first() or Sheet(
        raw_material=material, nature=material.nature, grade=material.grade,
        thickness=material.thickness, profile=profile, **size, **margins,
        profile_value=material.profile_value if profile == material.profile else None)


def _typed(d: Dimensioning, sheet: Sheet) -> match.DimensionSet:
    scroll = sheet.profile == Sheet.Profile.SCROLL
    body = d.part == "body"
    values: dict[str, Any] = dict(
        nature=d.material.nature, thickness=Decimal(d.material.thickness),
        sheet_width=sheet.height if scroll else sheet.width,
        sheet_length=sheet.mean_width if scroll else sheet.length,
        part=d.part, diameter=d.diameter,
        can_height=d.can_height if d.part in ("body", "drd") else None,
        flan_height=d.flan_height if body else None,
        flan_length=d.flan_length if body else None,
        cans_per_blank=d.cans_per_blank if body else None,
        blank_diameter=None if body else d.blank_diameter)
    return match.DimensionSet(**values)


def _saved_sets() -> list[tuple[int, match.DimensionSet]]:
    live = PsfEntry.objects.exclude(status=Status.ARCHIVED).select_related(
        "sheet", "product__cut_reference")
    return [(e.pk, e.dimension_set()) for e in live]


def _check(typed: match.DimensionSet) -> match.CheckResult:
    scrolls = Sheet.objects.filter(profile=Sheet.Profile.SCROLL).exclude(status=Status.ARCHIVED)
    return match.check(typed, _saved_sets(),
                       list(scrolls.values_list("mean_width", "bounding_width")))


def check_code(d: Dimensioning) -> match.CheckResult:
    """FS §5.7; `entry` of the result is the id of the entry found."""
    check_inputs(d)
    return _check(_typed(d, _sheet_for(d)))


def live_check(d: Dimensioning, direct: bool) -> tuple[match.DimensionSet, match.CheckResult, bool]:
    """For the check while typing: (typed values as compared, result, whether exactly one
    entry matches). `direct`: typed without an article, `d.material` is not saved."""
    check_inputs(d)
    if direct:
        profile = d.profile or (Sheet.Profile.RECT if d.part == "body" else Sheet.Profile.SCROLL)
        scroll = profile == Sheet.Profile.SCROLL
        sheet = Sheet(profile=profile, **{
            "height" if scroll else "width": Decimal(d.material.width),
            "mean_width" if scroll else "length": d.sheet_length})
    else:
        sheet = _sheet_for(d)
    typed = _typed(d, sheet)
    result = _check(typed)
    single = result.kind == match.MATCH and len(match.matching(typed, _saved_sets())) == 1
    return typed, result, single


def closest_entry(d: Dimensioning) -> tuple[match.DimensionSet, PsfEntry | None, bool]:
    """For the confirmation of a new entry (FS §10.2): (typed values as compared, closest
    saved entry, whether one now matches)."""
    check_inputs(d)
    typed = _typed(d, _sheet_for(d))
    result = _check(typed)
    key = result.entry if result.entry is not None else match.closest(typed, _saved_sets())
    entry = PsfEntry.objects.select_related("sheet", "product").filter(
        pk=cast(int, key)).first() if key is not None else None
    return typed, entry, result.kind == match.MATCH


@dataclass(frozen=True)
class Source:
    """A registered article giving a typed sheet."""
    material: RawMaterial
    sheet: Sheet | None  # whose margins give the size; None: a coil at its full width
    size: tuple[Decimal, Decimal]  # the article's (width, length), within tolerance of the typed


def find_materials(d: Dimensioning) -> list[Source]:
    """The articles of the typed sheet (FS §5.7, §10.1): same steel type and thickness, size
    within the code-check tolerance; exact sizes, when any, leave the others out. `d.material`
    is not saved: it holds the typed steel, thickness and sheet width. A coil matches by its own
    width, or by a sheet already cut from it with margins."""
    profile = d.profile or (Sheet.Profile.RECT if d.part == "body" else Sheet.Profile.SCROLL)
    width, length = Decimal(d.material.width), cast(Decimal, d.sheet_length)

    def near(name: str, known: Decimal, typed: Decimal) -> bool:
        return abs(known - typed) <= match.TOLERANCE[name]

    found: list[Source] = []
    for material in RawMaterial.objects.exclude(status=Status.ARCHIVED).filter(
            nature=d.material.nature, thickness=d.material.thickness).order_by("designation", "pk"):
        live = material.sheets.exclude(status=Status.ARCHIVED).order_by("pk")
        coil = material.supply_form == RawMaterial.SupplyForm.COIL
        options: list[tuple[Sheet | None, Decimal, Decimal]] = (
            [(None, material.width, length)] if coil else [])
        for sheet in live if coil else live[:1]:
            shape, sheet_w, sheet_l = sheet_shape(sheet)
            if shape == profile and near("sheet_length", sheet_l, length):
                options.append((sheet, sheet_w, sheet_l))
        options = [o for o in options if near("sheet_width", o[1], width)]
        if options:  # the closest width; the full coil on a tie
            best, sheet_w, sheet_l = min(options, key=lambda o: abs(o[1] - width))
            found.append(Source(material, best, (sheet_w, sheet_l)))
    return [s for s in found if s.size == (width, length)] or found


def _published() -> CatalogueVersion | None:
    return CatalogueVersion.objects.filter(published_at__isnull=False).order_by("-number").first()


def _reservation() -> CatalogueVersion:
    """Locked until commit, so two saves cannot take the same place or the same dimensions."""
    version, _new = CatalogueVersion.objects.get_or_create(
        number=RESERVED_VERSION,
        defaults={"notes": "Codes proposés aux entrées à valider : jamais publiée."})
    return CatalogueVersion.objects.select_for_update().get(pk=version.pk)


def _propose(typed: match.DimensionSet, strategy: str, published: CatalogueVersion | None,
             reserved: CatalogueVersion) -> codify.Proposal:
    codes: list[tuple[str, codify.DimensionKey]] = []
    held: list[tuple[str, codify.DimensionKey]] = []
    for sheet in Sheet.objects.filter(dimension_code__version__published_at__isnull=False) \
            .exclude(status=Status.ARCHIVED).select_related("dimension_code"):
        scroll = sheet.profile == Sheet.Profile.SCROLL
        codes.append((sheet.dimension_code.code, codify.dimension_key(  # type: ignore[union-attr]
            sheet.thickness, sheet.height if scroll else sheet.width,  # type: ignore[arg-type]
            sheet.mean_width if scroll else sheet.length)))  # type: ignore[arg-type]
    for version, found in ((published, codes), (reserved, held)):
        rows = version.dimensioncodes.all() if version else []
        found += [(r.code, codify.dimension_key(r.thickness, r.first, r.second))
                  for r in rows if r.thickness and r.first and r.second]

    def uses(version: CatalogueVersion | None) -> dict[str, codify.CutUse]:
        rows = version.cutreferences.all() if version else []
        return {r.cut: codify.cut_use(r.cut, r.label_fr) for r in rows}

    return codify.propose(
        typed, strategy, codes=codes, cuts=uses(published), reserved_codes=held,
        steel=lists.steel_word(typed.nature),
        reserved_cuts=uses(reserved), listed={line["code"] for line in workbook.LINES})


def _free_place(proposal: codify.Proposal, typed: match.DimensionSet,
                reserved: CatalogueVersion) -> codify.Proposal:
    """A shift can propose the place another draft already holds: reserve the next vacant
    number instead. Validation places the size again."""
    if not (proposal.proposed_dimension and proposal.dimension):
        return proposal
    held = {r.code: (r.thickness, r.first, r.second) for r in reserved.dimensioncodes.all()}
    key = codify.dimension_key(typed.thickness, typed.sheet_width,  # type: ignore[arg-type]
                               typed.sheet_length)  # type: ignore[arg-type]
    if held.get(proposal.dimension, key) == key:
        return proposal
    start = int(proposal.dimension)
    around = [*range(start, codify.LAST_PLACE + 1), *range(codify.FIRST_MOVABLE, start)]
    free = next((f"{n:02d}" for n in around if f"{n:02d}" not in held), None)
    code = _recode(proposal.code, dimension=free) if free else ""
    return replace(proposal, dimension=free, code=code)  # type: ignore[arg-type]  # engine


def _recode(code: str, dimension: str | None = None, cut: str | None = None) -> str:
    """Change segments of `D dd n t cc p e`; an empty code stays empty."""
    if not code:
        return ""
    return (code[0] + (dimension or code[1:3]) + code[3:5] + (cut or code[5:7]) + code[7:])


def _dimension_code(typed: match.DimensionSet, proposal: codify.Proposal,
                    published: CatalogueVersion | None,
                    reserved: CatalogueVersion) -> DimensionCode | None:
    if proposal.dimension is None:  # the range is full: calculable, not releasable
        return None
    if not proposal.proposed_dimension:
        return (DimensionCode.objects.filter(version=published, code=proposal.dimension).first()
                or DimensionCode.objects.filter(
                    version__published_at__isnull=False, code=proposal.dimension).first())
    found = reserved.dimensioncodes.filter(code=proposal.dimension).first()
    if found:
        return found
    key = codify.dimension_key(typed.thickness, typed.sheet_width,  # type: ignore[arg-type]
                               typed.sheet_length)  # type: ignore[arg-type]
    row = DimensionCode(version=reserved, code=proposal.dimension,
                        label=f"{key[0].normalize():f}×{key[1]}×{key[2]}",
                        thickness=key[0], first=key[1], second=key[2])
    row.save()
    return row


def _cut_reference(d: Dimensioning, proposal: codify.Proposal,
                   published: CatalogueVersion | None,
                   reserved: CatalogueVersion) -> CutReference:
    if proposal.cut is None:
        raise ServiceError("E-NOCODE", _("Aucune référence de coupe libre pour ce type."), "part")
    version = reserved if proposal.proposed_cut else published
    found = CutReference.objects.filter(version=version, cut=proposal.cut).first()
    if found:
        return found
    diameter = Decimal(73) if d.part == "body" and d.diameter == 70 else d.diameter
    row = CutReference(
        version=reserved, ref_type="1" if d.part == "body" else "2", cut=proposal.cut,
        label_fr=CUT_LABELS[d.part].format(f"{diameter.normalize():f}".replace(".", ",")))
    row.save()
    return row


def _free_name(model: type[models.Model], field: str, prefix: str) -> str:
    """Only called under the reservation lock."""
    number = 1
    while model._default_manager.filter(**{field: f"{prefix}{number}"}).exists():
        number += 1
    return f"{prefix}{number}"


def _product(d: Dimensioning, cut: Callable[[], CutReference],
             cut_code: str | None) -> CuttingProduct:
    """An existing product of exactly these dimensions, else a new draft."""
    body = d.part == "body"
    values: dict[str, Any] = {
        "geometry": "rectangle" if body else "disc", "diameter": d.diameter,
        "can_height": d.can_height if d.part in ("body", "drd") else None}
    if body:
        values.update(welding_height=d.flan_height, blank_length=d.flan_length,
                      cans_per_blank=d.cans_per_blank, reserve_band=d.reserve_band,
                      overlap_info=WELD_OVERLAP if d.overlap is None else d.overlap)
    else:
        values.update(blank_diameter=d.blank_diameter)
    same = CuttingProduct.objects.exclude(status=Status.ARCHIVED).filter(
        cut_reference__cut=cut_code, **values).order_by("pk").first()
    if same:
        return same
    product = CuttingProduct(code=_free_name(CuttingProduct, "code", workbook.NEW_PREFIX),
                             role=ROLES[d.part], cut_reference=cut(), **values)
    _clean(product)
    product.save()
    return product


def _template(d: Dimensioning, sheet: Sheet, product: CuttingProduct,
              strategy: str) -> LayoutTemplate:
    found = LayoutTemplate.objects.filter(product=product, sheet=sheet, strategy=strategy)
    for usable in found.exclude(status=Status.ARCHIVED).order_by("status", "-version"):
        if all(getattr(usable, k) == v for k, v in (d.params or {}).items()):
            return usable
    defaults = default_layout(d.part, d.diameter, sheet.profile)[1]
    values = {name: getattr(defaults, name) or None for name in OVERRIDES}
    values.update(d.params or {})
    latest = found.aggregate(v=models.Max("version"))["v"] or 0
    template = LayoutTemplate(product=product, sheet=sheet, strategy=strategy,
                              version=latest + 1, **values)
    _clean(template)
    template.save()
    return template


def save_entry(user: User, d: Dimensioning, *, confirmed: bool = False) -> PsfEntry:
    """Save a new dimensioning as a draft entry. The code check is repeated here: a matching
    entry is refused with `E-MATCH` and named by the error's `entry` (its id). Nothing is
    saved unless the layout can be calculated."""
    require(user, "create_jobs")
    check_inputs(d)
    with acting_as(user), transaction.atomic():
        reserved = _reservation()
        sheet = _sheet_for(d)
        typed = _typed(d, sheet)
        result = _check(typed)
        if result.kind == match.MATCH:
            existing = PsfEntry.objects.get(pk=result.entry)  # type: ignore[misc]
            error = ServiceError("E-MATCH", _("Cette entrée existe déjà : %s.") % existing)
            error.entry = existing.pk
            raise error
        if not confirmed:  # BR-19
            raise ServiceError("E-CONFIRM", _("Confirmez la nouvelle codification."))

        strategy = d.strategy or default_layout(d.part, d.diameter, sheet.profile)[0]
        published = _published()
        proposal = _free_place(_propose(typed, strategy, published, reserved), typed, reserved)
        if sheet.pk is None:
            sheet.internal_id = _free_name(Sheet, "internal_id", "SH-C-")
            sheet.dimension_code = _dimension_code(typed, proposal, published, reserved)
            _clean(sheet)
            sheet.save()
        elif sheet.dimension_code is None:  # a bundle, or a sheet never coded
            row = _dimension_code(typed, proposal, published, reserved)
            if row:  # update(): reserving a place is not an edit of the sheet
                Sheet.objects.filter(pk=sheet.pk).update(dimension_code=row)
                sheet.dimension_code = row
        product = _product(d, lambda: _cut_reference(d, proposal, published, reserved),
                           proposal.cut)
        entry = PsfEntry(
            article_code=proposal.code, designation=proposal.designation, sheet=sheet,
            product=product, template=_template(d, sheet, product, strategy),
            proposed_dimension=proposal.proposed_dimension, proposed_cut=proposal.proposed_cut)
        entry.fingerprint = dimension_set(sheet, product).fingerprint()
        _clean(entry)
        entry.save()
        build_plan(product, sheet, strategy, strict=True)  # geometry: rolls back on failure
    return entry


def _sheet_on(entry: PsfEntry, material: RawMaterial | None, margin_mode: str = "none",
              margin_percent: Decimal | None = None, margin_left: Decimal = Decimal(0),
              margin_right: Decimal = Decimal(0)) -> Sheet:
    """The entry's sheet on another article of the same steel, thickness and sheet size
    (FS §5.6). A coil gets a sheet record when it has none; call under the reservation lock."""
    own = entry.sheet
    trimmed = bool(margin_mode != Sheet.MarginMode.NONE or margin_percent is not None
                   or margin_left or margin_right)
    material = material or own.raw_material
    if material is None or (material.pk == own.raw_material_id and not trimmed):
        return own
    if material.status == Status.ARCHIVED:
        raise ServiceError("E-REF", _("Référence non active : %(ref)s") % {"ref": material},
                           "material", 400)
    other = _invalid(_("Cet article ne donne pas la même feuille que l'entrée."), "material")
    if (material.nature, material.thickness) != (own.nature, own.thickness):
        raise other
    live = material.sheets.exclude(status=Status.ARCHIVED).order_by("pk")
    profile, width, length = sheet_shape(own)
    if material.supply_form == RawMaterial.SupplyForm.BUNDLE:
        if trimmed:
            raise _invalid(_("Un fardeau fixe la feuille."), "margin_mode")
        sheet = live.first()
        if sheet is None or sheet_shape(sheet) != (profile, width, length):
            raise other
        if sheet.dimension_code_id is None and own.dimension_code_id:
            # update(): following the entry's size code is not an edit of the sheet.
            Sheet.objects.filter(pk=sheet.pk).update(dimension_code=own.dimension_code)
            sheet.dimension_code = own.dimension_code
        return sheet
    try:
        cut_width = sheet_width(Decimal(material.width), margin_mode, margin_percent,
                                margin_left, margin_right)
    except EngineError as error:
        raise _invalid(_("Les marges doivent être positives et laisser une largeur utile."),
                       "margin_mode") from error
    if cut_width != width:
        raise other
    scroll = profile == Sheet.Profile.SCROLL
    size = {"height" if scroll else "width": width, "mean_width" if scroll else "length": length}
    margins = {"margin_mode": margin_mode, "margin_percent": margin_percent,
               "margin_left": margin_left, "margin_right": margin_right}
    found = live.filter(profile=profile, **size, **margins).first()
    if found:
        return found
    sheet = Sheet(
        internal_id=_free_name(Sheet, "internal_id", "SH-C-"), raw_material=material,
        nature=material.nature, grade=material.grade, thickness=material.thickness,
        profile=profile, scroll_depth=own.scroll_depth, bounding_width=own.bounding_width,
        rolling_direction=own.rolling_direction, dimension_code=own.dimension_code,
        direction_value=own.direction_value,
        profile_value=material.profile_value if profile == material.profile else own.profile_value,
        status=own.status, **size, **margins)
    _clean(sheet)
    sheet.save()
    return sheet


def strategy_for(entry: PsfEntry, sheet: Sheet) -> str:
    variant = variant_of(entry, sheet)
    template = variant.template if variant else entry.template
    return template.strategy if template else default_layout(
        entry.product.cut_reference.part_kind, entry.product.diameter, sheet.profile)[0]


def _usable(entry: PsfEntry) -> PsfEntry:
    """Locked until commit."""
    entry = PsfEntry.objects.select_for_update().get(pk=entry.pk)
    if entry.status == Status.ARCHIVED:
        raise ServiceError("E-REF", _("Référence non active : %(ref)s") % {"ref": entry},
                           status=400)
    return entry


def place_order(user: User, entry: PsfEntry, *, quantity: int, unit: str,
                reject_allowance: Decimal | int = 0, material: RawMaterial | None = None,
                margin_mode: str = "none", margin_percent: Decimal | None = None,
                margin_left: Decimal = Decimal(0),
                margin_right: Decimal = Decimal(0)) -> CuttingJob:
    """A calculated job linked to the entry, on its own sheet or on another `material` giving
    the same sheet; the margins are those of that coil."""
    require(user, "create_jobs")
    with acting_as(user), transaction.atomic():
        if material or margin_mode != Sheet.MarginMode.NONE:
            _reservation()  # before the entry, as at validation; a coil sheet may be named
        entry = _usable(entry)
        sheet = _sheet_on(entry, material, margin_mode, margin_percent, margin_left,
                          margin_right)
        job = services.create_job(
            user, unit=unit, reject_allowance=reject_allowance, product=entry.product,
            sheet=sheet, strategy=strategy_for(entry, sheet), quantity=quantity)
        OrderEntry.objects.create(revision=job.current_revision, entry=entry)
        job = services.calculate_job(user, job, job.lock_version)
        # update(): using an entry is not an edit, its version must not move.
        PsfEntry.objects.filter(pk=entry.pk).update(last_used_at=timezone.now())
    return job


def sheet_fits(entry: PsfEntry, material: RawMaterial, **margins: Any) -> bool:
    """Whether the entry can be ordered on this article with these margins. Writes nothing."""
    with transaction.atomic():
        try:
            _sheet_on(entry, material, **margins)
            fits = True
        except ServiceError:
            fits = False
        transaction.set_rollback(True)  # a coil sheet may have been created while looking
    return fits


def _order(user: User, *, quantity: int, unit: str, reject_allowance: Decimal | None = None,
           entry: PsfEntry | None = None, dimensioning: Dimensioning | None = None,
           material: RawMaterial | None = None,
           **margins: Any) -> tuple[PsfEntry, CuttingJob, dict[str, Any]]:
    """(entry, job, snapshot). Without `entry`, `dimensioning` is saved as a new one first.
    Call inside a transaction."""
    if entry is None:
        assert dimensioning is not None
        entry = save_entry(user, dimensioning, confirmed=True)
    if reject_allowance is None:
        reject_allowance = entry.product.default_reject_allowance or Decimal(0)
    job = place_order(user, entry, quantity=quantity, unit=unit,
                      reject_allowance=reject_allowance, material=material, **margins)
    snapshot = dict(job.current_revision.snapshot or {})  # calculated above
    del snapshot["job"], snapshot["rev"]  # not part of what the user is shown
    return entry, job, snapshot


def shown_key(entry: PsfEntry, snapshot: Mapping[str, Any]) -> str:
    """Identifies the figures shown before confirmation: code, wording and plan."""
    return digest({"code": entry.article_code, "designation": entry.designation,
                   "psf_code": snapshot["psf_code"], "plan": snapshot["plan"]})


def preview_order(user: User, **inputs: Any) -> tuple[PsfEntry, dict[str, Any]]:
    """The calculation of FS §10.1 step 4, exactly as confirming would save it; see `_order`
    for the arguments. Nothing is kept: a new entry and its records do not exist."""
    with transaction.atomic():
        entry, _job, snapshot = _order(user, **inputs)
        transaction.set_rollback(True)
    return entry, snapshot


def confirm_order(user: User, *, shown: str, **inputs: Any) -> CuttingJob:
    """FS §10.1 step 5: save the order, and the entry when it is new. `shown` is the
    `shown_key` of the preview: other figures are never saved (`E-CHANGED`)."""
    with transaction.atomic():
        entry, job, snapshot = _order(user, **inputs)
        if shown_key(entry, snapshot) != shown:  # raising rolls everything back
            raise ServiceError("E-CHANGED", _(
                "Les données de référence ont changé : vérifiez de nouveau le calcul."))
    return job


# --- Correction (FS §5.6) --------------------------------------------------------------------
def correct_entry(user: User, entry: PsfEntry, d: Dimensioning, *,
                  confirmed: bool = False) -> PsfEntry:
    """Save the corrected dimensioning as a new draft entry and archive the old one, together.
    Parameters that `d.params` leaves out keep the old entry's. Orders and layout variants
    stay on the old entry."""
    require(user, "validate_entries")
    with acting_as(user), transaction.atomic():
        _reservation()
        entry = _usable(entry)
        kept = {name: getattr(entry.template, name) for name in OVERRIDES
                if entry.template and getattr(entry.template, name) is not None}
        params = {**kept, **(d.params or {})}
        old_strategy = strategy_for(entry, entry.sheet)
        entry.status = Status.ARCHIVED  # first: the new one may have the same dimensions
        entry.save(update_fields=["status", "updated_at"])
        new = save_entry(user, replace(d, params=params or None), confirmed=True)
        same_layout = (new.template_id == entry.template_id if entry.template_id else
                       not params and new.template.strategy == old_strategy)  # type: ignore[union-attr]
        if (new.sheet_id, new.product_id) == (entry.sheet_id, entry.product_id) and same_layout:
            raise _invalid(_("Aucune correction : l'entrée est inchangée."))
        if not confirmed:  # BR-19; raising rolls everything back
            raise ServiceError("E-CONFIRM", _("Confirmez la nouvelle codification."))
        log_action("correct", new, before={"entry": entry.pk}, after={"entry": new.pk})
    return new


# --- Layout variants (FS §6.5) ---------------------------------------------------------------
def save_variant(user: User, entry: PsfEntry, material: RawMaterial,
                 params: Mapping[str, Decimal], *, confirmed: bool = False) -> LayoutVariant:
    """The entry's dimensions and code with other technical parameters on one bundle article,
    saved as a draft. They must give the article's declared count (`E-DECLARED`). Saving again
    replaces the article's variant; calculated plans keep their template."""
    require(user, "create_jobs")
    if not params or set(params) - OVERRIDES:
        raise _invalid(_("Paramètre technique inconnu."), "params")
    if material.supply_form != RawMaterial.SupplyForm.BUNDLE:
        raise _invalid(_("Réservé aux fardeaux."), "material")
    with acting_as(user), transaction.atomic():
        _reservation()
        entry = _usable(entry)
        product = entry.product
        material = RawMaterial.objects.get(pk=material.pk)
        sheet = _sheet_on(entry, material)
        if material.declared_product_id != product.pk or material.declared_count is None:
            raise _invalid(_("Ce fardeau ne déclare pas de nombre pour cette pièce."),
                           "material")
        strategy = strategy_for(entry, entry.sheet)
        base = entry.template or default_layout(
            product.cut_reference.part_kind, product.diameter, sheet.profile)[1]
        values = {name: getattr(base, name) or None for name in OVERRIDES}
        values.update(params)
        latest = LayoutTemplate.objects.filter(
            product=product, sheet=sheet, strategy=strategy).aggregate(
            v=models.Max("version"))["v"] or 0
        template = LayoutTemplate(product=product, sheet=sheet, strategy=strategy,
                                  version=latest + 1, **values)
        _clean(template)
        template.save()
        variant = (LayoutVariant.objects.filter(entry=entry, raw_material=material).first()
                   or LayoutVariant(entry=entry, raw_material=material))
        variant.template = template
        _clean(variant)
        variant.save()
        # Calculated as an order will be: a refusal rolls everything back.
        built = build_plan(product, sheet, strategy, strict=True)
        computed = built.plan.layout.count * product.cans_per_blank
        if computed != material.declared_count:
            raise ServiceError("E-DECLARED", _(
                "Cette disposition donne %(computed)s, le nombre déclaré est %(declared)s.")
                % {"computed": computed, "declared": material.declared_count})
        if not confirmed:  # BR-19
            raise ServiceError("E-CONFIRM", _("Confirmez la nouvelle codification."))
    return variant


def validate_variant(user: User, variant: LayoutVariant) -> LayoutVariant:
    """Activate a variant's parameters; its code is the entry's, so nothing is published."""
    require(user, "validate_entries")
    with acting_as(user), transaction.atomic():
        _reservation()
        variant = LayoutVariant.objects.select_related("template").get(pk=variant.pk)
        _usable(variant.entry)
        template = variant.template
        if template.status != Status.DRAFT:
            raise ServiceError("E-STATE", _("Seule une variante à valider peut être validée."))
        template.status = Status.ACTIVE
        _clean(template)
        template.save()
    return variant


# --- Validation (FS §5.8, §5.9) --------------------------------------------------------------
@dataclass(frozen=True)
class Validation:
    """What validating a draft entry does; the Methods Engineer confirms `moves`."""
    code: str
    moves: tuple[tuple[str, str], ...]  # published dimension codes, (old, new)
    entries: tuple[tuple[PsfEntry, str, str], ...]  # entry, former code, new code
    revisions: tuple[PlanRevision, ...]  # plans printed with a moving code: never rewritten


@dataclass(frozen=True)
class _Outcome:
    shown: Validation
    entry: PsfEntry
    published: CatalogueVersion | None
    size: codify.DimensionKey
    dimension: str
    cut: str
    new_dimension: bool  # absent from the published catalogue
    new_cut: bool
    reserved_moves: tuple[tuple[str, str], ...]  # places held by other drafts


def _size(sheet: Sheet) -> codify.DimensionKey:
    scroll = sheet.profile == Sheet.Profile.SCROLL
    return codify.dimension_key(
        sheet.thickness, sheet.height if scroll else sheet.width,  # type: ignore[arg-type]
        sheet.mean_width if scroll else sheet.length)  # type: ignore[arg-type]


def _row_key(row: DimensionCode) -> codify.DimensionKey | None:
    if not (row.thickness and row.first and row.second):
        return None
    return codify.dimension_key(row.thickness, row.first, row.second)


def _published_sheets() -> models.QuerySet[Sheet]:
    return Sheet.objects.filter(dimension_code__version__published_at__isnull=False) \
        .select_related("dimension_code")


def _published_sizes(published: CatalogueVersion | None) -> dict[str, codify.DimensionKey]:
    """Size of each published code, from its row or a sheet under it. A movable code of
    unknown size would break the order of the places."""
    rows = published.dimensioncodes.all() if published else []
    found = {r.code: _row_key(r) for r in rows}
    for sheet in _published_sheets():
        code = sheet.dimension_code.code  # type: ignore[union-attr]
        if code in found and found[code] is None:
            found[code] = _size(sheet)
    for code, key in found.items():
        if key is None and int(code) >= codify.FIRST_MOVABLE:
            raise ServiceError("E-REF", _("Le code dimension %s n'a pas de dimensions.") % code)
    return {code: key for code, key in found.items() if key}


def _outcome(entry: PsfEntry, reserved: CatalogueVersion) -> _Outcome:
    """Computed again from the published catalogue: the places proposed when the entry was
    saved may be stale."""
    entry = PsfEntry.objects.select_for_update().get(pk=entry.pk)
    if entry.status != Status.DRAFT:
        raise ServiceError("E-STATE", _("Seule une entrée à valider peut être validée."))
    sheet, product, template = entry.sheet, entry.product, entry.template
    for record in (sheet, product, template):
        if record and record.status == Status.ARCHIVED:
            raise ServiceError("E-REF", _("Référence non active : %(ref)s") % {"ref": record},
                               status=400)

    published = _published()
    sizes = _published_sizes(published)
    drafts = PsfEntry.objects.filter(status=Status.DRAFT).exclude(pk=entry.pk)
    size = _size(sheet)
    moves: list[tuple[str, str]] = []
    held: dict[str, codify.DimensionKey] = {}
    own = sheet.dimension_code
    dimension = own.code if own and own.version.published_at else min(
        (code for code, key in sizes.items() if key == size), default=None)
    placed = dimension is None
    if dimension is None:
        for row in reserved.dimensioncodes.filter(sheets__psf_entries__in=drafts).distinct():
            key = _row_key(row)
            if key and key != size and row.code not in sizes:
                held[row.code] = key
        number, shifted = codify.place(
            size, {int(code): key for code, key in {**held, **sizes}.items()})
        if number is None:
            raise ServiceError("E-NOCODE", _("Aucune place libre pour ce code dimension."))
        dimension = f"{number:02d}"
        moves = [(f"{a:02d}", f"{b:02d}") for a, b in shifted]

    assert dimension is not None
    strategy = template.strategy if template else default_layout(
        product.cut_reference.part_kind, product.diameter, sheet.profile)[0]

    def assemble(cut: str) -> str:
        return (f"{FAMILY}{dimension}{sheet.nature}{product.cut_reference.ref_type}{cut}"
                f"{PHASE}{EXECUTION_BY_STRATEGY[strategy]}")

    rows = published.cutreferences.all() if published else []
    uses = {r.cut: codify.cut_use(r.cut, r.label_fr) for r in rows}
    reference = product.cut_reference
    cut: str | None = reference.cut
    if not reference.version.published_at:
        wanted = codify.cut_use(reference.cut, reference.label_fr)
        cut = min((c for c, use in uses.items() if use == wanted), default=None)
        if cut is None:
            others = {r.cut for r in reserved.cutreferences.filter(
                products__psf_entries__in=drafts)
                if codify.cut_use(r.cut, r.label_fr) != wanted}
            low, high = codify.CUT_RANGES[reference.part_kind]
            listed = {line["code"] for line in workbook.LINES}
            cut = next((c for c in (reference.cut, *(f"{n:02d}" for n in range(low, high + 1)))
                        if c not in uses and c not in others and assemble(c) not in listed), None)
        if cut is None:
            raise ServiceError("E-NOCODE", _("Aucune référence de coupe libre pour ce type."))

    assert cut is not None
    public = tuple((a, b) for a, b in moves if a in sizes)
    affected: list[tuple[PsfEntry, str, str]] = []
    revisions: list[PlanRevision] = []
    for old, new in public:
        sheets = _published_sheets().filter(dimension_code__code=old)
        for other in PsfEntry.objects.filter(sheet__in=sheets, proposed_dimension=False) \
                .select_related("product"):
            if other.article_code[1:3] == old:
                affected.append(
                    (other, other.article_code, _recode(other.article_code, dimension=new)))
        revisions += PlanRevision.objects.filter(
            sheet__in=sheets, psf_code__startswith=f"{FAMILY}{old}").order_by("job", "rev")

    return _Outcome(
        shown=Validation(assemble(cut), public, tuple(affected), tuple(revisions)),
        entry=entry, published=published, size=size, dimension=dimension, cut=cut,
        new_dimension=placed, new_cut=cut not in uses,
        reserved_moves=tuple((a, b) for a, b in moves if a in held))


def _publish(found: _Outcome, note: str) -> CatalogueVersion:
    """A copy of the current version with the moved and new codes; sheets and products follow
    it. Published versions are never edited."""
    previous, moved = found.published, dict(found.shown.moves)
    number = CatalogueVersion.objects.aggregate(n=models.Max("number"))["n"] or 0
    version = CatalogueVersion.objects.create(number=number + 1, notes=note)
    for row in previous.dimensioncodes.all() if previous else []:
        DimensionCode.objects.create(
            version=version, code=moved.get(row.code, row.code), label=row.label,
            thickness=row.thickness, first=row.first, second=row.second)
    if found.new_dimension:
        thickness, first, second = found.size
        DimensionCode.objects.create(
            version=version, code=found.dimension,
            label=f"{thickness.normalize():f}×{first}×{second}",
            thickness=thickness, first=first, second=second)
    for kept in previous.cutreferences.all() if previous else []:
        CutReference.objects.create(
            version=version, ref_type=kept.ref_type, cut=kept.cut, label_fr=kept.label_fr)
    if found.new_cut:
        reference = found.entry.product.cut_reference
        CutReference.objects.create(version=version, ref_type=reference.ref_type, cut=found.cut,
                                    label_fr=reference.label_fr)
    version.published_at = timezone.now()
    version.save(update_fields=["published_at", "updated_at"])

    # update(): following the catalogue is not an edit of the sheet or product.
    dimensions = {r.code: r for r in version.dimensioncodes.all()}
    for sheet in list(_published_sheets().exclude(dimension_code__version=version)):
        code = sheet.dimension_code.code  # type: ignore[union-attr]
        target = dimensions.get(moved.get(code, code))
        if target:
            Sheet.objects.filter(pk=sheet.pk).update(dimension_code=target)
    for new in version.cutreferences.all():
        CuttingProduct.objects.filter(
            cut_reference__cut=new.cut, cut_reference__version__published_at__isnull=False
        ).update(cut_reference=new)
    log_action("publish", version, after={"moves": [list(m) for m in found.shown.moves]})
    return version


def _take_places(found: _Outcome, current: CatalogueVersion,
                 reserved: CatalogueVersion) -> None:
    """Give the published rows to the entry and to every draft that waited for the same size
    or cut; drop their reservations and follow the places moved among the other drafts."""
    drafts = PsfEntry.objects.filter(status=Status.DRAFT)
    entry = found.entry

    dimension = current.dimensioncodes.get(code=found.dimension)
    reservations = [r for r in reserved.dimensioncodes.all() if _row_key(r) == found.size]
    waiting = list(drafts.filter(sheet__dimension_code__in=reservations))
    Sheet.objects.filter(models.Q(dimension_code__in=reservations) | models.Q(
        pk=entry.sheet_id, dimension_code=None)).update(dimension_code=dimension)
    for row in reservations:
        row.delete()
    for other in waiting:
        other.refresh_from_db()
        other.article_code = _recode(other.article_code, dimension=found.dimension)
        other.proposed_dimension = False
        other.save()

    reference = entry.product.cut_reference
    if not reference.version.published_at:
        wanted = codify.cut_use(reference.cut, reference.label_fr)
        held = [r for r in reserved.cutreferences.all()
                if codify.cut_use(r.cut, r.label_fr) == wanted]
        waiting = list(drafts.filter(product__cut_reference__in=held))
        CuttingProduct.objects.filter(cut_reference__in=held).update(
            cut_reference=current.cutreferences.get(cut=found.cut))
        for spent in held:
            spent.delete()
        for other in waiting:
            other.refresh_from_db()
            other.article_code = _recode(other.article_code, cut=found.cut)
            other.proposed_cut = False
            other.save()

    moves = found.reserved_moves
    if moves and moves[0][1] > moves[0][0]:  # moving up: free the highest place first
        moves = moves[::-1]
    for old, new in moves:
        place = reserved.dimensioncodes.filter(code=old).first()
        if place and not reserved.dimensioncodes.filter(code=new).exists():
            place.code = new
            place.save()
            for other in drafts.filter(sheet__dimension_code=place):
                other.article_code = _recode(other.article_code, dimension=new)
                other.save()


def preview_validation(user: User, entry: PsfEntry) -> Validation:
    """The code the entry will get and, for a shift, every old and new code, entry and plan
    affected (FS §5.9). Nothing is changed."""
    require(user, "validate_entries")
    with acting_as(user), transaction.atomic():
        return _outcome(entry, _reservation()).shown


def validate_entry(user: User, entry: PsfEntry,
                   moves: Sequence[tuple[str, str]] = ()) -> PsfEntry:
    """Activate a draft entry with its records and publish its new codes. `moves` is the
    shift the Methods Engineer confirmed: any other one is refused (`E-SHIFT`)."""
    require(user, "validate_entries")
    with acting_as(user), transaction.atomic():
        reserved = _reservation()  # one validation or save at a time
        found = _outcome(entry, reserved)
        shown = found.shown
        if tuple(tuple(m) for m in moves) != shown.moves:
            raise ServiceError("E-SHIFT", _("Confirmez le décalage des codes affiché."))
        current = found.published
        if current is None or found.new_dimension or found.new_cut:
            current = _publish(found, f"Validation de l'entrée PSF {found.entry.pk}.")
        for other, former, code in shown.entries:
            assert found.published is not None
            FormerCode.objects.create(entry=other, code=former,
                                      catalogue_version=found.published)
            other.refresh_from_db()
            other.article_code = code
            other.save()
        _take_places(found, current, reserved)

        entry = PsfEntry.objects.select_related("sheet", "product", "template").get(
            pk=found.entry.pk)
        # Coil sheets the draft entry was ordered on (bundles follow their article).
        others = Sheet.objects.filter(
            revisions__entry_link__entry=entry,
            raw_material__supply_form=RawMaterial.SupplyForm.COIL).exclude(
            pk=entry.sheet_id).distinct()
        for record in (entry.sheet, entry.product, entry.template, *others):
            if record and record.status == Status.DRAFT:
                record.status = Status.ACTIVE
                _clean(record)
                record.save()
        entry.article_code = shown.code
        entry.proposed_dimension = entry.proposed_cut = False
        entry.status = Status.ACTIVE
        entry.validated_by, entry.validated_at = user, timezone.now()
        _clean(entry)
        entry.save()
    return entry
