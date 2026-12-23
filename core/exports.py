"""CSV exports: French spreadsheet layout (UTF-8 with BOM, ";" and decimal comma)."""
from __future__ import annotations

from typing import Any, Iterable
from django.db.models import Model
from django.http import HttpRequest
import csv
from decimal import Decimal

from django.http import HttpResponse

from core.audit import log_action

FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return f"{value:f}".replace(".", ",")
    value = str(value)
    return f"'{value}" if value.startswith(FORMULA_STARTS) else value  # no spreadsheet formulas


def csv_response(filename: str, header: Iterable[object], rows: Iterable[Iterable[object]]) -> HttpResponse:
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")
    writer.writerow([_cell(v) for v in header])
    writer.writerows([_cell(v) for v in row] for row in rows)
    return response


def log_export(request: HttpRequest, kind: str, instance: Model) -> None:
    """`instance` is an unsaved model object for a whole-list export."""
    log_action(f"export_{kind}", instance, user=request.user)  # type: ignore[arg-type]  # signed-in views only
