"""Jobs and plans are created and calculated through cutting.services (roles, states,
lock_version, frozen snapshot), so those fields are read-only here. The Admin can correct the
remaining ones and delete any record. Released revisions stay unmodifiable. The Admin may edit an
order's entry, an unblocking's reason and a hidden notice; who and when stay as recorded."""
from typing import Any, cast

from django import forms
from django.contrib import admin
from django.contrib.auth.models import User
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _

from core.admin_base import AppWrittenAdmin, RoleAdmin, RoleInline
from core.records import purging
from cutting import admin_effects
from cutting.models import (Approval, CountUnblock, CuttingJob, DismissedNotice, ExecutionRecord,
                            OrderEntry, PlanRevision)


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


def _released(record: Any) -> bool:
    return record is not None and record.revision.released_at is not None


class ReleasedLinkForm(forms.ModelForm):
    """A record attached to a released plan is changed only when the Admin says so."""
    confirm_released = forms.BooleanField(
        required=False, label=_("Je confirme la modification d'un plan lancé"))

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        if (_released(self.instance) and set(self.changed_data) - {"confirm_released"}
                and not data.get("confirm_released")):
            self.add_error("confirm_released",
                           _("Ce plan est lancé : confirmez la modification."))
        return data


class OrderEntryForm(ReleasedLinkForm):
    class Meta:
        model = OrderEntry
        fields = ["entry"]


class CountUnblockForm(ReleasedLinkForm):
    class Meta:
        model = CountUnblock
        fields = ["reason"]


class RevisionLinkAdmin(AppWrittenAdmin):
    def get_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        fields = list(super().get_fields(request, obj))
        if not (_released(obj) and self.has_change_permission(request, obj)):
            fields = [f for f in fields if f != "confirm_released"]
        return fields

    def write(self, request: HttpRequest, obj: Any, form: Any) -> None:
        if _released(obj):
            with purging():  # lifts the lock for this save; the revision itself is not written
                obj.save()
        else:
            obj.save()


@admin.register(OrderEntry)
class OrderEntryAdmin(RevisionLinkAdmin):
    form = OrderEntryForm
    readonly_fields = ("revision",)
    list_display = ("revision", "entry", "created_at")
    list_select_related = ("revision__job", "entry__product")
    search_fields = ("revision__job__number", "entry__designation", "entry__article_code")

    def effects(self, obj: Any) -> list[str]:
        return admin_effects.order_entry(obj)


@admin.register(CountUnblock)
class CountUnblockAdmin(RevisionLinkAdmin):
    form = CountUnblockForm
    readonly_fields = ("revision", "user", "at")
    list_display = ("revision", "reason", "user", "at")
    list_select_related = ("revision__job", "user")
    search_fields = ("revision__job__number", "reason")

    def effects(self, obj: Any) -> list[str]:
        return admin_effects.unblock(obj)


@admin.register(DismissedNotice)
class DismissedNoticeAdmin(AppWrittenAdmin):
    readonly_fields = ("user", "at")
    list_display = ("former_code", "revision", "user", "at")
    list_select_related = ("former_code__catalogue_version", "revision__job", "user")
    search_fields = ("former_code__code", "revision__job__number")

    def effects(self, obj: Any) -> list[str]:
        return admin_effects.dismissal(obj)

    def state(self, request: HttpRequest) -> set[str]:
        return admin_effects.notice_places(cast(User, request.user))

    def differences(self, before: set[str], after: set[str]) -> list[str]:
        return admin_effects.notice_changes(before, after)
