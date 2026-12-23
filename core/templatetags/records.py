from __future__ import annotations

from typing import Any

from django import template
from django.db.models import Model

from core import records
from core.permissions import is_admin

register = template.Library()

# Lists whose rows have no edit link of their own.
EDIT_PAGES = {
    "refdata.sheet": "refdata:sheet_edit", "refdata.cuttingproduct": "refdata:product_edit",
    "refdata.canformat": "refdata:format_edit", "refdata.sourcedocument": "refdata:drawing_edit",
    "estimation.machine": "estimation:machine_edit", "cutting.cuttingjob": "cutting:job_edit",
}


@register.inclusion_tag("core/_record_actions.html", takes_context=True)
def record_actions(context: Any, obj: Any, edit: bool = False) -> dict[str, Any]:
    """Delete and approve buttons, for the administrator only."""
    request = context.get("request")
    if not (request and is_admin(request.user) and isinstance(obj, Model)
            and obj.pk and records.label(obj) in records.RECORDS):
        return {}
    edit_page = EDIT_PAGES.get(records.label(obj)) if edit else None
    if records.label(obj) == "cutting.cuttingjob" and getattr(obj, "status", "") not in (
            "draft", "calculated", "submitted", "cancelled"):
        edit_page = None  # an approved plan is revised from its page, never edited
    return {"label": records.label(obj), "pk": obj.pk, "name": str(obj), "edit_page": edit_page,
            "approval": records.approval_label(obj),
            "csrf_token": context.get("csrf_token"), "next": request.get_full_path()}
