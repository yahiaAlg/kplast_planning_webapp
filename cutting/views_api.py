"""JSON: stateless calculation, POST calc/preview/ and calc/compare/ (requirements §12), the
live code check, POST psf/check/ (FS §5.7), and, while typing (update 3.5), the entries
proposed, POST psf/suggest/, and the article search, GET materials/search/. Nothing is saved.
Errors: 400 input, 403 role, 422 geometry."""
from __future__ import annotations

from typing import Any, Callable, cast
from django.contrib.auth.models import User
from django.http import HttpRequest, JsonResponse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from core.errors import ServiceError
from core.http import api_login_required, bad_body, request_data
from core.permissions import can, require
from cutting import codecheck, entries, smart
from cutting.display import is_simple
from cutting.forms import CompareForm, PreviewForm
from cutting.planning import compare_layouts, preview
from cutting.wizard import DimensionsForm, MaterialForm, TypedForm
from engine import match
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
    """Body: the fields of wizard step 2 with `material` (article id), or those of the direct
    entry. An incomplete or invalid set is 400 and names the field. On a single exact match
    `fill` holds the soudure values; on a new codification `searched` says what was looked
    for."""
    data = request_data(request)
    if data is None:
        return bad_body()
    try:
        require(request.user, "view")
        simple = is_simple(request.user)
        direct = "material" not in data and "thickness" in data
        form: DimensionsForm
        if direct:
            form = TypedForm(data, simple=simple)
        else:
            chosen = MaterialForm(data)
            if not chosen.is_valid():
                return JsonResponse(chosen.error_payload(), status=400)
            form = DimensionsForm(data, material=chosen.cleaned_data["material"], simple=simple)
        if not form.is_valid():  # includes what the check itself refuses
            return JsonResponse(form.error_payload(), status=400)
        typed, result, single = entries.live_check(form.dimensioning, direct)
        entry = PsfEntry.objects.select_related("sheet", "product").filter(
            pk=cast(int, result.entry)).first() if result.entry else None
        report = codecheck.report(form.dimensioning, result, entry, simple)
        if entry and single and form.dimensioning.part == "body":
            report["fill"] = smart.soudure(entry)
        if result.kind == match.NEW:
            report["searched"] = smart.summary(smart.per_can(typed) if simple else typed, simple)
            report["can_create"] = can(cast(User, request.user), "create_jobs")
        return JsonResponse(report)
    except ServiceError as error:
        return JsonResponse(error.as_dict(), status=error.status)


@api_login_required
@require_POST
def psf_suggest(request: HttpRequest) -> JsonResponse:
    """Body: `field` (the box being typed in), the other boxes as they are, and `material`
    except in the direct entry. Incomplete input is expected."""
    data = request_data(request)
    if data is None:
        return bad_body()
    try:
        require(request.user, "create_jobs")
        field = str(data.get("field") or "")
        if field not in match.SUGGESTED:
            raise ServiceError("E-INPUT", _("Champ inconnu."), "field", 400)
        article = None
        if "material" in data:
            chosen = MaterialForm(data)
            if not chosen.is_valid():
                return JsonResponse(chosen.error_payload(), status=400)
            article = chosen.cleaned_data["material"]
        return JsonResponse(smart.suggestions(data, article, field, is_simple(request.user)))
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
