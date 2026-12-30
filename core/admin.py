"""Users and roles, company information, audit journal."""
from __future__ import annotations

from typing import Any
from django.contrib.admin.options import InlineModelAdmin
from django.http import HttpRequest, HttpResponse
from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group, User
from django.core.exceptions import PermissionDenied
from django.db import models
from django.db.models import QuerySet
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from core.admin_base import RoleAccess, RoleAdmin
from core.forms import CompanyInformationForm
from core.models import AuditLog, CompanyInformation, Profile
from core.permissions import is_admin
from core.unlock import JOURNAL, unlocked

admin.site.site_header = admin.site.site_title = _("Découpe — administration")


class AdminOnly(RoleAccess):
    view_capability = edit_capability = "manage_users"


class ProfileInline(AdminOnly, admin.StackedInline):
    model = Profile
    fields = ("role", "theme")
    extra = 0
    max_num = 1


class RoleUserAdmin(AdminOnly, UserAdmin):
    """The Admin may delete an account that nothing refers to; one with history (journal,
    jobs) is protected and is deactivated instead. Roles replace Django groups."""
    actions = None

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        if obj is not None and (obj == request.user
                                or (obj.is_superuser and not request.user.is_superuser)):
            return False
        return is_admin(request.user)

    list_display = ("username", "first_name", "last_name", "role", "is_staff", "is_active")
    list_filter = ("is_active", "is_staff", "profile__role")
    list_select_related = ("profile",)

    @admin.display(description=_("rôle"))
    def role(self, user: User) -> str:
        profile = getattr(user, "profile", None)
        return profile.get_role_display() if profile else "—"

    def get_inlines(self, request: HttpRequest, obj: User | None) -> list[type[InlineModelAdmin]]:
        # No inline on creation: the signal has already made the profile.
        return [ProfileInline] if obj else []

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        if obj is not None and obj.is_superuser and not request.user.is_superuser:
            return False
        return super().has_change_permission(request, obj)

    def get_readonly_fields(self, request: HttpRequest, obj: object = None) -> list[str] | tuple[str, ...]:
        fields = super().get_readonly_fields(request, obj)
        if request.user.is_superuser:
            return fields
        return (*fields, "is_superuser", "groups", "user_permissions")


admin.site.unregister(Group)
admin.site.unregister(User)
admin.site.register(User, RoleUserAdmin)


@admin.register(CompanyInformation)
class CompanyInformationAdmin(AdminOnly, admin.ModelAdmin):
    """Singleton: the list opens the only record, which cannot be added or deleted."""
    form = CompanyInformationForm
    # Uploads have no public URL, so no "currently" link to MEDIA_URL.
    formfield_overrides = {models.ImageField: {"widget": forms.FileInput}}
    readonly_fields = ("current_logo", "updated_at")

    @admin.display(description=_("logo actuel"))
    def current_logo(self, company: CompanyInformation) -> str:
        if not company.logo:
            return "—"
        return format_html('<a href="{}">{}</a>', reverse("core:company_logo"),
                           company.logo.name.rsplit("/", 1)[-1])

    def has_add_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def changelist_view(self, request: HttpRequest, extra_context: dict[str, Any] | None = None) -> HttpResponse:
        if not self.has_view_permission(request):
            raise PermissionDenied
        CompanyInformation.load()
        return redirect("admin:core_companyinformation_change", 1)


@admin.register(AuditLog)
class AuditLogAdmin(RoleAdmin):
    list_display = ("at", "user", "action", "entity", "entity_id")
    list_filter = ("action", "entity")
    list_select_related = ("user",)
    search_fields = ("=entity_id", "user__username")
    date_hierarchy = "at"
    can_add = False
    actions = ()  # bulk delete is offered here
    delete_view = admin.ModelAdmin.delete_view  # the journal has nothing depending on it

    def has_add_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    # The Administrator may edit and delete entries here; the application itself cannot.
    def save_model(self, request: HttpRequest, obj: AuditLog, form: Any, change: bool) -> None:
        with unlocked(JOURNAL):
            obj.save()

    def delete_model(self, request: HttpRequest, obj: AuditLog) -> None:
        with unlocked(JOURNAL):
            obj.delete()

    def delete_queryset(self, request: HttpRequest, queryset: QuerySet[AuditLog]) -> None:
        with unlocked(JOURNAL):
            queryset.delete()
