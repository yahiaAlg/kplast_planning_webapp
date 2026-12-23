from __future__ import annotations

from typing import Callable
from django.http import HttpRequest
from django.http.response import HttpResponseBase
from core.context import acting_as


def current_user_middleware(get_response: Callable[[HttpRequest], HttpResponseBase]) -> Callable[[HttpRequest], HttpResponseBase]:
    def middleware(request: HttpRequest) -> HttpResponseBase:
        with acting_as(request.user):
            return get_response(request)

    return middleware
