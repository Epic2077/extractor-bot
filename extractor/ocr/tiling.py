"""Run OCR on arbitrarily large images within a bounded memory budget.

EasyOCR's detector allocates memory proportional to the input pixel count
(roughly 250-300 bytes/px). A 300 DPI A4 page (~8.7 MP) can try to reserve
well over 2 GB and fail on small servers.

We split the page into horizontal strips, choosing cut rows at the lightest
(ideally blank) scanline near the target height so text lines are not split.
Strips are OCRed independently and their line output is concatenated.
"""

from __future__ import annotations

import numpy as np


def tile_bounds(gray: np.ndarray, max_pixels: int) -> list[tuple[int, int]]:
    """Return (top, bottom) row ranges covering the image within the budget."""
    height, width = gray.shape[:2]
    if height <= 0 or width <= 0:
        return []
    target = int(max_pixels // max(1, width))
    target = max(200, min(target, height))

    bounds: list[tuple[int, int]] = []
    start = 0
    while start < height:
        end = min(start + target, height)
        if end < height:
            # Look for the last light (gap) row in the lower part of the strip
            # so tiles stay large without splitting a text line.
            search_from = start + int(target * 0.6)
            window = gray[search_from:end].astype("float32")
            darkness = (255.0 - window).mean(axis=1)
            candidates = np.flatnonzero(darkness <= darkness.min() + 5.0)
            cut = search_from + int(candidates[-1])
            if cut > start + 50:
                end = cut
        if end <= start:
            end = min(start + target, height)
        bounds.append((start, end))
        start = end
    return bounds


def _normalize_line(line: str) -> str:
    return " ".join(line.split())


def overlap_prefix(
    existing: list[str], new: list[str], max_check: int = 3
) -> int:
    """How many leading lines of ``new`` already appear at the end of ``existing``."""
    best = 0
    limit = min(max_check, len(existing), len(new))
    for k in range(1, limit + 1):
        left = [_normalize_line(line) for line in existing[-k:]]
        right = [_normalize_line(line) for line in new[:k]]
        if left == right:
            best = k
    return best
