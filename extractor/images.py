"""Embedded image extraction with dedupe and junk filtering."""

from __future__ import annotations

import logging
from pathlib import Path

from .models import ExtractedImage
from .pdf import fitz
from .util import sha256_bytes

log = logging.getLogger(__name__)

# Extensions we can write byte-for-byte (no re-encoding, no quality loss).
_SAVE_AS_IS = {
    "png": "png",
    "jpg": "jpg",
    "jpeg": "jpg",
    "jpe": "jpg",
    "gif": "gif",
    "bmp": "bmp",
    "webp": "webp",
    "tiff": "tiff",
    "tif": "tiff",
}


def extract_page_images(
    doc,
    page,
    page_no: int,
    out_dir: Path,
    *,
    min_side: int,
    skip_fullpage: bool,
    seen_xrefs: set[int],
    seen_hashes: dict[str, str],
    infos: list[dict] | None = None,
) -> tuple[list[ExtractedImage], list[str]]:
    """Save every distinct, reasonably sized image displayed on the page.

    Images are deduped globally by xref and content hash so the same logo or
    background copied across 40 pages is only written once.
    """
    saved: list[ExtractedImage] = []
    warnings: list[str] = []

    if infos is None:
        try:
            infos = page.get_image_info(xrefs=True) or []
        except Exception as exc:  # pragma: no cover - defensive
            return saved, [f"image scan failed: {exc}"]

    page_area = abs(page.rect.get_area()) or 1.0
    counter = 0

    for info in infos:
        try:
            xref = int(info.get("xref") or 0)
        except (TypeError, ValueError):
            continue
        if xref <= 0 or xref in seen_xrefs:
            continue  # inline image (no xref) or already extracted elsewhere

        width = int(info.get("width") or 0)
        height = int(info.get("height") or 0)
        if width <= 0 or height <= 0 or min(width, height) < min_side:
            seen_xrefs.add(xref)
            continue

        bbox = None
        try:
            bbox = fitz.Rect(info.get("bbox") or page.rect) & page.rect
        except Exception:
            bbox = None
        if skip_fullpage and bbox is not None and not bbox.is_empty:
            if abs(bbox.get_area()) / page_area >= 0.95:
                seen_xrefs.add(xref)
                continue  # that *is* the page render, already saved separately

        try:
            data = doc.extract_image(xref)
        except Exception as exc:
            warnings.append(f"could not extract image (xref {xref}): {exc}")
            continue

        raw = data.get("image") or b""
        if not raw:
            continue
        ext = str(data.get("ext") or "").lower()
        digest = sha256_bytes(raw)

        seen_xrefs.add(xref)
        if digest in seen_hashes:
            continue  # identical bytes under another xref

        counter += 1
        colorspace = str(data.get("colorspace") or "") or None

        if ext in _SAVE_AS_IS:
            name = f"img-p{page_no:03d}-{counter:02d}.{_SAVE_AS_IS[ext]}"
            path = out_dir / name
            try:
                path.write_bytes(raw)
            except OSError as exc:
                warnings.append(f"could not save image {name}: {exc}")
                continue
        else:
            # JPX/JBIG2 etc: transcode so the file opens everywhere.
            name = f"img-p{page_no:03d}-{counter:02d}.png"
            path = out_dir / name
            try:
                pix = fitz.Pixmap(doc, xref)
                if pix.colorspace is not None and pix.n - pix.alpha >= 4:
                    pix = fitz.Pixmap(fitz.csRGB, pix)
                pix.save(str(path))
                cs = getattr(pix, "colorspace", None)
                colorspace = getattr(cs, "name", None) or colorspace
            except Exception as exc:
                warnings.append(f"could not convert image (xref {xref}): {exc}")
                continue

        seen_hashes[digest] = name
        saved.append(
            ExtractedImage(
                name=name,
                path=path,
                page=page_no,
                width=width,
                height=height,
                xref=xref,
                colorspace=colorspace,
                sha256=digest,
            )
        )

    return saved, warnings
