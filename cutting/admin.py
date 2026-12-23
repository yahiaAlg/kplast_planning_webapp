"""Jobs and plans are created and calculated through cutting.services (roles, states,
lock_version, frozen snapshot), so those fields are read-only here. The Admin can correct the
remaining ones and delete any record. Released revisions stay unmodifiable."""
from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from core.admin_base import RoleAdmin, RoleInline
from cutting.models import Approval, CuttingJob, ExecutionRecord, PlanRevision


class ReadOnlyInline(RoleInline):
    def has_add_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False


class RevisionInline(ReadOnlyInline):
    model = PlanRevision
    fields = ("rev", "product", "sheet", "strategy", "quantity", "psf_code", "released_at")
    show_change_link = True


@admin.register(CuttingJob)
class CuttingJobAdmin(RoleAdmin):
    can_add = False
    list_display = ("number", "requester", "status", "unit", "created_at")
    list_filter = ("status",)
    list_select_related = ("requester",)
    search_fields = ("number",)
    inlines = (RevisionInline,)

    def get_readonly_fields(self, request: HttpRequest, obj: object = None) -> list[str]:
        editable = {"requester", "cancel_reason"}
        return [f.name for f in CuttingJob._meta.fields if f.name not in editable and f.name != "id"]


class ApprovalInline(RoleInline):
    model = Approval
    can_add = False
    fields = ("kind", "decision", "user", "reason", "at")
    readonly_fields = ("kind", "decision", "user", "at")

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return self._may_edit(request)


class ExecutionInline(RoleInline):
    model = ExecutionRecord
    can_add = False
    fields = ("sheets_cut", "blanks_good", "blanks_rejected", "operator", "at", "note")
    readonly_fields = ("operator",)

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return self._may_edit(request)


@admin.register(PlanRevision)
class PlanRevisionAdmin(RoleAdmin):
    can_add = False
    list_display = ("job", "rev", "product", "sheet", "strategy", "psf_code", "released_at")
    list_filter = ("strategy",)
    list_select_related = ("job", "product", "sheet")
    search_fields = ("job__number", "psf_code")
    inlines = (ApprovalInline, ExecutionInline)

    def get_readonly_fields(self, request: HttpRequest, obj: object = None) -> list[str]:
        return [f.name for f in PlanRevision._meta.fields if f.name != "id"]

    def save_model(self, request: HttpRequest, obj: Any, form: Any, change: bool) -> None:
        """Only the decisions and executions below are saved: the plan itself is frozen."""
