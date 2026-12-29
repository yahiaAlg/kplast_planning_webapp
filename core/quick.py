"""Quick-add popup and "manage this list" link beside a select (update 3.4). Each app registers
its records here, so `core` imports no other module. Keys: model label, or `list:<name>`."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class Quick:
    title: Any
    page: Callable[[], str]                     # the list, opened by the gear
    capability: str = "edit_reference"          # needed to add
    create: Callable[[], str] | None = None     # full form page, followed without JavaScript
    form: Callable[[Any, Any, Any], Any] | None = None   # (data, files, user); None: no popup
    save: Callable[[Any, Any], Any] | None = None        # (form, user) -> record, or None
    allowed: Callable[[Any], bool] = lambda user: True
    value: Callable[[Any], str] = lambda obj: str(obj.pk)
    attrs: Callable[[Any], dict[str, str]] = lambda obj: {}


REGISTRY: dict[str, Quick] = {}


def register(key: str, spec: Quick) -> None:
    REGISTRY[key] = spec
