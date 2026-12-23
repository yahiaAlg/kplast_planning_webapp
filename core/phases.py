"""Manufacturing phase registry (requirements §7.1): the menu shows registered phases only."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from django_stubs_ext import StrOrPromise

from typing import Iterator
from dataclasses import dataclass


@dataclass(frozen=True)
class Phase:
    code: str
    number: int
    name: StrOrPromise
    app: str
    menu: tuple = ()  # (label, url name)


class PhaseRegistry:
    def __init__(self) -> None:
        self._phases: dict[str, Phase] = {}

    def register(self, phase: Phase) -> None:
        self._phases[phase.code] = phase

    def __iter__(self) -> Iterator[Phase]:
        return iter(sorted(self._phases.values(), key=lambda p: p.number))


PHASES = PhaseRegistry()
