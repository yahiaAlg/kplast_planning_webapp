"""Fixed-point arithmetic helpers (C-3)."""
from __future__ import annotations

from typing import Callable, ParamSpec, TypeVar
_P = ParamSpec("_P")
_R = TypeVar("_R")
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Context, Decimal, localcontext
from functools import wraps

PRECISION = 28
EPS = Decimal("0.001")
ZERO = Decimal(0)
TWO = Decimal(2)
SQRT3 = Decimal("1.732050807568877293527446342")
PI = Decimal("3.141592653589793238462643383")


def precise(func: Callable[_P, _R]) -> Callable[_P, _R]:
    """Run in a private context so callers cannot change the results."""
    @wraps(func)
    def wrapper(*args: _P.args, **kwargs: _P.kwargs) -> _R:
        with localcontext(Context(prec=PRECISION)):
            return func(*args, **kwargs)
    return wrapper


def floor(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_FLOOR))


def ceil(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def fit(a: Decimal, p: Decimal) -> int:
    """Number of centres at pitch p that fit in the free distance a."""
    return floor((a + EPS) / p) + 1 if a >= -EPS else 0


def out(value: Decimal) -> str:
    """Output form: string quantized to 0.001."""
    return str(value.quantize(EPS, rounding=ROUND_HALF_UP))
