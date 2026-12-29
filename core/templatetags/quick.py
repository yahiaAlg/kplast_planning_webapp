from typing import Any

from django import forms, template
from django.urls import reverse

from core.permissions import can
from core.quick import REGISTRY

register = template.Library()


@register.simple_tag(takes_context=True)
def quick_for(context: Any, bound: Any) -> dict[str, Any] | None:
    """The + and gear of a select. Forms opt in: model forms do, others set `quick`."""
    request = context.get("request")
    form = getattr(bound, "form", None)
    if not request or form is None:
        return None
    if not getattr(form, "quick", isinstance(form, forms.ModelForm)):
        return None
    field = bound.field
    if field.disabled:
        return None
    pinned = False
    if key := getattr(field, "list_key", None):
        key = f"list:{key}"
    elif isinstance(field, forms.ModelChoiceField):
        assert field.queryset is not None
        key = field.queryset.model._meta.label_lower
        pinned = isinstance(field, forms.ModelMultipleChoiceField) and hasattr(
            field, "quick_pins")
    spec = REGISTRY.get(key or "")
    if spec is None or not can(request.user, "view"):
        return None
    add = (spec.form is not None and not pinned and not getattr(form, "quick_gear_only", False)
           and can(request.user, spec.capability) and spec.allowed(request.user))
    return {"title": spec.title, "page": spec.page(),
            "add": reverse("core:quick_add", args=[key]) if add else "",
            "create": spec.create() if add and spec.create else ""}
