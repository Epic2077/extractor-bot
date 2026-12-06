"""Native text layer, image geometry and table extraction."""

from __future__ import annotations

import csv
import io

from .models import TableResult
from .pdf import fitz


def extract_native_text(page) -> str:
    """Extract the embedded text layer in reading order.

    ``sort=True`` orders blocks top-to-bottom / left-to-right which is much
    better for multi-column documents than raw stream order.
    """
    try:
        return page.get_text("text", sort=True) or ""
    except TypeError:  # pragma: no cover - very old PyMuPDF
        return page.get_text("text") or ""


def page_image_infos(page) -> list[dict]:
    """Every displayed image on the page (with bbox and pixel size)."""
    try:
        return page.get_image_info(xrefs=True) or []
    except Exception:
        try:
            return page.get_image_info() or []
        except Exception:
            return []


def compute_image_coverage(page, infos: list[dict] | None = None) -> float:
    """Fraction of the page area covered by images (clamped to 1.0)."""
    infos = page_image_infos(page) if infos is None else infos
    if not infos:
        return 0.0
    page_area = abs(page.rect.get_area())
    if not page_area:
        return 0.0
    covered = 0.0
    for info in infos:
        try:
            rect = fitz.Rect(info["bbox"]) & page.rect
        except Exception:
            continue
        if not rect.is_empty:
            covered += abs(rect.get_area())
    return min(1.0, covered / page_area)


def extract_tables(page, page_no: int) -> list[TableResult]:
    """Detect ruled/grid tables and export them as CSV strings.

    PyMuPDF's table finder needs >= 1.23; older versions silently skip.
    """
    find_tables = getattr(page, "find_tables", None)
    if find_tables is None:
        return []

    try:
        found = find_tables()
    except Exception:
        return []

    results: list[TableResult] = []
    for index, table in enumerate(getattr(found, "tables", []) or [], start=1):
        try:
            data = table.extract()
        except Exception:
            continue
        if not data:
            continue
        rows = len(data)
        cols = max((len(row) for row in data), default=0)
        if rows < 2 or cols < 2:
            continue
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        for row in data:
            writer.writerow(["" if cell is None else str(cell) for cell in row])
        results.append(
            TableResult(page=page_no, index=index, rows=rows, cols=cols, csv=buffer.getvalue())
        )
    return results
