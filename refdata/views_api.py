"""JSON: POST psf/generate/ and psf/parse/ (requirements §12)."""
from __future__ import annotations

from typing import Any, Mapping
from django.http import HttpRequest, JsonResponse
from engine import psf
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from core.errors import ServiceError
from core.http import api_login_required, bad_body, request_data
from core.permissions import require
from engine import psf
from engine.types import EngineError
from refdata import lists
from refdata.forms import PsfGenerateForm, PsfParseForm
from refdata.specs import product_code, published_catalogue, register_warnings, sheet_code


def _targets(data: Mapping[str, Any]) -> tuple[psf.SheetCode | None, psf.ProductCode | None, list[dict[str, str]]]:
    sheet, product = data.get("sheet"), data.get("product")
    return (sheet_code(sheet) if sheet else None,
            product_code(product) if product else None,
            register_warnings([product] if product else [], [sheet] if sheet else []))


def _payload(version: int | None, parsed: psf.ParsedCode | None, warnings: list[dict[str, str]]) -> JsonResponse:
    return JsonResponse({
        "catalogue_version": version,
        "code": parsed.code if parsed else None,
        "valid": bool(parsed and parsed.valid),
        "designation": parsed.designation if parsed else "",
        "segments": [vars(s) for s in parsed.segments] if parsed else [],
        "warnings": warnings})


@api_login_required
@require_POST
def psf_generate(request: HttpRequest) -> JsonResponse:
    data = request_data(request)
    if data is None:
        return bad_body()
    try:
        require(request.user, "view")
        version, catalogue = published_catalogue()
        if catalogue is None:  # nothing to code against (BR-03)
            return _payload(None, None, [{"code": "W-NOCODE", "severity": "warning"}])
        form = PsfGenerateForm(data, catalogue=catalogue)
        if not form.is_valid():
            return JsonResponse(form.error_payload(), status=400)
        values = form.cleaned_data
        sheet, product, warnings = _targets(values)
        try:
            parsed, code_warnings = psf.generate(
                catalogue, sheet=sheet, product=product,
                **{k: values[k] for k in ("dimension", "nature", "ref_type", "cut",
                                          "execution")})
        except EngineError as error:
            raise ServiceError.from_engine(error) from error
    except ServiceError as error:
        return JsonResponse(error.as_dict(), status=error.status)
    return _payload(version, parsed, code_warnings + warnings)


@api_login_required
@require_POST
def psf_parse(request: HttpRequest) -> JsonResponse:
    """A failing code is a 200 with the invalid segments: it is never repaired."""
    data = request_data(request)
    if data is None:
        return bad_body()
    try:
        require(request.user, "view")
    except ServiceError as error:
        return JsonResponse(error.as_dict(), status=error.status)
    form = PsfParseForm(data)
    if not form.is_valid():
        return JsonResponse(form.error_payload(), status=400)
    version, catalogue = published_catalogue()
    sheet, product, warnings = _targets(form.cleaned_data)
    parsed = psf.parse(form.cleaned_data["code"], catalogue or psf.Catalogue({}, {}, lists.psf_natures()),
                       sheet, product)
    return _payload(version, parsed, warnings)
