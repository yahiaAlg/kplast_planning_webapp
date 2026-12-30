"""Admin rights follow the role matrix (requirements §6), not Django model permissions;
`is_staff` only opens the site. The Admin role may change and delete every record; deletions go
through the application's confirmation page (core.records), except for the audit journal."""
from __future__ import annotations

from typing import Any

from django.contrib import admin, messages
from django.contrib.admin.utils import unquote
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect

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


class AppWrittenAdmin(RoleAdmin):
    """Written by the application. The Admin may also edit or delete (client request), and is
    told what depends on the record: on opening it, and again after a change."""
    can_add = False

    def effects(self, obj: Any) -> list[str]:
        return []

    def state(self, request: HttpRequest) -> Any:
        """What users see now, to compare before and after a change."""
        return None

    def differences(self, before: Any, after: Any) -> list[str]:
        return []

    def write(self, request: HttpRequest, obj: Any, form: Any) -> None:
        obj.save()

    def _tell(self, request: HttpRequest, texts: list[str]) -> None:
        for text in texts:
            self.message_user(request, text, messages.WARNING)

    def change_view(self, request: HttpRequest, object_id: str, form_url: str = "",
                    extra_context: dict[str, Any] | None = None) -> HttpResponse:
        if request.method == "GET":
            obj = self.get_object(request, unquote(object_id))
            if obj is not None and self.has_change_permission(request, obj):
                self._tell(request, self.effects(obj))
        return super().change_view(request, object_id, form_url, extra_context)

    def save_model(self, request: HttpRequest, obj: Any, form: Any, change: bool) -> None:
        if not form.has_changed():
            return
        before = self.state(request)
        self.write(request, obj, form)
        self._tell(request, [*self.differences(before, self.state(request)), *self.effects(obj)])


class RoleInline(RoleAccess, admin.TabularInline):
    extra = 0
