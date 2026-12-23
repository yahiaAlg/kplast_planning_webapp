"""Reference data, with the same validation as the application forms.
Records are archived through their status, never deleted."""
from __future__ import annotations

from typing import Any
from django.http import HttpRequest
from refdata.models import CatalogueVersion, CuttingProduct, LayoutTemplate, RegisterItem, Sheet, SourceDocument
from django import forms
from django.contrib import admin
from django.db import models
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from core.admin_base import RoleAdmin, RoleInline
from core.permissions import admin_acting
from refdata.forms import (BaseFormatPartFormSet, CanFormatForm, CatalogueVersionForm,
                           CutReferenceForm, CuttingProductForm, DimensionCodeForm,
                           FormatPartForm, LayoutTemplateForm, RegisterItemForm, SheetForm,
                           SourceDocumentForm)
from refdata.models import (CanFormat, CatalogueVersion, Compatibility, CutReference, CuttingProduct,
                            DimensionCode, FormatPart, LayoutTemplate, RegisterItem, Sheet,
                            SourceDocument)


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


@admin.register(Sheet)
class SheetAdmin(ReferenceAdmin):
    form = SheetForm
    list_display = ("internal_id", "nature", "thickness", "profile", "status", "version")
    list_filter = ("status", "nature", "profile")
    search_fields = ("internal_id",)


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
