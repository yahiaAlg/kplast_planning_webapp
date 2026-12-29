"""Period estimates, rates, prices, machines and speed profiles.

A successful POST redirects. A refused one shows the page again with the status of
requirements §12. Rates, machines and profiles need `edit_reference`, unit prices
`edit_prices`, estimates `run_estimates`; every role reads and exports (§6).

Templates to write later:
  estimation/estimate_list.html    page_obj (item.total = priced subtotal), query, can_run
  estimation/estimate_form.html    form, formset (prefix "demand")
  estimation/estimate_detail.html  object, demand, lines, total, chart (json_script; stacked
                                   bar of cost by material)
  estimation/rate_list.html, price_list.html, machine_list.html   page_obj, query, can_edit
  estimation/machine_detail.html   object, profiles, can_edit
  estimation/form.html             form, object, title
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Callable, Iterable, cast
from django.template.defaultfilters import floatformat
from django.utils import timezone
from django.contrib.auth.models import User
from django.forms import BaseModelForm
from estimation.forms import BaseDemandFormSet
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from django_stubs_ext import StrOrPromise
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_http_methods

from core.errors import ServiceError
from core.tables import Columns, Shown
from core.http import paginate, require_capability
from core.permissions import can
from estimation import reports
from estimation.forms import (ConsumptionRateForm, DemandFormSet, EstimateForm, MachineForm,
                              MachineProfileForm, UnitPriceForm)
from estimation.models import (ConsumptionRate, Estimate, Machine, MachineProfile, Material,
                               UnitPrice)
from refdata.models import CuttingProduct
from estimation.services import priced_total, run_estimate

view_access = require_capability("view")
reference_access = require_capability("edit_reference")
price_access = require_capability("edit_prices")
run_access = require_capability("run_estimates")
get_or_post = require_http_methods(["GET", "POST"])


def _list(request: HttpRequest, template: str, queryset: QuerySet[Any], capability: str,
          columns: Columns) -> HttpResponse:
    return render(request, f"estimation/{template}.html",
                  {"can_edit": can(request.user, capability),
                   **paginate(request, queryset, columns=columns)})


def _cost(estimate: Any) -> Shown:
    text = "—" if estimate.total is None else floatformat(estimate.total, "2g")
    return Shown(estimate.total, f"{text} (partiel)" if estimate.is_partial else text)


def _diameter(row: Any) -> str:
    return f" Ø{row.diameter.normalize():f}" if row.diameter else ""


ESTIMATE_COLUMNS: Columns = {
    "name": lambda o: o.name,
    "period": lambda o: Shown(o.period_start, f"{o.period_start:%m/%Y} à {o.period_end:%m/%Y}"),
    "cost": _cost,
    "author": lambda o: f"{o.created_by}, {timezone.localtime(o.created_at):%d/%m/%Y}"}
MACHINE_COLUMNS: Columns = {
    "name": lambda o: o.name, "kind": lambda o: str(o.get_kind_display()),
    "operation": lambda o: str(o.operation), "status": lambda o: str(o.get_status_display())}
_REFERENCE_COLUMNS: Columns = {
    "source": lambda o: o.source, "date": lambda o: o.effective_from,
    "version": lambda o: o.version, "status": lambda o: str(o.get_status_display())}
PRICE_COLUMNS: Columns = {
    **_REFERENCE_COLUMNS,
    "material": lambda o: f"{o.get_material_display()}{_diameter(o)}",
    "price": lambda o: Shown(o.amount, f"{floatformat(o.amount, '2g')} {o.currency}/{o.get_unit_display()}")}
RATE_COLUMNS: Columns = {
    **_REFERENCE_COLUMNS,
    "material": lambda o: str(o.get_material_display()),
    "value": lambda o: Shown(o.value, f"{o.value.normalize():f} {o.get_basis_display()}"),
    "scope": lambda o: f"{o.can_format or 'Tous formats'}{_diameter(o)} {o.get_part_kind_display()}"}


def _edit(request: HttpRequest, form_class: type[BaseModelForm[Any]], title: StrOrPromise, done: Callable[[Any], HttpResponse], instance: Any = None, initial: dict[str, Any] | None = None, fixed: Iterable[str] = ()) -> HttpResponse:
    """Form page with PRG; `done(obj)` builds the redirect, `fixed` fields are read-only."""
    form = form_class(request.POST if request.method == "POST" else None, instance=instance,
                      initial=initial)
    for name in fixed:
        form.fields[name].disabled = True
    status = 200
    if request.method == "POST":
        if form.is_valid():
            obj = form.save()
            messages.success(request, _("Enregistré."))
            return done(obj)
        status = 400
    return render(request, "estimation/form.html",
                  {"form": form, "object": instance, "title": title}, status=status)


def _to(name: str) -> Callable[[Any], HttpResponse]:
    return lambda obj: redirect(f"estimation:{name}")


def _to_machine(pk: int) -> HttpResponse:
    return redirect("estimation:machine_detail", pk)


# --- Estimates ----------------------------------------------------------------

@login_required
@view_access
@require_GET
def estimate_list(request: HttpRequest) -> HttpResponse:
    estimates = (Estimate.objects.select_related("created_by")
                 .annotate(total=Sum("lines__cost")).order_by("-created_at", "-pk"))
    return render(request, "estimation/estimate_list.html",
                  {"can_run": can(request.user, "run_estimates"),
                   **paginate(request, estimates, columns=ESTIMATE_COLUMNS)})


@login_required
@run_access
@get_or_post
def estimate_create(request: HttpRequest) -> HttpResponse:
    data = request.POST if request.method == "POST" else None
    form, formset = EstimateForm(data), DemandFormSet(data, prefix="demand")
    status = 200
    if data is not None:
        status = 400
        if all([form.is_valid(), formset.is_valid()]):  # a list: show both sets of errors
            try:
                estimate = run_estimate(cast(User, request.user), **form.inputs(), demand=cast(BaseDemandFormSet, formset).rows())
            except ServiceError as error:
                form.add_service_error(error)
                status = error.status
            else:
                messages.success(request, _("Estimation calculée."))
                return redirect("estimation:estimate_detail", estimate.pk)
    return render(request, "estimation/estimate_form.html",
                  {"form": form, "formset": formset}, status=status)


@login_required
@view_access
@require_GET
def estimate_detail(request: HttpRequest, pk: int) -> HttpResponse:
    estimate = get_object_or_404(Estimate.objects.select_related("created_by"), pk=pk)
    lines = reports.lines_of(estimate)
    materials, parts = dict(Material.choices), dict(CuttingProduct.Role.choices)
    warnings = [{**w, "label": materials.get(w.get("material"), "")} for w in estimate.warnings]
    resources = [{**r, "part_label": parts.get(r["part"], ""), "pct": Decimal(r["load"]) * 100,
                  "over": Decimal(r["load"]) > 1} for r in estimate.resources]
    return render(request, "estimation/estimate_detail.html", {
        "warnings": warnings, "resources": resources,
        "object": estimate, "lines": lines, "demand": reports.demand_rows(estimate),
        "total": priced_total(estimate), "chart": reports.cost_chart(lines)})


# --- Consumption rates and unit prices ----------------------------------------

@login_required
@view_access
@require_GET
def rate_list(request: HttpRequest) -> HttpResponse:
    rates = ConsumptionRate.objects.select_related("can_format").order_by(
        "material", "-effective_from", "-version", "pk")
    return _list(request, "rate_list", rates, "edit_reference", RATE_COLUMNS)


@login_required
@reference_access
@get_or_post
def rate_create(request: HttpRequest) -> HttpResponse:
    return _edit(request, ConsumptionRateForm, _("Nouveau taux"), _to("rate_list"))


@login_required
@reference_access
@get_or_post
def rate_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _edit(request, ConsumptionRateForm, _("Taux de consommation"), _to("rate_list"),
                 instance=get_object_or_404(ConsumptionRate, pk=pk))


@login_required
@view_access
@require_GET
def price_list(request: HttpRequest) -> HttpResponse:
    prices = UnitPrice.objects.order_by("material", "-effective_from", "-version", "pk")
    return _list(request, "price_list", prices, "edit_prices", PRICE_COLUMNS)


@login_required
@price_access
@get_or_post
def price_create(request: HttpRequest) -> HttpResponse:
    return _edit(request, UnitPriceForm, _("Nouveau prix"), _to("price_list"))


@login_required
@price_access
@get_or_post
def price_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _edit(request, UnitPriceForm, _("Prix unitaire"), _to("price_list"),
                 instance=get_object_or_404(UnitPrice, pk=pk))


# --- Machines and speed profiles ----------------------------------------------

@login_required
@view_access
@require_GET
def machine_list(request: HttpRequest) -> HttpResponse:
    return _list(request, "machine_list", Machine.objects.order_by("name"), "edit_reference",
                 MACHINE_COLUMNS)


@login_required
@reference_access
@get_or_post
def machine_create(request: HttpRequest) -> HttpResponse:
    return _edit(request, MachineForm, _("Nouvelle machine"), lambda m: _to_machine(m.pk))


@login_required
@view_access
@require_GET
def machine_detail(request: HttpRequest, pk: int) -> HttpResponse:
    machine = get_object_or_404(Machine, pk=pk)
    return render(request, "estimation/machine_detail.html", {
        "object": machine, "profiles": machine.profiles.order_by("name", "-version"),
        "can_edit": can(request.user, "edit_reference")})


@login_required
@reference_access
@get_or_post
def machine_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _edit(request, MachineForm, _("Machine"), lambda m: _to_machine(m.pk),
                 instance=get_object_or_404(Machine, pk=pk))


@login_required
@reference_access
@get_or_post
def profile_create(request: HttpRequest, machine_pk: int) -> HttpResponse:
    machine = get_object_or_404(Machine, pk=machine_pk)
    return _edit(request, MachineProfileForm, _("Nouveau profil"),
                 lambda p: _to_machine(p.machine_id), initial={"machine": machine.pk},
                 fixed=("machine",))


@login_required
@reference_access
@get_or_post
def profile_edit(request: HttpRequest, pk: int) -> HttpResponse:
    return _edit(request, MachineProfileForm, _("Profil machine"),
                 lambda p: _to_machine(p.machine_id),
                 instance=get_object_or_404(MachineProfile, pk=pk), fixed=("machine",))
