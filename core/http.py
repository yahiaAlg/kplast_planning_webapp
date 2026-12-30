"""Small view helpers."""
from __future__ import annotations

from typing import Any, Callable, Mapping, Sequence
from django.db.models import QuerySet
from django.db.models.fields.files import FieldFile
from django.http import HttpRequest, HttpResponse
from django.http.response import HttpResponseBase
View = Callable[..., HttpResponseBase]
import json
from functools import wraps

from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _

from core.errors import ServiceError
from core.permissions import can
from core.tables import Columns, arrange, filters


def api_login_required(view: View) -> View:
    """JSON 403 instead of a redirect to the sign-in page (§12 error shape)."""
    @wraps(view)
    def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponseBase:
        if not request.user.is_authenticated:
            return JsonResponse({"error": {"code": "E-ROLE", "message": _("Connexion requise."),
                                           "field": ""}}, status=403)
        return view(request, *args, **kwargs)

    return wrapper


def require_capability(capability: str) -> Callable[[View], View]:
    """403 page unless the role allows it (requirements §6)."""
    def decorator(view: View) -> View:
        @wraps(view)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponseBase:
            if not can(request.user, capability):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def redirect_back(request: HttpRequest, fallback: str) -> HttpResponse:
    """Follow `next` only when it stays on this site."""
    target = request.POST.get("next") or request.GET.get("next")
    if target and url_has_allowed_host_and_scheme(
            target, {request.get_host()}, require_https=request.is_secure()):
        return redirect(target)
    return redirect(fallback)


def serve_upload(field_file: FieldFile) -> FileResponse:
    """An uploaded file, for signed-in views (there is no public media URL)."""
    if not field_file:
        raise Http404
    try:
        handle = field_file.open("rb")
    except FileNotFoundError as error:
        raise Http404 from error
    response = FileResponse(handle, filename=(field_file.name or "").rsplit("/", 1)[-1])
    response["X-Content-Type-Options"] = "nosniff"
    return response


PAGE_SIZES = (10, 20, 50, 100)


def paginate(request: HttpRequest, queryset: QuerySet[Any] | Sequence[Any], size: int = 20,
             columns: Columns | None = None) -> dict[str, Any]:
    """page_obj, query (current filters, for page links) and column_filtered. `columns`
    enables sort and per-column filter (`core.tables`). The viewer's rows-per-page choice (the
    `per_page` cookie, set by js/tables.js) replaces `size` when it is one of PAGE_SIZES."""
    chosen = request.COOKIES.get("per_page")
    size = next((n for n in PAGE_SIZES if str(n) == chosen), size)
    query = request.GET.copy()
    query.pop("page", None)
    rows: Any = arrange(queryset, columns, request.GET) if columns else queryset
    return {"page_obj": Paginator(rows, size).get_page(request.GET.get("page")),
            "query": query.urlencode(), "page_sizes": PAGE_SIZES,
            "column_filtered": bool(columns and filters(request.GET, columns))}


def request_data(request: HttpRequest) -> Mapping[str, Any] | None:
    """POST data of an AJAX call, sent as JSON or as a form. None if the JSON is unusable."""
    if request.content_type != "application/json":
        return request.POST
    try:
        data = json.loads(request.body)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def bad_body() -> JsonResponse:
    """Answer to an AJAX body that `request_data` cannot read."""
    error = ServiceError("E-INPUT", _("Corps JSON invalide."), status=400)
    return JsonResponse(error.as_dict(), status=400)
