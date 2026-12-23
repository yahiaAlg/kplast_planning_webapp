"""Estimate print page and CSV (audit-logged). There is no PDF library.

Template to write later (standalone, @media print):
  estimation/estimate_print.html   object, company, demand, lines, total
"""
from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from core.exports import csv_response, log_export
from core.http import require_capability
from core.models import CompanyInformation
from estimation import reports
from estimation.models import Estimate
from estimation.services import priced_total

view_access = require_capability("view")


@login_required
@view_access
@require_GET
def estimate_print(request: HttpRequest, pk: int) -> HttpResponse:
    estimate = get_object_or_404(Estimate.objects.select_related("created_by"), pk=pk)
    log_export(request, "estimate_print", estimate)
    return render(request, "estimation/estimate_print.html", {
        "object": estimate, "company": CompanyInformation.load(),
        "demand": reports.demand_rows(estimate), "lines": reports.lines_of(estimate),
        "total": priced_total(estimate)})


@login_required
@view_access
@require_GET
def estimate_csv(request: HttpRequest, pk: int) -> HttpResponse:
    estimate = get_object_or_404(Estimate, pk=pk)
    log_export(request, "estimate_csv", estimate)
    return csv_response(f"estimate-{estimate.pk}.csv", *reports.csv_table(estimate))
