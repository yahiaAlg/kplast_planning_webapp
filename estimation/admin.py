"""Rates, prices, machines and profiles. Estimate figures are calculated, so read-only."""
from __future__ import annotations

from typing import Any
from django.http import HttpRequest
from django.contrib import admin

from core.admin_base import RoleAdmin, RoleInline
from estimation.forms import (ConsumptionRateForm, MachineForm, MachineProfileForm,
                              UnitPriceForm)
from estimation.models import (ConsumptionRate, Estimate, EstimateLine, Machine,
                               MachineProfile, UnitPrice)


@admin.register(ConsumptionRate)
class ConsumptionRateAdmin(RoleAdmin):
    edit_capability = "edit_reference"
    form = ConsumptionRateForm
    list_display = ("material", "basis", "value", "can_format", "effective_from", "status",
                    "version")
    list_filter = ("status", "material")
    list_select_related = ("can_format",)


@admin.register(UnitPrice)
class UnitPriceAdmin(RoleAdmin):
    edit_capability = "edit_prices"
    form = UnitPriceForm
    list_display = ("material", "diameter", "amount", "currency", "unit", "effective_from",
                    "status", "version")
    list_filter = ("status", "material")


@admin.register(Machine)
class MachineAdmin(RoleAdmin):
    edit_capability = "edit_reference"
    form = MachineForm
    list_display = ("name", "kind", "operation", "status", "version")
    list_filter = ("status", "kind")
    search_fields = ("name",)


@admin.register(MachineProfile)
class MachineProfileAdmin(RoleAdmin):
    edit_capability = "edit_reference"
    form = MachineProfileForm
    list_display = ("machine", "name", "origin", "is_default", "status", "version")
    list_filter = ("status", "origin", "machine")
    list_select_related = ("machine",)

    def get_form(self, request: HttpRequest, obj: Any = None, change: bool = False, **kwargs: Any) -> Any:
        form = super().get_form(request, obj, change, **kwargs)
        if obj and "machine" in form.base_fields:  # a profile stays with its machine
            form.base_fields["machine"].disabled = True
        return form


class EstimateLineInline(RoleInline):
    model = EstimateLine

    def has_add_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    fields = ("month", "can_format", "part", "material", "quantity", "unit", "sheets", "price",
              "cost")


@admin.register(Estimate)
class EstimateAdmin(RoleAdmin):
    can_add = False
    list_display = ("name", "period_start", "period_end", "is_partial", "created_by",
                    "created_at")
    list_filter = ("is_partial",)
    list_select_related = ("created_by",)
    search_fields = ("name",)
    inlines = (EstimateLineInline,)

    def get_readonly_fields(self, request: HttpRequest, obj: object = None) -> list[str]:
        return [f.name for f in Estimate._meta.fields if f.name not in ("id", "name")]
