"""Admin rights follow the role matrix (requirements §6), not Django model permissions;
`is_staff` only opens the site. The Admin role may change and delete every record except the
audit journal; deletions go through the application's confirmation page (core.records)."""
from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.contrib import admin

from core.permissions import can, is_admin


class RoleAccess:
    view_capability: str = "view"
    edit_capability: str | None = None  # None: the Admin only
    can_add = True  # False: created by the application only

    def _may_edit(self, request: HttpRequest) -> bool:
        return is_admin(request.user) or (
            self.edit_capability is not None and can(request.user, self.edit_capability))

    def has_module_permission(self, request: HttpRequest) -> bool:
        return can(request.user, self.view_capability)

    def has_view_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return can(request.user, self.view_capability)

    def has_add_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return self.can_add and self._may_edit(request)

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return self._may_edit(request)

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False


class RoleAdmin(RoleAccess, admin.ModelAdmin):
    """Versions and authorship are set by signals, never typed."""
    actions = None  # no bulk delete: each deletion shows what goes with it

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return is_admin(request.user)

    def delete_view(self, request: HttpRequest, object_id: str,
                    extra_context: dict[str, object] | None = None) -> HttpResponse:
        return redirect("core:record_delete", self.model._meta.label_lower, int(object_id))

    def get_readonly_fields(self, request: HttpRequest, obj: object = None) -> list[str] | tuple[str, ...]:
        from core.models import ReferenceModel

        names = ["created_by", "created_at", "updated_at"]
        if issubclass(self.model, ReferenceModel):
            names.insert(0, "version")
        present = {f.name for f in self.model._meta.fields}
        return (*super().get_readonly_fields(request, obj), *(n for n in names if n in present))


class RoleInline(RoleAccess, admin.TabularInline):
    extra = 0
