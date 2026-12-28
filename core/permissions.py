"""Role matrix (requirements §6). View and export are open to every role."""
from __future__ import annotations

from django.contrib.auth.models import AnonymousUser, User

from django.utils.translation import gettext_lazy as _

from core.context import current_user, purge_flag
from core.errors import ServiceError
from core.models import Profile

R = Profile.Role
CAPABILITIES = {
    "edit_reference": {R.ADMIN, R.METHODS},
    "edit_prices": {R.ADMIN, R.PURCHASING},
    "create_jobs": {R.ADMIN, R.METHODS, R.PLANNER},
    "submit_jobs": {R.ADMIN, R.METHODS, R.PLANNER},
    "approve_jobs": {R.ADMIN, R.METHODS},       # also reject and release
    "approve_trial": {R.ADMIN, R.MANAGER},
    "record_execution": {R.ADMIN, R.OPERATOR},
    "run_estimates": {R.ADMIN, R.METHODS, R.PLANNER, R.PURCHASING, R.MANAGER},
    "view": set(R),
    "manage_users": {R.ADMIN},
    "register_material": {R.ADMIN, R.METHODS, R.PLANNER},  # as draft
    "validate_entries": {R.ADMIN, R.METHODS},
    "unblock_count": {R.ADMIN},  # release despite a declared-count mismatch
}


def role_of(user: User | AnonymousUser | None) -> str | None:
    if not (user and user.is_authenticated and user.is_active):
        return None
    if user.is_superuser:
        return R.ADMIN
    profile = getattr(user, "profile", None)
    return profile.role if profile else None


def can(user: User | AnonymousUser | None, capability: str) -> bool:
    return role_of(user) in CAPABILITIES[capability]


def is_admin(user: User | AnonymousUser | None) -> bool:
    return role_of(user) == R.ADMIN


def admin_acting() -> bool:
    """For model and signal guards, which receive no request."""
    return purge_flag.get() or is_admin(current_user())


def require(user: User | AnonymousUser | None, capability: str) -> None:
    if not can(user, capability):
        raise ServiceError("E-ROLE", _("Votre rôle ne permet pas cette action."), status=403)
