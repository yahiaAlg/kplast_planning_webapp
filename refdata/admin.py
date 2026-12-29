"""Reference data, with the same validation as the application forms. Only the Admin deletes
(core.records). Saved entries, former codes and variants are written by the application; the
Admin may edit them."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, cast
from django.contrib.auth.models import User
from django.http import HttpRequest
from django import forms
from django.contrib import admin
from django.db import models
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from core.admin_base import AppWrittenAdmin, RoleAdmin, RoleInline
from core.permissions import admin_acting
from cutting import admin_effects
from refdata import lists
from refdata.forms import (BaseFormatPartFormSet, CanFormatForm, CatalogueVersionForm,
                           CutReferenceForm, CuttingProductForm, DimensionCodeForm,
                           FormatPartForm, LayoutTemplateForm, NOT_ARCHIVED, RawMaterialForm,
                           RegisterItemForm, SheetForm, SourceDocumentForm)
from refdata.models import (CanFormat, CatalogueVersion, Compatibility, CutReference, CuttingProduct,
                            DimensionCode, FormatPart, FormerCode, LayoutTemplate, LayoutVariant,
                            PsfEntry, RawMaterial, RegisterItem, Sheet, SourceDocument)
from refdata.services import MATERIAL_FIELDS, register_material


class NatureFilter(admin.SimpleListFilter):
    title, parameter_name = _("nature"), "nature"

    def lookups(self, request: HttpRequest, model_admin: Any) -> Any:
        return lists.nature_choices()

    def queryset(self, request: HttpRequest, queryset: Any) -> Any:
        return queryset.filter(nature=self.value()) if self.value() else queryset


class ReferenceAdmin(RoleAdmin):
    edit_capability = "edit_reference"


class EntryInline(RoleInline):
    """Dictionary rows: editable and removable until the version is published."""
    edit_capability = "edit_reference"

    def _open(self, version: CatalogueVersion | None) -> bool:
        return version is None or version.published_at is None or admin_acting()

    def has_add_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return self._open(obj) and super().has_add_permission(request, obj)

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return self._open(obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return self._open(obj) and self._may_edit(request)


class DimensionCodeInline(EntryInline):
    model = DimensionCode
    form = DimensionCodeForm


class CutReferenceInline(EntryInline):
    model = CutReference
    form = CutReferenceForm


@admin.register(CatalogueVersion)
class CatalogueVersionAdmin(ReferenceAdmin):
    """Publication stays an application action (FR-02)."""
    form = CatalogueVersionForm
    list_display = ("number", "published_at")
    readonly_fields = ("published_at",)
    inlines = (DimensionCodeInline, CutReferenceInline)

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        if obj is not None and obj.published_at:
            return False
        return super().has_change_permission(request, obj)


@admin.register(SourceDocument)
class SourceDocumentAdmin(ReferenceAdmin):
    form = SourceDocumentForm
    list_display = ("number", "revision", "title", "status", "version")
    list_filter = ("status",)
    search_fields = ("number", "title")
    formfield_overrides = {models.FileField: {"widget": forms.FileInput},
                           models.ImageField: {"widget": forms.FileInput}}
    readonly_fields = ("current_file", "current_preview")

    def _link(self, document: SourceDocument, field: str, route: str) -> str:
        upload = getattr(document, field)
        if not upload:
            return "—"
        return format_html('<a href="{}">{}</a>', reverse(route, args=[document.pk]),
                           upload.name.rsplit("/", 1)[-1])

    @admin.display(description=_("fichier actuel"))
    def current_file(self, document: SourceDocument) -> str:
        return self._link(document, "file", "refdata:drawing_file")

    @admin.display(description=_("aperçu actuel"))
    def current_preview(self, document: SourceDocument) -> str:
        return self._link(document, "preview", "refdata:drawing_preview")

    def get_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        fields = super().get_fields(request, obj)
        if self.has_change_permission(request, obj):
            return fields
        return [f for f in fields if f not in ("file", "preview")]  # they link to MEDIA_URL


class SheetAdminForm(SheetForm):
    """The sheet form plus the article it is cut from and the coil side margins (FS §6.6)."""
    MARGINS = ("margin_left", "margin_right")

    class Meta(SheetForm.Meta):
        fields = [*SheetForm.Meta.fields, "raw_material", "margin_mode", "margin_percent",
                  "margin_left", "margin_right"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.offer("raw_material", NOT_ARCHIVED)
        for name in ("margin_mode", *self.MARGINS):  # empty means no margin
            if name in self.fields:
                self.fields[name].required = False

    def clean(self) -> dict[str, Any]:
        data = super().clean()
        if "margin_mode" in data:
            data["margin_mode"] = data["margin_mode"] or Sheet.MarginMode.NONE
        for name in self.MARGINS:
            if name in data and data[name] is None:
                data[name] = Decimal(0)
        return data


@admin.register(Sheet)
class SheetAdmin(ReferenceAdmin):
    form = SheetAdminForm
    list_display = ("internal_id", "get_nature_display", "thickness", "profile", "raw_material", "status",
                    "version")
    list_filter = ("status", NatureFilter, "profile")
    list_select_related = ("raw_material",)
    search_fields = ("internal_id", "raw_material__designation")


@admin.register(CuttingProduct)
class CuttingProductAdmin(ReferenceAdmin):
    form = CuttingProductForm
    list_display = ("code", "geometry", "role", "status", "version")
    list_filter = ("status", "geometry", "role")
    search_fields = ("code",)


@admin.register(LayoutTemplate)
class LayoutTemplateAdmin(ReferenceAdmin):
    form = LayoutTemplateForm
    list_display = ("product", "sheet", "strategy", "validation", "status", "version")
    list_filter = ("status", "strategy", "validation")
    list_select_related = ("product", "sheet")
    search_fields = ("product__code", "sheet__internal_id")


class FormatPartInline(RoleInline):
    model = FormatPart
    form = FormatPartForm
    formset = BaseFormatPartFormSet
    edit_capability = "edit_reference"
    max_num = 3

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return self._may_edit(request)


@admin.register(Compatibility)
class CompatibilityAdmin(ReferenceAdmin):
    list_display = ("product", "sheet", "state")
    list_filter = ("state", "product", "sheet")

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return self._may_edit(request)  # removing a decision returns the pair to automatic


@admin.register(CanFormat)
class CanFormatAdmin(ReferenceAdmin):
    form = CanFormatForm
    list_display = ("name", "type", "line_speed", "status", "version")
    list_filter = ("status", "type")
    search_fields = ("name",)
    inlines = (FormatPartInline,)


@admin.register(RegisterItem)
class RegisterItemAdmin(ReferenceAdmin):
    form = RegisterItemForm
    list_display = ("ref", "source", "status")
    list_filter = ("status",)
    search_fields = ("ref", "source")
    filter_horizontal = ("sheets", "products")


@admin.register(RawMaterial)
class RawMaterialAdmin(ReferenceAdmin):
    """Validation and archiving stay on the article page: they also act on a bundle's sheet."""
    form = RawMaterialForm
    list_display = ("designation", "supply_form", "grade", "article_code", "status", "version")
    list_filter = ("status", "supply_form", NatureFilter)
    search_fields = ("designation", "article_code", "description")
    readonly_fields = ("designation", "status")

    def get_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        fields = super().get_fields(request, obj)
        if self.has_change_permission(request, obj):
            return fields
        return [f for f in fields if f != "confirm_duplicate"]  # not a model field

    def save_model(self, request: HttpRequest, obj: Any, form: Any, change: bool) -> None:
        if change:
            super().save_model(request, obj, form, change)
            return
        # As on the application page: saved as draft, and a bundle gets its sheet.
        saved = register_material(
            cast(User, request.user), confirm_duplicate=form.cleaned_data["confirm_duplicate"],
            **{name: form.cleaned_data[name] for name in MATERIAL_FIELDS})
        obj.__dict__.update(saved.__dict__)


@admin.register(PsfEntry)
class PsfEntryAdmin(AppWrittenAdmin):
    """An entry's dimensions and status change through correction and validation (FS §5.6,
    §5.8). The Admin may also retype its code and designation."""
    list_display = ("article_code", "designation", "can_height", "sheet", "product", "status",
                    "last_used_at")
    list_filter = ("status", "origin")
    list_select_related = ("sheet__raw_material", "product")
    search_fields = ("article_code", "designation", "former_codes__code")
    fields = ("article_code", "designation", "sheet", "product", "template", "origin",
              "proposed_dimension", "proposed_cut", "status", "version", "validated_by",
              "validated_at", "last_used_at", "created_by", "created_at", "updated_at")

    def get_readonly_fields(self, request: HttpRequest, obj: object = None) -> list[str]:
        return [f for f in self.fields or () if f not in ("article_code", "designation")]

    @admin.display(description=_("hauteur boîte"))
    def can_height(self, entry: PsfEntry) -> Any:
        return entry.product.can_height


class FormerCodeForm(forms.ModelForm):
    class Meta:
        model = FormerCode
        fields = ["entry", "code", "catalogue_version"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if "catalogue_version" in self.fields:  # a former code was held under a published one
            cast(forms.ModelChoiceField, self.fields["catalogue_version"]).queryset = (
                CatalogueVersion.objects.filter(published_at__isnull=False))


@admin.register(FormerCode)
class FormerCodeAdmin(AppWrittenAdmin):
    form = FormerCodeForm
    list_display = ("code", "entry", "catalogue_version", "created_at")
    list_select_related = ("entry__product", "catalogue_version")
    search_fields = ("code", "entry__designation", "entry__article_code")

    def effects(self, obj: Any) -> list[str]:
        return admin_effects.former_code(obj)

    def state(self, request: HttpRequest) -> set[str]:
        return admin_effects.notice_places(cast(User, request.user))

    def differences(self, before: set[str], after: set[str]) -> list[str]:
        return admin_effects.notice_changes(before, after)


@admin.register(LayoutVariant)
class LayoutVariantAdmin(AppWrittenAdmin):
    """The model refuses a template that is not the entry's part on this bundle."""
    list_display = ("entry", "raw_material", "template_status", "created_at")
    list_select_related = ("entry__product", "raw_material", "template")
    search_fields = ("entry__designation", "raw_material__designation")

    @admin.display(description=_("statut"))
    def template_status(self, variant: LayoutVariant) -> str:
        return variant.template.get_status_display()

    def effects(self, obj: Any) -> list[str]:
        return admin_effects.variant(obj)
