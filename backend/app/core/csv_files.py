"""CSV downloads that open correctly in Excel and Google Sheets."""

import csv
import io
import unicodedata
from collections.abc import Iterable

from fastapi import Response

from app.core import clock

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def text_cell(value: str | None) -> str:
    """Free text typed by users: a leading ' stops Excel/Sheets running it as a formula."""
    value = value or ""
    return f"'{value}" if value.startswith(_FORMULA_START) else value


def rupees(paise: int) -> str:
    return f"{paise / 100:.2f}"


def _file_name(about: str) -> str:
    """ASCII-only download name: "Café Mocha" → nextbanyan-cafe-mocha-20261210.csv."""
    ascii_name = unicodedata.normalize("NFKD", about).encode("ascii", "ignore").decode()
    slug = "-".join("".join(c if c.isalnum() else " " for c in ascii_name.lower()).split())
    return f"nextbanyan-{slug or 'export'}-{clock.to_ist(clock.now()):%Y%m%d}.csv"


def download(about: str, header: list[str], rows: Iterable[Iterable[object]]) -> Response:
    out = io.StringIO()
    out.write("\ufeff")  # BOM so Excel reads ₹ and accents correctly
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows(rows)
    return Response(
        content=out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{_file_name(about)}"'},
    )
