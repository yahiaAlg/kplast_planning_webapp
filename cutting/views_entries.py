"""Saved PSF entries: list, search, detail and validation (FS §5.6, §5.8, §5.9). Ordering one is
a POST to `wizard_entry`, which fills every field and goes to the quantity step.

Templates to write later:
  cutting/entry_list.html    filter_form (GET), page_obj (entry.order_count; entry.former_match:
                             the _ancien code_ that was searched, or ""; entry.notices), query, can_order
  cutting/entry_detail.html  object, material, dimensions (engine.match.DimensionSet), strategy
                             (label), plan (None if it cannot be calculated), pieces (per sheet),
                             order_count, former_codes, variants, notices, can_order,
                             can_correct (link entry_correct), in_approved_plan,
                             can_validate, can_validate_variants (POST variant_validate on a
                             variant whose template is draft). A notice with "keep" in its
                             actions posts to entry_keep_code
  cutting/entry_validate.html object, material, dimensions, strategy, plan, pieces, error,
                             validation (None if it cannot be validated: code, moves, entries =
                             (entry, former, new), revisions). POST back one hidden `move` =
                             "old:new" per item of validation.moves
  cutting/entry_correct.html  object, material, materials (a GET `material` changes it: a bundle
                             has no sheet fields), form (dimensions; None without material),
                             layout_form, error, in_approved_plan. Both forms in one POST to the
                             same URL. `E-CONFIRM`: the same modal as below
  cutting/entry_variant.html  object, material (bundle), strategy, form, error. `E-CONFIRM`
                             means the parameters give the declared count: a modal that an
                             outside click cannot close posts them again with `confirmed`
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any, cast

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db.models import Count, F, QuerySet
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.errors import ServiceError
from core.http import paginate, require_capability
from core.permissions import can
from core.tables import Columns
from cutting import entries, services
from cutting.display import LABELS, is_simple
from cutting.forms import CorrectionForm, EntryFilterForm, VariantForm
from cutting.notices import entry_notices
from cutting.planning import build_plan
from cutting.wizard import DimensionsForm, MaterialForm, switch_mode
from engine.types import EngineError
from refdata.models import LayoutVariant, PsfEntry, RawMaterial, Sheet, Strategy

view_access = require_capability("view")
validate_access = require_capability("validate_entries")
create_access = require_capability("create_jobs")


def _size_of(entry: PsfEntry, name: str) -> Any:
    value = getattr(entry.product, name, None)
    return None if value is None else value.normalize()


ENTRY_COLUMNS: Columns = {
    "code": lambda o: " ".join([o.article_code or "Sans code", *(f.code for f in o.former_codes.all())]),
    "designation": lambda o: o.designation,
    "diameter": lambda o: _size_of(o, "diameter"), "height": lambda o: _size_of(o, "can_height"),
    "material": lambda o: str(o.raw_material or ""),
    "status": lambda o: str(o.get_status_display()),
    "orders": lambda o: o.order_count, "used": lambda o: o.last_used_at}


@login_required
@view_access
@require_GET
def entry_list(request: HttpRequest) -> HttpResponse:
    form = EntryFilterForm(request.GET or None)
    found = form.apply(
        PsfEntry.objects.select_related("product", "sheet__raw_material")
        .prefetch_related("former_codes")
        .annotate(order_count=Count("orders__revision__job", distinct=True))
        # Meta.ordering is ignored by a grouped query
        .order_by(F("last_used_at").desc(nulls_last=True), "designation", "pk"))
    context = paginate(request, found, columns=ENTRY_COLUMNS)
    q = getattr(form, "cleaned_data", {}).get("q", "").lower()
    for entry in context["page_obj"]:
        former = ""
        if q and q not in entry.article_code.lower():
            former = next((f.code for f in entry.former_codes.all() if q in f.code.lower()), "")
        setattr(entry, "former_match", former)
        setattr(entry, "notices", entry_notices(cast(User, request.user), entry))
    return render(request, "cutting/entry_list.html", {
        "filter_form": form, "can_order": can(request.user, "create_jobs"), **context})


def _entry_queryset() -> QuerySet[PsfEntry]:
    return PsfEntry.objects.select_related(
        "sheet__raw_material", "sheet__dimension_code", "product__cut_reference", "template",
        "created_by", "validated_by")


def _entry(pk: int) -> PsfEntry:
    return get_object_or_404(_entry_queryset(), pk=pk)


def _dimensioning(entry: PsfEntry) -> dict[str, Any]:
    """What the entry is: dimensions, layout and pieces per sheet."""
    strategy = entries.strategy_for(entry, entry.sheet)
    try:
        plan = build_plan(entry.product, entry.sheet, strategy).plan
    except (ServiceError, EngineError):
        plan = None
    dimensions = entry.dimension_set()
    length = dimensions.flan_height  # Hw; Simplifié shows it per can
    return {
        "labels": LABELS, "scroll": entry.sheet.profile == Sheet.Profile.SCROLL,
        "flan_per_can": length and length / entry.product.cans_per_blank,
        "object": entry, "material": entry.raw_material, "dimensions": dimensions,
        "strategy": Strategy(strategy).label, "plan": plan,
        "pieces": plan and plan.layout.count * entry.product.cans_per_blank}


@login_required
@view_access
@require_GET
def entry_detail(request: HttpRequest, pk: int) -> HttpResponse:
    entry = _entry(pk)
    validator = can(request.user, "validate_entries")
    return render(request, "cutting/entry_detail.html", {
        **_dimensioning(entry),
        "order_count": entry.orders.values("revision__job").distinct().count(),
        "former_codes": entry.former_codes.select_related("catalogue_version"),
        "variants": entry.variants.select_related("raw_material", "template"),
        "notices": entry_notices(cast(User, request.user), entry),
        "can_order": (entry.status != PsfEntry.Status.ARCHIVED
                      and can(request.user, "create_jobs")),
        "can_correct": validator and entry.status != PsfEntry.Status.ARCHIVED,
        "in_approved_plan": entry.in_approved_plan(),
        "can_validate": validator and entry.status == PsfEntry.Status.DRAFT,
        "can_validate_variants": validator and entry.status != PsfEntry.Status.ARCHIVED})


@login_required
@validate_access
@require_http_methods(["GET", "POST"])
def entry_validate(request: HttpRequest, pk: int) -> HttpResponse:
    """GET shows what validating does. POST confirms the shift that was shown; if it changed
    meanwhile (`E-SHIFT`), the page shows the new one."""
    entry, user = _entry(pk), cast(User, request.user)
    error: ServiceError | None = None
    if request.method == "POST":
        moves = [tuple(move.split(":")) for move in request.POST.getlist("move")]
        try:
            entries.validate_entry(user, entry, moves=cast("list[tuple[str, str]]", moves))
        except ServiceError as caught:
            error = caught
        else:
            messages.success(request, _("Entrée validée."))
            return redirect("cutting:entry_detail", pk)
    try:
        validation = entries.preview_validation(user, entry)
    except ServiceError as caught:
        validation, error = None, error or caught
    return render(request, "cutting/entry_validate.html", {
        **_dimensioning(entry), "validation": validation, "error": error},
        status=error.status if error else 200)


@login_required
@validate_access
@require_POST
def variant_validate(request: HttpRequest, pk: int) -> HttpResponse:
    variant = get_object_or_404(LayoutVariant, pk=pk)
    try:
        entries.validate_variant(cast(User, request.user), variant)
    except ServiceError as error:
        messages.error(request, str(error.message))
    else:
        messages.success(request, _("Variante validée."))
    return redirect("cutting:entry_detail", variant.entry_id)


@login_required
@require_POST
def entry_keep_code(request: HttpRequest, pk: int) -> HttpResponse:
    """"Garder l'ancien code" on an entry (FS §5.9)."""
    entry = get_object_or_404(PsfEntry, pk=pk)
    try:
        services.keep_code(cast(User, request.user), entry)
    except ServiceError as error:
        if error.status == 403:
            raise PermissionDenied from None
        messages.error(request, str(error.message))
    else:
        messages.success(request, _("Ancien code conservé."))
    return redirect("cutting:entry_detail", pk)


@login_required
@create_access
@require_http_methods(["GET", "POST"])
def entry_variant(request: HttpRequest, pk: int, material_pk: int) -> HttpResponse:
    """"Ajouter l'entrée correspondante" when only the layout differs (FS §6.5)."""
    entry = get_object_or_404(PsfEntry.objects.exclude(status=PsfEntry.Status.ARCHIVED)
                              .select_related("sheet", "product__cut_reference", "template"), pk=pk)
    material = get_object_or_404(RawMaterial, pk=material_pk,
                                 supply_form=RawMaterial.SupplyForm.BUNDLE)
    initial = {name: getattr(entry.template, name) for name in VariantForm.NAMES
               } if entry.template else {}
    key = f"variant-{pk}-{material_pk}"
    if request.method == "POST" and "display_mode" in request.POST:
        switch_mode(request, VariantForm.NAMES, key)
        return redirect(request.path)
    draft = request.session.pop(key, None) if request.method == "GET" else None
    form = VariantForm(request.POST or None, initial=draft or initial)
    error: ServiceError | None = None
    status = 200
    if request.method == "POST":
        status = 400
        if form.is_valid():
            try:
                entries.save_variant(cast(User, request.user), entry, material, form.params(),
                                     confirmed=form.cleaned_data["confirmed"])
            except ServiceError as caught:
                error, status = caught, caught.status
            else:
                messages.success(request, _("Variante enregistrée, à valider."))
                return redirect("refdata:material_detail", material.pk)
    return render(request, "cutting/entry_variant.html", {
        "object": entry, "material": material, "form": form, "error": error,
        "strategy": Strategy(entries.strategy_for(entry, entry.sheet)).label}, status=status)


def _current_values(entry: PsfEntry) -> dict[str, Any]:
    """The entry as the fields of wizard step 2."""
    sheet, product = entry.sheet, entry.product
    scroll = sheet.profile == Sheet.Profile.SCROLL
    return {
        "part": product.cut_reference.part_kind, "diameter": product.diameter,
        "can_height": product.can_height,
        "sheet_length": sheet.mean_width if scroll else sheet.length, "profile": sheet.profile,
        "margin_mode": sheet.margin_mode, "margin_percent": sheet.margin_percent,
        "margin_left": sheet.margin_left, "margin_right": sheet.margin_right,
        "flan_height": product.welding_height, "flan_length": product.blank_length,
        "cans_per_blank": product.cans_per_blank, "blank_diameter": product.blank_diameter,
        "reserve_band": product.reserve_band, "overlap": product.overlap_info}


@login_required
@validate_access
@require_http_methods(["GET", "POST"])
def entry_correct(request: HttpRequest, pk: int) -> HttpResponse:
    """"A correction creates a new entry and archives the old one" (FS §5.6)."""
    entry = get_object_or_404(_entry_queryset().exclude(status=PsfEntry.Status.ARCHIVED), pk=pk)
    materials = MaterialForm.base_fields["material"].queryset  # type: ignore[attr-defined]
    chosen = request.GET.get("material", "")
    material = (get_object_or_404(materials, pk=int(chosen)) if chosen.isdecimal()
                else entry.raw_material)
    key = f"correct-{pk}"
    if material and request.method == "POST" and "display_mode" in request.POST:
        switch_mode(request, [*DimensionsForm(material=material).fields,
                              "strategy", *CorrectionForm.NAMES], key)
        return redirect(request.get_full_path())
    data = request.POST if request.method == "POST" else None
    draft = request.session.pop(key, None) if request.method == "GET" else None
    template = entry.template
    layout_form = CorrectionForm(data, initial=draft or {
        "strategy": entries.strategy_for(entry, entry.sheet),
        **({name: getattr(template, name) for name in CorrectionForm.NAMES} if template else {})})
    form = DimensionsForm(data, material=material, simple=is_simple(request.user),
                          initial=draft or _current_values(entry)) if material else None
    error: ServiceError | None = None
    status = 200
    if data is not None and form is not None:
        status = 400
        valid = form.is_valid()
        if layout_form.is_valid() and valid:
            corrected = replace(form.dimensioning,
                                strategy=layout_form.cleaned_data["strategy"],
                                params=layout_form.params() or None)
            try:
                new = entries.correct_entry(
                    cast(User, request.user), entry, corrected,
                    confirmed=layout_form.cleaned_data["confirmed"])
            except ServiceError as caught:
                error, status = caught, caught.status
            else:
                messages.success(request, _("Entrée corrigée : la nouvelle est à valider."))
                return redirect("cutting:entry_detail", new.pk)
    return render(request, "cutting/entry_correct.html", {
        "object": entry, "material": material, "materials": materials, "form": form,
        "layout_form": layout_form, "error": error,
        "in_approved_plan": entry.in_approved_plan()}, status=status)

