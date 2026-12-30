"""JSON: stateless calculation, POST calc/preview/ and calc/compare/ (requirements §12), the
live code check, POST psf/check/ (FS §5.7), and the article search while typing,
GET materials/search/ (update 3.5). Nothing is saved.
Errors: 400 input, 403 role, 422 geometry."""
from __future__ import annotations

from typing import Any, Callable, cast
from django.contrib.auth.models import User
from django.http import HttpRequest, JsonResponse
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from core.errors import ServiceError
from core.http import api_login_required, bad_body, request_data
from core.permissions import require
from cutting import codecheck, entries, smart
from cutting.display import is_simple
from cutting.forms import CompareForm, PreviewForm
from cutting.planning import compare_layouts, preview
from cutting.wizard import DimensionsForm, MaterialForm
from refdata.forms import MaterialFilterForm
from refdata.models import PsfEntry


def _calculate(request: HttpRequest, form_class: type[CompareForm], calculation: Callable[..., dict[str, Any]]) -> JsonResponse:
    data = request_data(request)
    if data is None:
        return bad_body()
    try:
        require(request.user, "view")
        form = form_class(data)
        if not form.is_valid():
            return JsonResponse(form.error_payload(), status=400)
        return JsonResponse(calculation(**form.inputs()))
    except ServiceError as error:
        return JsonResponse(error.as_dict(), status=error.status)


@api_login_required
@require_POST
def calc_preview(request: HttpRequest) -> JsonResponse:
    return _calculate(request, PreviewForm, preview)


@api_login_required
@require_POST
def calc_compare(request: HttpRequest) -> JsonResponse:
    return _calculate(request, CompareForm, compare_layouts)


@api_login_required
@require_POST
def psf_check(request: HttpRequest) -> JsonResponse:
    """Body: `material` (article id) and the fields of wizard step 2. An incomplete or invalid
    set is 400 and names the field."""
    data = request_data(request)
    if data is None:
        return bad_body()
    try:
        require(request.user, "view")
        chosen = MaterialForm(data)
        if not chosen.is_valid():
            return JsonResponse(chosen.error_payload(), status=400)
        simple = is_simple(request.user)
        form = DimensionsForm(data, material=chosen.cleaned_data["material"], simple=simple)
        if not form.is_valid():  # includes what the check itself refuses
            return JsonResponse(form.error_payload(), status=400)
        result = entries.check_code(form.dimensioning)
        entry = PsfEntry.objects.select_related("sheet", "product").filter(
            pk=cast(int, result.entry)).first() if result.entry else None
        return JsonResponse(codecheck.report(form.dimensioning, result, entry, simple))
    except ServiceError as error:
        return JsonResponse(error.as_dict(), status=error.status)


@api_login_required
@require_GET
def material_search(request: HttpRequest) -> JsonResponse:
    """Query: the filters of wizard step 1, all optional. 400 names an unreadable one."""
    try:
        require(request.user, "create_jobs")
    except ServiceError as error:
        return JsonResponse(error.as_dict(), status=error.status)
    form = MaterialFilterForm(request.GET)
    if not form.is_valid():
        return JsonResponse(form.error_payload(), status=400)
    return JsonResponse(smart.materials(cast(User, request.user), form.cleaned_data))
