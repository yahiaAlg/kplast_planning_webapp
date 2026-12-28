from __future__ import annotations

from typing import Any
from django.http import HttpRequest
from core.models import Profile
from core.permissions import can, is_admin, role_of
from core.phases import PHASES


def navigation(request: HttpRequest) -> dict[str, Any]:
    """`theme` sets data-theme on <html>; "system" leaves the attribute off (DS §2)."""
    user = getattr(request, "user", None)
    profile = getattr(user, "profile", None) if user and user.is_authenticated else None
    return {"phases": PHASES, "theme": profile.theme if profile else "system",
            "is_admin": is_admin(user),
            # which menu entries this role gets (FS §13)
            "nav_create": can(user, "create_jobs"),
            "nav_reference": can(user, "edit_reference"),
            "nav_purchasing": role_of(user) == Profile.Role.PURCHASING,
            "display_mode": profile.effective_display_mode if profile else "technical"}
