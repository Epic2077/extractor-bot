"""Write document.txt / manifest.json and build the delivery ZIP."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from .models import ExtractionResult
from .util import sanitize_filename, utc_now_iso


def write_document_text(result: ExtractionResult) -> Path:
    """Combined text with page markers (easy to split back apart)."""
    chunks: list[str] = []
    for page in result.pages:
        chunks.append(f"===== Page {page.index} [{page.source}] =====")
        chunks.append(page.text.rstrip())
        chunks.append("")
    path = result.output_dir / "document.txt"
    path.write_text("\n".join(chunks).strip() + "\n", encoding="utf-8")
    return path


def write_manifest(result: ExtractionResult, settings) -> Path:
    data = {
        "generated_at": utc_now_iso(),
        "source": {
            "name": result.source_name,
            "sha256": result.metadata.get("file_sha256"),
            "size_bytes": result.metadata.get("file_size_bytes"),
        },
        "pages": {
            "total": result.page_count,
            "processed": result.processed_pages,
            "truncated": result.truncated,
            "native": result.native_pages,
            "ocr": result.ocr_pages,
            "empty": result.empty_pages,
        },
        "ocr": {
            "engine": result.engine,
            "languages": result.engine_languages,
            "mode": getattr(settings, "ocr_mode", None),
            "dpi": getattr(settings, "ocr_dpi", None),
        },
        "counts": {
            "images": len(result.images),
            "tables": len(result.tables),
        },
        "options": settings.as_dict() if hasattr(settings, "as_dict") else {},
        "pdf_metadata": result.metadata,
        "warnings": result.warnings,
        "pages_detail": [
            {
                "page": page.index,
                "source": page.source,
                "chars": len(page.text),
                "native_chars": page.native_chars,
                "ocr_chars": page.ocr_chars,
                "image_coverage": page.image_coverage,
                "warnings": page.warnings,
            }
            for page in result.pages
        ],
        "images": [
            {
                "file": f"images/{image.name}",
                "page": image.page,
                "width": image.width,
                "height": image.height,
                "colorspace": image.colorspace,
                "sha256": image.sha256,
            }
            for image in result.images
        ],
        "tables": [
            {
                "file": table.file,
                "page": table.page,
                "rows": table.rows,
                "cols": table.cols,
            }
            for table in result.tables
        ],
    }
    path = result.output_dir / "manifest.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def build_zip(
    result: ExtractionResult,
    *,
    include_binary: bool = True,
    archive_name: str | None = None,
) -> Path:
    """ZIP the output folder. ``include_binary=False`` = text/tables only."""
    out_dir = result.output_dir
    stem = sanitize_filename(Path(result.source_name).stem or "document")
    name = archive_name or f"{stem}-extracted"
    zip_path = out_dir.parent / f"{sanitize_filename(name)}.zip"

    binary_dirs = {"images", "renders"}
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(out_dir.rglob("*")):
            if not file.is_file():
                continue
            relative = file.relative_to(out_dir)
            if not include_binary and relative.parts and relative.parts[0] in binary_dirs:
                continue
            # Images are already compressed; storing them saves a lot of CPU
            # on large jobs and makes packaging noticeably faster.
            stored = bool(relative.parts) and relative.parts[0] in binary_dirs
            archive.write(
                file,
                arcname=f"{stem}/{relative.as_posix()}",
                compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED,
            )
    return zip_path
