"""Acting user for signals, which receive no request."""
from __future__ import annotations

from django.contrib.auth.models import AnonymousUser, User
from typing import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_actor: ContextVar[User | AnonymousUser | None] = ContextVar("actor", default=None)


purge_flag: ContextVar[bool] = ContextVar("purge", default=False)  # core.records.purging()


def current_user() -> User | None:
    user = _actor.get()
    return user if user is not None and user.is_authenticated else None


@contextmanager
def acting_as(user: User | AnonymousUser | None) -> Iterator[None]:
    token = _actor.set(user)
    try:
        yield
    finally:
        _actor.reset(token)
journal_unlocked: ContextVar[bool] = ContextVar("journal_unlocked", default=False)  # core.unlock
