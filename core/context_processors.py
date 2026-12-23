from __future__ import annotations

from typing import Any
from django.http import HttpRequest
from core.permissions import is_admin
from core.phases import PHASES


def navigation(request: HttpRequest) -> dict[str, Any]:
    """`theme` sets data-theme on <html>; "system" leaves the attribute off (DS §2)."""
    user = getattr(request, "user", None)
    profile = getattr(user, "profile", None) if user and user.is_authenticated else None
    return {"phases": PHASES, "theme": profile.theme if profile else "system",
            "is_admin": is_admin(user)}
