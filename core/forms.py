"""Shared form helpers, sign-in, theme and company information.
Users and roles are maintained in the admin."""
from __future__ import annotations

from typing import TYPE_CHECKING

from typing import Any
from django.db.models import QuerySet
from core.errors import ServiceError
from core.models import AuditLog
from decimal import Decimal

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.utils.translation import gettext_lazy as _

from core.models import CompanyInformation, Profile


if TYPE_CHECKING:
    _FormBase = forms.BaseForm
else:
    _FormBase = object


class BootstrapMixin(_FormBase):
    """Bootstrap 5 classes, date inputs, `mm` unit hints and service errors."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if type(widget) is forms.DateInput:
                widget.input_type = "date"
                widget.format = "%Y-%m-%d"
            if isinstance(field, forms.DecimalField) and field.decimal_places == 3:
                widget.attrs.setdefault("data-unit", "mm")
            if isinstance(widget, forms.CheckboxInput):
                css = "form-check-input"
            elif isinstance(widget, forms.Select):
                css = "form-select"
            else:
                css = "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css}".strip()

    def full_clean(self) -> None:
        super().full_clean()
        for name in self.errors:
            if name in self.fields:
                attrs = self.fields[name].widget.attrs
                attrs["class"] = f"{attrs.get('class', '')} is-invalid".strip()

    def add_service_error(self, error: ServiceError) -> None:
        """Show a ServiceError under its field (`sheet_id` matches `sheet`), else above."""
        names = (error.field, error.field.removesuffix("_id"))
        self.add_error(next((n for n in names if n in self.fields), None), str(error.message))

    def error_payload(self) -> dict[str, dict[str, str]]:
        """First error in the §12 JSON shape (status 400)."""
        field, errors = next(iter(self.errors.items()))
        return {"error": {"code": "E-INPUT", "message": str(errors[0]),
                          "field": "" if field == "__all__" else field}}


class LoginForm(BootstrapMixin, AuthenticationForm):
    pass


class ThemeForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["theme"]


class CompanyInformationForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = CompanyInformation
        exclude = ["updated_at"]
        widgets = {"address": forms.Textarea(attrs={"rows": 3})}

    def _percentage(self, name: str) -> Decimal:
        value = self.cleaned_data[name]
        if not Decimal(0) <= value <= 100:
            raise forms.ValidationError(_("Le taux doit être compris entre 0 et 100."))
        return value

    def clean_vat_rate(self) -> Decimal:
        return self._percentage("vat_rate")

    def clean_vat_reduced_rate(self) -> Decimal:
        return self._percentage("vat_reduced_rate")

    def clean_share_capital(self) -> Decimal | None:
        value = self.cleaned_data["share_capital"]
        if value is not None and value < 0:
            raise forms.ValidationError(_("Le capital ne peut pas être négatif."))
        return value


class AuditFilterForm(BootstrapMixin, forms.Form):
    entity = forms.CharField(label=_("Entité"), required=False, max_length=100)
    entity_id = forms.CharField(label=_("Identifiant"), required=False, max_length=40)
    action = forms.CharField(label=_("Action"), required=False, max_length=40)
    date_from = forms.DateField(label=_("Du"), required=False)
    date_to = forms.DateField(label=_("Au"), required=False)

    LOOKUPS = {"entity": "entity__icontains", "entity_id": "entity_id", "action": "action",
               "date_from": "at__date__gte", "date_to": "at__date__lte"}

    def apply(self, queryset: QuerySet[AuditLog]) -> QuerySet[AuditLog]:
        if not self.is_valid():
            return queryset
        return queryset.filter(**{self.LOOKUPS[name]: value
                                  for name, value in self.cleaned_data.items() if value})
