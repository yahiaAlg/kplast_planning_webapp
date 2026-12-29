"""Sort and per-column filter of the paginated lists (client request 3.4).

A view passes `columns` to `core.http.paginate`: {key: function(row) -> value}, matching the
`data-col` headers of its template. `?sort=key` or `?sort=-key` orders, `?f_key=text` filters on
the text the cell shows. Both work across all pages, so the rows are read in Python, only when
asked for. `static/js/tables.js` folds text the same way for tables inside pages."""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Iterable, Mapping, NamedTuple

from django.utils import timezone

Columns = Mapping[str, Callable[[Any], Any]]


class Shown(NamedTuple):
    """A cell that sorts on `sort` and shows `text`."""
    sort: Any
    text: str


def show(value: Any) -> str:
    """The text of a cell, as the templates write it."""
    if isinstance(value, Shown):
        return value.text
    if value is None:
        return ""
    if isinstance(value, datetime):
        return timezone.localtime(value).strftime("%d/%m/%Y %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def fold(text: str) -> str:
    """Case, accents, spacing and the decimal comma do not count."""
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    text = " ".join(text.casefold().replace(",", ".").split())
    return re.sub(r"(?<=\d) (?=\d)", "", text)  # thousands separators


def sort_key(value: Any) -> tuple[int, float, tuple[Any, ...]]:
    """Numbers and dates by value; text naturally ("9" before "10")."""
    if isinstance(value, Shown):
        value = value.sort
    if isinstance(value, datetime):
        return 0, value.timestamp(), ()
    if isinstance(value, date):
        return 0, float(value.toordinal()), ()
    if isinstance(value, (int, float, Decimal)):
        return 0, float(value), ()
    parts = re.split(r"(\d+)", fold(str(value)))
    return 1, 0.0, tuple(int(p) if i % 2 else p for i, p in enumerate(parts))


def _empty(value: Any) -> bool:
    if isinstance(value, Shown):
        value = value.sort
    return value is None or value == ""


def filters(params: Mapping[str, str], columns: Columns) -> dict[str, str]:
    found = {key: fold(params.get(f"f_{key}", "")) for key in columns}
    return {key: text for key, text in found.items() if text}


def arrange(rows: Iterable[Any], columns: Columns, params: Mapping[str, str]) -> Iterable[Any]:
    """`rows` filtered and sorted as `params` ask; unchanged (and unread) when they ask nothing."""
    wanted = filters(params, columns)
    order = params.get("sort", "")
    key = order.removeprefix("-")
    if not wanted and key not in columns:
        return rows
    found = [row for row in rows
             if all(text in fold(show(columns[k](row))) for k, text in wanted.items())]
    if key not in columns:
        return found
    column = columns[key]
    present = [row for row in found if not _empty(column(row))]
    present.sort(key=lambda row: sort_key(column(row)), reverse=order.startswith("-"))
    # empty cells stay last in both directions
    return present + [row for row in found if _empty(column(row))]
