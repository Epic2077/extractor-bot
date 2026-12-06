"""End-to-end PDF extraction orchestration.

Template per page:

1. Native text layer (lossless) - always attempted.
2. OCR fallback rendered at high DPI when the text layer is missing/short
   (scanned pages, screenshot-only PDFs) or when OCR_MODE=always.
3. Embedded images (deduped, filtered) + page render.
4. Tables -> CSV.

Everything is written under ``workdir/out`` for packaging.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Callable

from PIL import Image

from .images import extract_page_images
from .models import ExtractionResult, PageResult
from .normalize import normalize_text
from .ocr import OCRError, OCRUnavailableError, create_engine
from .pdf import fitz
from .text import (
    compute_image_coverage,
    extract_native_text,
    extract_tables,
    page_image_infos,
)
from .util import sha256_file, utc_now_iso

log = logging.getLogger(__name__)

ProgressCallback = Callable[[int, int, str], None]


class PipelineError(RuntimeError):
    """User-actionable failure (encrypted PDF, unreadable file, ...)."""


def extract_pdf(
    input_path: str | Path,
    settings,
    workdir: str | Path,
    progress: ProgressCallback | None = None,
    source_name: str | None = None,
    job_id: str | None = None,
) -> ExtractionResult:
    prefix = f"[job {job_id}] " if job_id else ""
    started = time.monotonic()
    input_path = Path(input_path)
    workdir = Path(workdir)
    out_dir = workdir / "out"
    pages_dir = out_dir / "pages"
    images_dir = out_dir / "images"
    tables_dir = out_dir / "tables"
    renders_dir = out_dir / "renders"
    for directory in (pages_dir, images_dir, tables_dir):
        directory.mkdir(parents=True, exist_ok=True)
    if settings.render_pages:
        renders_dir.mkdir(parents=True, exist_ok=True)

    try:
        doc = fitz.open(str(input_path))
    except Exception as exc:
        raise PipelineError(f"Could not open PDF: {exc}") from exc

    with doc:
        try:
            if doc.needs_pass:
                raise PipelineError("PDF is password protected.")
            if doc.page_count <= 0:
                raise PipelineError("PDF has no pages.")

            total = min(doc.page_count, max(1, int(settings.max_pages)))
            truncated = doc.page_count > total
            log.info(
                "%sextracting %r | %d page(s)%s | OCR mode=%s strategy=%s",
                prefix,
                source_name or input_path.name,
                total,
                f" of {doc.page_count}" if truncated else "",
                settings.ocr_mode,
                getattr(settings, "ocr_strategy", "?"),
            )
            warnings: list[str] = []
            if truncated:
                warnings.append(
                    f"Only the first {total} of {doc.page_count} pages were processed "
                    f"(MAX_PAGES={settings.max_pages})."
                )

            pages: list[PageResult] = []
            all_images = []
            all_tables = []
            seen_xrefs: set[int] = set()
            seen_hashes: dict[str, str] = {}

            engine = None
            engine_error: str | None = None
            engine_attempted = False

            def ensure_engine():
                nonlocal engine, engine_error, engine_attempted
                if not engine_attempted:
                    engine_attempted = True
                    try:
                        candidate = create_engine(settings)
                        # Force lazy engines (the auto fallback chain) to prove
                        # they can actually start before we report success.
                        languages = candidate.languages()
                        engine = candidate
                        log.info(
                            "%sOCR ready: %s (%s)",
                            prefix,
                            candidate.name,
                            ", ".join(languages) or "?",
                        )
                        missing = getattr(engine, "missing", None)
                        if missing:
                            warnings.append(
                                "OCR languages not installed: " + ", ".join(missing)
                            )
                    except OCRUnavailableError as exc:
                        engine = None
                        engine_error = str(exc)
                        warnings.append(f"OCR unavailable: {exc}")
                        log.warning("OCR unavailable: %s", exc)
                return engine

            for page_index in range(total):
                page_no = page_index + 1
                page_started = time.monotonic()
                try:
                    page = doc.load_page(page_index)
                except Exception as exc:
                    pages.append(
                        PageResult(index=page_no, warnings=[f"could not load page: {exc}"])
                    )
                    log.warning("%scould not load page %d: %s", prefix, page_no, exc)
                    continue

                infos = page_image_infos(page)
                coverage = compute_image_coverage(page, infos)

                native_raw = extract_native_text(page)
                native = (
                    normalize_text(
                        native_raw,
                        aggressive=bool(getattr(settings, "aggressive_normalize", False)),
                        digits=getattr(settings, "normalize_digits", "keep"),
                    )
                    if settings.normalize_text
                    else native_raw
                )

                page_result = PageResult(
                    index=page_no,
                    native_chars=len(native.strip()),
                    image_coverage=round(coverage, 4),
                )
                text = native
                source = "native" if native.strip() else "empty"
                ocr_engine_name = ""

                need_ocr = settings.ocr_mode == "always" or (
                    settings.ocr_mode == "auto"
                    and page_result.native_chars < int(settings.ocr_min_native_chars)
                )

                if need_ocr:
                    active_engine = ensure_engine()
                    if active_engine is None:
                        page_result.warnings.append(
                            "OCR needed but no OCR engine is available"
                            + (f": {engine_error}" if engine_error else ".")
                        )
                    else:
                        try:
                            pix = page.get_pixmap(
                                dpi=int(settings.ocr_dpi),
                                colorspace=fitz.csRGB,
                                alpha=False,
                            )
                            image = Image.frombytes(
                                "RGB", (pix.width, pix.height), pix.samples
                            )
                            ocr_result = active_engine.ocr(image)
                            # The fallback chain may have chosen a secondary
                            # engine for this page; report the actual one.
                            ocr_engine_name = ocr_result.engine or getattr(
                                active_engine, "name", "ocr"
                            )
                            ocr_text = (
                                normalize_text(
                                    ocr_result.text,
                                    aggressive=bool(
                                        getattr(settings, "aggressive_normalize", False)
                                    ),
                                    digits=getattr(settings, "normalize_digits", "keep"),
                                )
                                if settings.normalize_text
                                else ocr_result.text
                            )
                            page_result.ocr_chars = len(ocr_text.strip())

                            if ocr_text.strip():
                                if len(ocr_text.strip()) > len(native.strip()):
                                    text = ocr_text
                                    source = "hybrid" if native.strip() else "ocr"
                                if (
                                    ocr_result.confidence is not None
                                    and ocr_result.confidence < 60
                                ):
                                    page_result.warnings.append(
                                        f"Low OCR confidence ({ocr_result.confidence:.0f}%)."
                                    )
                            else:
                                page_result.warnings.append("OCR produced no text.")
                        except OCRError as exc:
                            page_result.warnings.append(str(exc))
                            log.warning("%sOCR failed on page %d: %s", prefix, page_no, exc)
                        except Exception as exc:  # pragma: no cover - defensive
                            page_result.warnings.append(f"OCR error: {exc}")
                            log.exception(
                                "%sUnexpected OCR error on page %d", prefix, page_no
                            )

                if not text.strip():
                    source = "empty"
                page_result.text = text
                page_result.source = source
                pages.append(page_result)

                # Per-page text (UTF-8, no BOM: editors/Telegram handle it)
                (pages_dir / f"page-{page_no:03d}.txt").write_text(text, encoding="utf-8")
                if settings.keep_raw_text and native_raw.strip() and native_raw != text:
                    (pages_dir / f"page-{page_no:03d}.raw.txt").write_text(
                        native_raw, encoding="utf-8"
                    )

                # Images
                page_images, image_warnings = extract_page_images(
                    doc,
                    page,
                    page_no,
                    images_dir,
                    min_side=int(settings.min_image_side),
                    skip_fullpage=bool(settings.skip_fullpage_images and settings.render_pages),
                    seen_xrefs=seen_xrefs,
                    seen_hashes=seen_hashes,
                    infos=infos,
                )
                all_images.extend(page_images)
                page_result.warnings.extend(image_warnings)

                # Tables: find_tables() is expensive (~1s even with no table),
                # so auto mode only scans pages that draw vector lines/shapes.
                page_tables = []
                tables_mode = getattr(settings, "extract_tables", "auto")
                if tables_mode != "false":
                    drawings = 0
                    if tables_mode == "auto":
                        try:
                            drawings = len(page.get_drawings())
                        except Exception:
                            drawings = 0
                    if tables_mode == "true" or 0 < drawings <= 2000:
                        page_tables = extract_tables(page, page_no)
                for table in page_tables:
                    filename = f"page-{page_no:03d}-table-{table.index:02d}.csv"
                    # utf-8-sig so Excel shows Persian correctly
                    (tables_dir / filename).write_text(table.csv, encoding="utf-8-sig")
                    table.file = f"tables/{filename}"
                all_tables.extend(page_tables)

                # Page render (visual reference; also the "image" of screenshot PDFs)
                if settings.render_pages:
                    try:
                        render = page.get_pixmap(
                            dpi=int(settings.render_dpi),
                            colorspace=fitz.csRGB,
                            alpha=False,
                        )
                        render.save(str(renders_dir / f"page-{page_no:03d}.png"))
                    except Exception as exc:  # pragma: no cover - defensive
                        page_result.warnings.append(f"page render failed: {exc}")

                if progress is not None:
                    try:
                        progress(page_no, total, source)
                    except Exception:  # progress must never kill extraction
                        log.debug("progress callback failed", exc_info=True)

                ocr_note = ""
                if page_result.ocr_chars:
                    ocr_note = f" | OCR {page_result.ocr_chars} chars"
                    if ocr_engine_name:
                        ocr_note += f" via {ocr_engine_name}"
                log.info(
                    "%spage %d/%d | %s | %d chars%s | %d image(s) | %.2fs",
                    prefix,
                    page_no,
                    total,
                    source,
                    len(text.strip()),
                    ocr_note,
                    len(page_images),
                    time.monotonic() - page_started,
                )
                if page_result.warnings:
                    log.warning(
                        "%spage %d warnings: %s",
                        prefix,
                        page_no,
                        "; ".join(page_result.warnings),
                    )

            if engine is not None:
                notes = getattr(engine, "notes", None)
                if notes:
                    warnings.extend(notes)

            engine_languages: list[str] = []
            if engine is not None:
                try:
                    engine_languages = engine.languages()
                except Exception:  # pragma: no cover - defensive
                    log.warning("could not query OCR languages", exc_info=True)

            metadata = dict(doc.metadata or {})
            metadata["page_count"] = doc.page_count
            metadata["is_encrypted"] = bool(getattr(doc, "is_encrypted", False))
            metadata["file_sha256"] = sha256_file(input_path)
            metadata["file_size_bytes"] = input_path.stat().st_size
            metadata["extracted_at"] = utc_now_iso()

            result = ExtractionResult(
                source_name=source_name or input_path.name,
                page_count=doc.page_count,
                processed_pages=total,
                truncated=truncated,
                pages=pages,
                images=all_images,
                tables=all_tables,
                metadata=metadata,
                engine=engine.name if engine else None,
                engine_languages=engine_languages,
                warnings=warnings,
                output_dir=out_dir,
            )

            log.info(
                "%sdone | %d/%d pages | native=%d ocr=%d empty=%d | "
                "images=%d tables=%d | %.1fs",
                prefix,
                result.processed_pages,
                result.page_count,
                result.native_pages,
                result.ocr_pages,
                result.empty_pages,
                len(result.images),
                len(result.tables),
                time.monotonic() - started,
            )

            # A document with no extractable text and no OCR available is an
            # error worth surfacing, not a silently empty ZIP.
            if (
                result.processed_pages > 0
                and all(not p.text.strip() for p in result.pages)
                and engine is None
                and settings.ocr_mode != "never"
            ):
                raise PipelineError(
                    "No text could be extracted. This PDF looks scanned/image-only "
                    "and no OCR engine is available. Install EasyOCR or Tesseract "
                    "with Persian language data, then try again.\n"
                    "متن قابل استخراجی پیدا نشد. این فایل احتمالاً اسکن/تصویری است و "
                    "موتور OCR در دسترس نیست. EasyOCR یا Tesseract با داده زبان فارسی "
                    "را نصب کنید."
                )

            return result
        finally:
            pass
