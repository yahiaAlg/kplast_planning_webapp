"""Catalogues, PSF builder, drawings and validation register pages.

Templates to write later:
  refdata/form.html         form, object, title
  refdata/format_form.html  form, formset, object, title
  refdata/*_list.html       page_obj, query, can_edit (+ filter_form on filtered lists)
  refdata/*_detail.html     object, can_edit, plus what each view adds
  refdata/material_list.html   page_obj, filter_form (GET), query, can_edit, can_register
  refdata/material_form.html   form (`duplicate`: article to show), object, title
  refdata/material_detail.html object, sheets, can_edit, can_validate, notices (declared
                            count: actions as in cutting.views, without "correct_dimensions",
                            which needs an order). POST material_status with `action`=validate,
                            archive or restore
  refdata/compatibility.html form, sheets, rows (product, cells), can_edit
  refdata/psf_builder.html  generate_form, parse_form, version, codes
  refdata/psf_import.html   form (multipart), version, report (None, or total, accepted,
                            rejected with `errors`)
"""
from __future__ import annotations

from typing import Any, Callable, TYPE_CHECKING, cast
from django.db.models import QuerySet
from django.forms import BaseModelForm
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
if TYPE_CHECKING:
    from django_stubs_ext import StrOrPromise
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from core.http import paginate, redirect_back, require_capability, serve_upload
from core.errors import ServiceError
from core.permissions import can, is_admin
from cutting.notices import material_notices
from core.tables import Columns, Shown
from refdata import compatibility, lists, services
from refdata.forms import (ArticleCodeImportForm, CanFormatForm, CatalogueFilterForm, CatalogueVersionForm,
                           CompatibilityForm,
                           CutReferenceForm, CuttingProductForm, DimensionCodeForm,
                           FormatPartFormSet, LayoutTemplateForm, ListValueForm, MaterialListFilterForm,
                           PsfGenerateForm, PsfParseForm, RawMaterialForm, RegisterItemForm,
                           SheetForm, SourceDocumentForm)
from refdata.models import (RESERVED_VERSION, CanFormat, CatalogueVersion, CutReference, CuttingProduct,
                            DimensionCode, LayoutTemplate, ListValue, RawMaterial, RegisterItem, Sheet,
                            SourceDocument)
from refdata.resources import ArticleCodeResource
from refdata.specs import browse_codes, published_catalogue, register_warnings

view_access = require_capability("view")
edit_access = require_capability("edit_reference")
register_access = require_capability("register_material")
get_or_post = require_http_methods(["GET", "POST"])


def _page(request: HttpRequest, template: str, context: dict[str, Any] | None = None) -> HttpResponse:
    return render(request, f"refdata/{template}.html",
                  {"can_edit": can(request.user, "edit_reference"), **(context or {})})


def _status(row: Any) -> str:
    return str(row.get_status_display())


def _versioned(**columns: Callable[[Any], Any]) -> Columns:
    """The columns plus the version and status of a catalogue record."""
    return {"version": lambda o: o.version, "status": _status, **columns}


SHEET_COLUMNS = _versioned(
    id=str, nature=lambda o: str(o.get_nature_display()), thickness=lambda o: o.thickness,
    profile=lambda o: str(o.get_profile_display()),
    dimension=lambda o: o.dimension_code.code if o.dimension_code else None)
PRODUCT_COLUMNS = _versioned(
    code=str, geometry=lambda o: str(o.get_geometry_display()),
    role=lambda o: str(o.get_role_display()), cut=lambda o: str(o.cut_reference or ""))
FORMAT_COLUMNS = _versioned(
    name=lambda o: o.name, type=lambda o: str(o.get_type_display()), speed=lambda o: o.line_speed)
TEMPLATE_COLUMNS = _versioned(
    product=lambda o: str(o.product), sheet=lambda o: str(o.sheet),
    strategy=lambda o: str(o.get_strategy_display()),
    validation=lambda o: str(o.get_validation_display()),
    drawing=lambda o: str(o.drawing or ""))
DRAWING_COLUMNS: Columns = {
    "number": lambda o: o.number, "title": lambda o: o.title, "revision": lambda o: o.revision,
    "date": lambda o: o.date, "status": _status}
REGISTER_COLUMNS: Columns = {
    "ref": lambda o: o.ref, "source": lambda o: f"{o.source} {o.location}",
    "origin": lambda o: f"{o.original} {o.conflicting}".strip(), "impact": lambda o: o.impact,
    "applied": lambda o: f"{o.applied} {o.decision}".strip(),
    "links": lambda o: " ".join(str(x) for x in [*o.sheets.all(), *o.products.all()]),
    "status": _status}
VERSION_COLUMNS: Columns = {
    "number": lambda o: Shown(o.number, str(o)),
    "published": lambda o: o.published_at if o.published_at else Shown(None, "Brouillon"),
    "notes": lambda o: o.notes}
MATERIAL_COLUMNS: Columns = {
    "designation": lambda o: o.designation, "form": lambda o: str(o.get_supply_form_display()),
    "grade": lambda o: o.grade, "code": lambda o: o.article_code, "status": _status}


def _list(request: HttpRequest, template: str, queryset: QuerySet[Any], columns: Columns,
          filtered: bool = True) -> HttpResponse:
    context = {}
    if filtered:
        context["filter_form"] = CatalogueFilterForm(request.GET or None)
        queryset = context["filter_form"].apply(queryset)
    return _page(request, template, {**context, **paginate(request, queryset, columns=columns)})


def _edit(request: HttpRequest, form_class: type[BaseModelForm[Any]], title: StrOrPromise, done: Callable[[Any], HttpResponse], instance: Any = None, initial: dict[str, Any] | None = None) -> HttpResponse:
    """Form page with PRG; `done(obj)` builds the redirect."""
    form = form_class(request.POST or None, request.FILES or None, instance=instance,
                      initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        messages.success(request, _("Enregistré."))
        return done(obj)
    return _page(request, "form", {"form": form, "object": instance, "title": title,
        "cascade": form.compatibility() if isinstance(form, LayoutTemplateForm) else None})


def _detail_redirect(name: str) -> Callable[[Any], HttpResponse]:
    return lambda obj: redirect(f"refdata:{name}", obj.pk)


# --- Catalogue versions and PSF dictionary ----------------------------------

@login_required
@view_access
@get_or_post
def version_list(request: HttpRequest) -> HttpResponse:
    """version_list.html also gets `form` (new version)."""
    form = CatalogueVersionForm(request.POST or None)
    if request.method == "POST":
        if not can(request.user, "edit_reference"):
            raise PermissionDenied
        if form.is_valid():
            version = form.save()
            messages.success(request, _("Version créée."))
            return redirect("refdata:version_detail", version.pk)
    return _page(request, "version_list", {
        "form": form,
        **paginate(request, CatalogueVersion.objects.all(), columns=VERSION_COLUMNS)})


@login_required
@view_access
@require_GET
def version_detail(request: HttpRequest, pk: int) -> HttpResponse:
    version = get_object_or_404(CatalogueVersion, pk=pk)
    return _page(request, "version_detail", {
        "object": version, "dimensions": version.dimensioncodes.order_by("code"),
        "cuts": version.cutreferences.order_by("cut")})


@login_required
@edit_access
@require_POST
def version_publish(request: HttpRequest, pk: int) -> HttpResponse:
    with transaction.atomic():
        version = get_object_or_404(CatalogueVersion.objects.select_for_update(), pk=pk)
        if version.number == RESERVED_VERSION:
            messages.error(request, _("Les codes proposés ne se publient pas."))
        elif version.published_at:
            messages.error(request, _("Version déjà publiée."))
        else:
            version.published_at = timezone.now()
            version.save(update_fields=["published_at", "updated_at"])
            messages.success(request, _("Version publiée."))
    return redirect("refdata:version_detail", pk)


def _entry(request: HttpRequest, form_class: type[BaseModelForm[Any]], title: StrOrPromise, version: CatalogueVersion, instance: Any = None) -> HttpResponse:
    """Dictionary rows of a published version are read-only (FR-02)."""
    if version.published_at:
        if not is_admin(request.user):
            messages.error(request, _("Version publiée : lecture seule."))
            return redirect("refdata:version_detail", version.pk)
        if request.method == "GET":
            messages.warning(request, _("Catalogue publié : cette modification change des "
                                        "codes PSF en service."))
    return _edit(request, form_class, title,
                 lambda obj: redirect("refdata:version_detail", obj.version_id),
                 instance=instance, initial={"version": version.pk})


@login_required
@edit_access
@get_or_post
def dimension_create(request: HttpRequest, version_pk: int) -> HttpResponse:
    return _entry(request, DimensionCodeForm, _("Nouveau code dimension"),
                  get_object_or_404(CatalogueVersion, pk=version_pk))


@login_required
@edit_access
@get_or_post
def dimension_edit(request: HttpRequest, pk: int) -> HttpResponse:
    entry = get_object_or_404(DimensionCode.objects.select_related("version"), pk=pk)
    return _entry(request, DimensionCodeForm, _("Code dimension"), entry.version, entry)


@login_required
@edit_access
@get_or_post
def cut_create(request: HttpRequest, version_pk: int) -> HttpResponse:
    return _entry(request, CutReferenceForm, _("Nouvelle référence de coupe"),
                  get_object_or_404(CatalogueVersion, pk=version_pk))


@login_required
@edit_access
@get_or_post
def cut_edit(request: HttpRequest, pk: int) -> HttpResponse:
    entry = get_object_or_404(CutReference.objects.select_related("version"), pk=pk)
    return _entry(request, CutReferenceForm, _("Référence de coupe"), entry.version, entry)


# --- Sheets and cutting products ---------------------------------------------

# --- Raw material articles (FS §6.3) ----------------------------------------

@login_required
@view_access
@require_GET
def material_list(request: HttpRequest) -> HttpResponse:
    form = MaterialListFilterForm(request.GET or None)
    return _page(request, "material_list", {
        "filter_form": form, "can_register": can(request.user, "register_material"),
        **paginate(request, form.apply(RawMaterial.objects.all()), columns=MATERIAL_COLUMNS)})


@login_required
@register_access
@get_or_post
def material_create(request: HttpRequest) -> HttpResponse:
    """Saved as `draft`. `?next=wizard` returns to step 1 with the article selected,
    `?next=typed` to the typed dimensions. A GET may fill the size fields (FS §10.1)."""
    form = RawMaterialForm(request.POST or None, initial={
        name: request.GET[name] for name in (
            "supply_form", "nature", "thickness", "width", "sheet_length", "profile")
        if name in request.GET})
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data)
        confirmed = data.pop("confirm_duplicate")
        try:
            material = services.register_material(
                cast(User, request.user), confirm_duplicate=confirmed, **data)
        except ServiceError as error:
            form.add_service_error(error)
        else:
            messages.success(request, _("Matière enregistrée, à valider."))
            step = {"wizard": "cutting:wizard_material", "typed": "cutting:wizard_typed"}.get(
                request.GET.get("next", ""))
            if step:
                return redirect(f"{reverse(step)}?material={material.pk}")
            return redirect("refdata:material_detail", material.pk)
    return _page(request, "material_form", {
        "form": form, "object": None, "title": _("Nouvelle matière première")})


@login_required
@view_access
@require_GET
def material_detail(request: HttpRequest, pk: int) -> HttpResponse:
    material = get_object_or_404(RawMaterial.objects.select_related("declared_product"), pk=pk)
    return _page(request, "material_detail", {
        "object": material, "sheets": material.sheets.select_related("dimension_code"),
        "can_validate": can(request.user, "validate_entries"),
        "can_order": can(request.user, "create_jobs"),
        "notices": material_notices(cast(User, request.user), material)})


@login_required
@edit_access
@require_POST
def material_count(request: HttpRequest, pk: int) -> HttpResponse:
    """"Corriger le nombre déclaré" (FS §6.5); `next` returns to the order's page."""
    material = get_object_or_404(RawMaterial, pk=pk)
    value = request.POST.get("declared_count", "")
    try:
        services.correct_declared_count(
            cast(User, request.user), material, int(value) if value.isdecimal() else 0)
    except ServiceError as error:
        messages.error(request, str(error.message))
    else:
        messages.success(request, _("Enregistré."))
    return redirect_back(request, reverse("refdata:material_detail", args=[pk]))


@login_required
@edit_access
@get_or_post
def material_edit(request: HttpRequest, pk: int) -> HttpResponse:
    material = get_object_or_404(RawMaterial, pk=pk)
    form = RawMaterialForm(request.POST or None, instance=material)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Enregistré."))
        return redirect("refdata:material_detail", pk)
    return _page(request, "material_form", {
        "form": form, "object": material, "title": _("Matière première")})


@login_required
@view_access
@require_POST
def material_status(request: HttpRequest, pk: int) -> HttpResponse:
    """Each service checks its own capability."""
    material = get_object_or_404(RawMaterial, pk=pk)
    action = request.POST.get("action")
    try:
        if action == "validate":
            services.validate_material(cast(User, request.user), material)
        elif action in ("archive", "restore"):
            services.set_material_archived(cast(User, request.user), material, action == "archive")
        else:
            raise ServiceError("E-INPUT", _("Action inconnue."), "action", 400)
    except ServiceError as error:
        if error.status == 403:
            raise PermissionDenied from None
        messages.error(request, str(error.message))
    else:
        messages.success(request, _("Enregistré."))
    return redirect("refdata:material_detail", pk)


@login_required
@view_access
@require_GET
def sheet_list(request: HttpRequest) -> HttpResponse:
    return _list(request, "sheet_list", Sheet.objects.select_related(
        "dimension_code", "profile_value"), SHEET_COLUMNS)


@login_required
@edit_access
@get_or_post
def sheet_create(request: HttpRequest) -> HttpResponse:
    return _edit(request, SheetForm, _("Nouvelle feuille"), _detail_redirect("sheet_detail"))


@login_required
@view_access
@require_GET
def sheet_detail(request: HttpRequest, pk: int) -> HttpResponse:
    sheet = get_object_or_404(
        Sheet.objects.select_related("dimension_code", "source_document"), pk=pk)
    return _page(request, "sheet_detail", {
        "object": sheet, "templates": sheet.templates.select_related("product"),
        "register_items": sheet.register_items.all(),
        "warnings": register_warnings(sheets=[sheet])})


@login_required
@edit_access
@get_or_post
def sheet_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _edit(request, SheetForm, _("Feuille"), _detail_redirect("sheet_detail"),
                 instance=get_object_or_404(Sheet, pk=pk))


@login_required
@view_access
@require_GET
def product_list(request: HttpRequest) -> HttpResponse:
    return _list(request, "product_list", CuttingProduct.objects.select_related(
        "cut_reference"), PRODUCT_COLUMNS)


@login_required
@edit_access
@get_or_post
def product_create(request: HttpRequest) -> HttpResponse:
    return _edit(request, CuttingProductForm, _("Nouveau produit"),
                 _detail_redirect("product_detail"))


@login_required
@view_access
@require_GET
def product_detail(request: HttpRequest, pk: int) -> HttpResponse:
    product = get_object_or_404(
        CuttingProduct.objects.select_related("cut_reference", "source_document"), pk=pk)
    return _page(request, "product_detail", {
        "object": product, "templates": product.templates.select_related("sheet"),
        "format_parts": product.format_parts.select_related("can_format"),
        "register_items": product.register_items.all(),
        "warnings": register_warnings(products=[product])})


@login_required
@edit_access
@get_or_post
def product_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _edit(request, CuttingProductForm, _("Produit"), _detail_redirect("product_detail"),
                 instance=get_object_or_404(CuttingProduct, pk=pk))


# --- Can formats (record and its parts saved together) ------------------------

def _format(request: HttpRequest, title: StrOrPromise, instance: Any = None) -> HttpResponse:
    data = request.POST or None
    form = CanFormatForm(data, instance=instance)
    formset = FormatPartFormSet(data, instance=form.instance)
    # form first: the formset rules read the type and status it puts on the instance
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        adding = form.instance.pk is None
        try:
            with transaction.atomic():
                can_format = form.save()
                formset.save()
        except IntegrityError:
            if adding:
                form.instance.pk = None
            form.add_error(None, _("Deux pièces ne peuvent pas échanger leur rôle : "
                                   "supprimez puis ajoutez."))
        else:
            messages.success(request, _("Enregistré."))
            return redirect("refdata:format_detail", can_format.pk)
    return _page(request, "format_form", {
        "form": form, "formset": formset, "object": instance, "title": title,
        "roles": {str(pk): role for pk, role in CuttingProduct.objects.values_list("pk", "role")}})


@login_required
@view_access
@require_GET
def format_list(request: HttpRequest) -> HttpResponse:
    return _list(request, "format_list", CanFormat.objects.order_by("name"),
                 FORMAT_COLUMNS)


@login_required
@edit_access
@get_or_post
def format_create(request: HttpRequest) -> HttpResponse:
    return _format(request, _("Nouveau format"))


@login_required
@view_access
@require_GET
def format_detail(request: HttpRequest, pk: int) -> HttpResponse:
    can_format = get_object_or_404(CanFormat, pk=pk)
    return _page(request, "format_detail", {
        "object": can_format, "parts": can_format.parts.select_related("product")})


@login_required
@edit_access
@get_or_post
def format_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _format(request, _("Format"), get_object_or_404(CanFormat, pk=pk))


# --- Drawings and layout templates --------------------------------------------

@login_required
@view_access
@require_GET
def drawing_list(request: HttpRequest) -> HttpResponse:
    return _list(request, "drawing_list", SourceDocument.objects.order_by("number", "revision"),
                 DRAWING_COLUMNS)


@login_required
@edit_access
@get_or_post
def drawing_create(request: HttpRequest) -> HttpResponse:
    return _edit(request, SourceDocumentForm, _("Nouveau plan"),
                 _detail_redirect("drawing_detail"))


@login_required
@view_access
@require_GET
def drawing_detail(request: HttpRequest, pk: int) -> HttpResponse:
    drawing = get_object_or_404(SourceDocument, pk=pk)
    return _page(request, "drawing_detail", {
        "object": drawing, "sheets": drawing.sheets.all(), "products": drawing.products.all(),
        "templates": drawing.templates.select_related("product", "sheet")})


@login_required
@edit_access
@get_or_post
def drawing_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _edit(request, SourceDocumentForm, _("Plan"), _detail_redirect("drawing_detail"),
                 instance=get_object_or_404(SourceDocument, pk=pk))


@login_required
@view_access
@require_GET
def drawing_file(request: HttpRequest, pk: int) -> FileResponse:
    return serve_upload(get_object_or_404(SourceDocument, pk=pk).file)


@login_required
@view_access
@require_GET
def drawing_preview(request: HttpRequest, pk: int) -> FileResponse:
    return serve_upload(get_object_or_404(SourceDocument, pk=pk).preview)


@login_required
@view_access
@require_GET
def template_list(request: HttpRequest) -> HttpResponse:
    return _list(request, "template_list", LayoutTemplate.objects.select_related(
        "product", "sheet", "drawing").order_by("product__code", "sheet__internal_id", "pk"),
        TEMPLATE_COLUMNS)


@login_required
@edit_access
@get_or_post
def template_create(request: HttpRequest) -> HttpResponse:
    return _edit(request, LayoutTemplateForm, _("Nouveau gabarit"),
                 lambda obj: redirect("refdata:template_list"))


@login_required
@edit_access
@get_or_post
def template_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _edit(request, LayoutTemplateForm, _("Gabarit"),
                 lambda obj: redirect("refdata:template_list"),
                 instance=get_object_or_404(LayoutTemplate, pk=pk))


# --- Product / sheet compatibility --------------------------------------------

@login_required
@view_access
@get_or_post
def compatibility_matrix(request: HttpRequest) -> HttpResponse:
    products, sheets = compatibility.records()
    posted = request.method == "POST"
    if posted and not can(request.user, "edit_reference"):
        raise PermissionDenied
    form = CompatibilityForm(request.POST if posted else None, products=products, sheets=sheets)
    if posted and form.is_valid():
        count = compatibility.save_decisions(form.cleaned_data["choices"])
        messages.success(request, _("%(count)d compatibilité(s) modifiée(s).") % {"count": count})
        return redirect("refdata:compatibility")
    return _page(request, "compatibility", {
        "form": form, "sheets": sheets, "rows": compatibility.matrix(products, sheets)})


# --- Value lists (update 3.4) ------------------------------------------------

def _known(name: str) -> None:
    if name not in lists.TITLES:
        raise Http404


@login_required
@view_access
@require_GET
def list_index(request: HttpRequest) -> HttpResponse:
    return _page(request, "list_index", {"lists": [
        {"name": name, "title": title, "count": len(lists.BUILT_IN[name]) + len(lists.added(name))}
        for name, title in lists.TITLES.items()]})


@login_required
@view_access
@require_GET
def list_values(request: HttpRequest, name: str) -> HttpResponse:
    _known(name)
    archived = request.GET.get("archived") == "1"
    words = lists.BUILT_IN[name]
    rows = [{"code": code, "label": label, "base": "", "order": "", "value": None,
             "uses": ListValue(list=name, code=code).used_by() if name == lists.NATURE else None,
             "archived": False} for code, label in words.items()]
    for value in ListValue.objects.filter(list=name):
        if value.archived and not archived:
            continue
        rows.append({"code": value.code, "label": value.label, "base": words.get(value.base, ""),
                     "order": value.order, "value": value, "uses": value.used_by(),
                     "archived": value.archived})
    return _page(request, "list_values", {
        "name": name, "title": lists.TITLES[name], "rows": rows, "archived": archived,
        "nature": name == lists.NATURE})


def _list_value(request: HttpRequest, name: str, instance: ListValue | None,
                title: StrOrPromise) -> HttpResponse:
    form = ListValueForm(request.POST or None, instance=instance, name=name)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Enregistré."))
        return redirect("refdata:list_values", name)
    return _page(request, "form", {"form": form, "object": None, "title": title})


@login_required
@edit_access
@get_or_post
def list_value_create(request: HttpRequest, name: str) -> HttpResponse:
    _known(name)
    return _list_value(request, name, None, _("Nouvelle valeur"))


@login_required
@edit_access
@get_or_post
def list_value_edit(request: HttpRequest, pk: int) -> HttpResponse:
    value = get_object_or_404(ListValue, pk=pk)
    return _list_value(request, value.list, value, _("Modifier la valeur"))


@login_required
@edit_access
@require_POST
def list_value_status(request: HttpRequest, pk: int) -> HttpResponse:
    value = get_object_or_404(ListValue, pk=pk)
    value.archived = request.POST.get("action") == "archive"
    value.save(update_fields=["archived", "updated_at"])
    messages.success(request, _("Enregistré."))
    return redirect("refdata:list_values", value.list)


# --- Validation register and PSF ----------------------------------------------

@login_required
@view_access
@require_GET
def register_list(request: HttpRequest) -> HttpResponse:
    return _list(request, "register_list",
                 RegisterItem.objects.prefetch_related("sheets", "products"), REGISTER_COLUMNS,
                 filtered=False)


@login_required
@edit_access
@get_or_post
def register_create(request: HttpRequest) -> HttpResponse:
    return _edit(request, RegisterItemForm, _("Nouveau point"),
                 lambda obj: redirect("refdata:register_list"))


@login_required
@edit_access
@get_or_post
def register_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _edit(request, RegisterItemForm, _("Point de validation"),
                 lambda obj: redirect("refdata:register_list"),
                 instance=get_object_or_404(RegisterItem, pk=pk))


@login_required
@view_access
@require_GET
def psf_builder(request: HttpRequest) -> HttpResponse:
    """The page posts both forms with fetch to /api/v1/psf/."""
    version, catalogue = published_catalogue()
    return _page(request, "psf_builder", {
        "generate_form": PsfGenerateForm(catalogue=catalogue, auto_id="gen_%s"),
        "parse_form": PsfParseForm(auto_id="parse_%s"),
        "version": version, "codes": browse_codes(catalogue),
        "cascade": compatibility.psf_data(catalogue.cuts if catalogue else {})})


@login_required
@edit_access
@get_or_post
def psf_import(request: HttpRequest) -> HttpResponse:
    """Batch check of article codes against the published catalogue. Nothing is stored;
    the report travels through the session (PRG) and is shown once."""
    version, catalogue = published_catalogue()
    posted = request.method == "POST"
    form = ArticleCodeImportForm(request.POST if posted else None,
                                 request.FILES if posted else None)
    report: dict[str, Any] | None
    if posted and form.is_valid():
        if catalogue is None:  # BR-03
            form.add_error(None, _("Aucune version de catalogue publiée."))
        else:
            report = ArticleCodeResource(catalogue).check(form.cleaned_data["file"])
            request.session["psf_import"] = {**report, "catalogue_version": version}
            return redirect("refdata:psf_import")
    report = None if posted else request.session.pop("psf_import", None)
    return render(request, "refdata/psf_import.html",
                  {"form": form, "version": version, "report": report},
                  status=400 if posted else 200)
