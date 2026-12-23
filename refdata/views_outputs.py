"""Catalogue, PSF list and register exports (audit-logged). The CSV catalogues take the
same GET filters as their list pages. refdata/register_print.html gets `items`, `company`."""
from __future__ import annotations

from typing import Any
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from refdata.resources import _TableResource
from refdata.models import CatalogueVersion, CuttingProduct, LayoutTemplate, RegisterItem, Sheet, SourceDocument
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from core.exports import csv_response, log_export
from core.http import require_capability
from core.models import CompanyInformation
from refdata.forms import CatalogueFilterForm
from refdata.models import CuttingProduct, RegisterItem, Sheet
from refdata.resources import CuttingProductResource, RegisterItemResource, SheetResource
from refdata.specs import browse_codes, published_catalogue

view_access = require_capability("view")

def _export(request: HttpRequest, filename: str, resource: _TableResource, queryset: QuerySet[Any]) -> HttpResponse:
    log_export(request, filename.removesuffix(".csv"), resource._meta.model())
    return csv_response(filename, *resource.table(queryset))


@login_required
@view_access
@require_GET
def sheet_csv(request: HttpRequest) -> HttpResponse:
    sheets = CatalogueFilterForm(request.GET or None).apply(
        Sheet.objects.select_related("dimension_code"))
    return _export(request, "sheets.csv", SheetResource(), sheets)


@login_required
@view_access
@require_GET
def product_csv(request: HttpRequest) -> HttpResponse:
    products = CatalogueFilterForm(request.GET or None).apply(
        CuttingProduct.objects.select_related("cut_reference"))
    return _export(request, "products.csv", CuttingProductResource(), products)


@login_required
@view_access
@require_GET
def psf_csv(request: HttpRequest) -> HttpResponse:
    _version, catalogue = published_catalogue()
    header = [_("Feuille"), _("Produit"), _("Code PSF"), _("Désignation"), _("Avertissement")]
    rows = [[r["sheet"], r["product"], r["code"], r["designation"], r["warning"]]
            for r in browse_codes(catalogue)]
    log_export(request, "psf", Sheet())  # computed rows, not a model table
    return csv_response("psf.csv", header, rows)


def _register() -> QuerySet[RegisterItem]:
    return RegisterItem.objects.prefetch_related("sheets", "products")


@login_required
@view_access
@require_GET
def register_csv(request: HttpRequest) -> HttpResponse:
    return _export(request, "register.csv", RegisterItemResource(), _register())


@login_required
@view_access
@require_GET
def register_print(request: HttpRequest) -> HttpResponse:
    log_export(request, "register_print", RegisterItem())
    return render(request, "refdata/register_print.html", {"items": _register(), "company": CompanyInformation.load()})
