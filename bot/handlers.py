"""Telegram handlers: PDF jobs (full extraction) and photo OCR."""

from __future__ import annotations

import asyncio
import html
import logging
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from PIL import Image
from telegram import Message, Update
from telegram.error import BadRequest, NetworkError, RetryAfter
from telegram.ext import ContextTypes

from extractor.normalize import normalize_text
from extractor.ocr import OCRError, OCRUnavailableError, create_engine
from extractor.packaging import build_zip, write_document_text, write_manifest
from extractor.pipeline import PipelineError, extract_pdf
from extractor.util import human_size, sanitize_filename

from .config import Settings
from .messages import msg
from .progress import ProgressReporter

log = logging.getLogger(__name__)

PREVIEW_LIMIT = 3500
TELEGRAM_CAPTION_LIMIT = 1000


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE, settings: Settings):
    assert update.effective_message is not None
    await update.effective_message.reply_text(
        msg(
            "start",
            settings.bot_lang,
            max_pdf=settings.max_pdf_mb,
            max_pages=settings.max_pages,
        ),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE, settings: Settings):
    assert update.effective_message is not None
    lines = [msg("settings_header", settings.bot_lang), ""]
    for key, value in settings.as_dict().items():
        lines.append(f"{key} = {value}")
    text = "\n".join(lines)
    await update.effective_message.reply_text(text[:4000])


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE, settings: Settings):
    message = update.effective_message
    if message is not None:
        await message.reply_text(msg("unsupported", settings.bot_lang))


async def handle_document(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    settings: Settings,
    semaphore: asyncio.Semaphore,
):
    message = update.effective_message
    document = message.document if message else None
    if message is None or document is None:
        return

    name = document.file_name or ""
    mime = document.mime_type or ""
    if mime == "application/pdf" or name.lower().endswith(".pdf"):
        await _process_pdf(update, settings, semaphore, document)
    elif mime.startswith("image/"):
        await _process_image(
            update,
            settings,
            semaphore,
            file_id=document.file_id,
            file_size=document.file_size or 0,
            suffix=Path(name).suffix or ".img",
        )
    else:
        await message.reply_text(msg("unsupported", settings.bot_lang))


async def handle_photo(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    settings: Settings,
    semaphore: asyncio.Semaphore,
):
    message = update.effective_message
    if message is None or not message.photo:
        return
    largest = message.photo[-1]
    await _process_image(
        update,
        settings,
        semaphore,
        file_id=largest.file_id,
        file_size=largest.file_size or 0,
        suffix=".jpg",
    )


# ---------------------------------------------------------------------------
# PDF pipeline
# ---------------------------------------------------------------------------


async def _process_pdf(
    update: Update,
    settings: Settings,
    semaphore: asyncio.Semaphore,
    document,
) -> None:
    message = update.effective_message
    assert message is not None
    lang = settings.bot_lang
    filename = document.file_name or "document.pdf"
    job = uuid.uuid4().hex[:6]
    log.info(
        "[job %s] PDF %r (%s) from chat %s",
        job,
        filename,
        human_size(document.file_size or 0),
        message.chat_id,
    )

    max_bytes = settings.max_pdf_mb * 1024 * 1024
    if document.file_size and document.file_size > max_bytes:
        await message.reply_text(
            msg(
                "too_large",
                lang,
                size=human_size(document.file_size),
                limit=f"{settings.max_pdf_mb} MB",
            )
        )
        return

    status = await message.reply_text(msg("downloading", lang))
    tmpdir = Path(tempfile.mkdtemp(prefix="pdf-extract-", dir=str(settings.temp_root)))
    started = time.monotonic()

    try:
        try:
            telegram_file = await document.get_file()
        except BadRequest as exc:
            if "too big" in str(exc).lower():
                await _safe_edit(
                    status,
                    msg(
                        "too_large",
                        lang,
                        size=human_size(document.file_size or 0),
                        limit=f"{settings.max_pdf_mb} MB",
                    ),
                    parse_mode=None,
                )
                return
            raise
        pdf_path = tmpdir / "input.pdf"
        await telegram_file.download_to_drive(custom_path=str(pdf_path))
        log.info(
            "[job %s] downloaded %s in %.1fs",
            job,
            human_size(pdf_path.stat().st_size),
            time.monotonic() - started,
        )
        extract_started = time.monotonic()

        if semaphore.locked():
            await _safe_edit(status, msg("queued", lang))
        async with semaphore:
            await _safe_edit(status, msg("processing", lang))
            loop = asyncio.get_running_loop()
            reporter = ProgressReporter(status, loop)
            result = await asyncio.to_thread(
                extract_pdf, pdf_path, settings, tmpdir, reporter, filename, job
            )
            log.info(
                "[job %s] extraction finished in %.1fs",
                job,
                time.monotonic() - extract_started,
            )

            await _safe_edit(status, msg("packaging", lang))
            packaging_started = time.monotonic()
            write_document_text(result)
            write_manifest(result, settings)
            zip_path = build_zip(result)
            max_upload = settings.max_upload_mb * 1024 * 1024
            downgraded = False
            if zip_path.stat().st_size > max_upload:
                stem = sanitize_filename(Path(filename).stem or "document")
                zip_path = build_zip(
                    result, include_binary=False, archive_name=f"{stem}-text"
                )
                downgraded = True
            log.info(
                "[job %s] packaged in %.1fs: %s (%s)",
                job,
                time.monotonic() - packaging_started,
                zip_path.name,
                human_size(zip_path.stat().st_size),
            )

            elapsed = time.monotonic() - started
            caption = _summary(result, elapsed, lang, downgraded, zip_path)

            await _safe_edit(status, msg("uploading", lang))
            upload_started = time.monotonic()
            uploaded = await _send_document(
                message, zip_path, zip_path.name, caption, job, attempts=1
            )

            # Big uploads are fragile on slow connections: fall back to a
            # text/tables-only ZIP, then to document.txt, instead of failing
            # the whole job.
            if not uploaded:
                log.warning("[job %s] ZIP upload failed; trying text-only ZIP", job)
                stem = sanitize_filename(Path(filename).stem or "document")
                zip_path = build_zip(
                    result, include_binary=False, archive_name=f"{stem}-text"
                )
                downgraded = True
                caption = _summary(result, elapsed, lang, downgraded, zip_path)
                uploaded = await _send_document(
                    message, zip_path, zip_path.name, caption, job, attempts=2
                )

            if not uploaded:
                text_file = result.output_dir / "document.txt"
                if text_file.exists():
                    log.warning(
                        "[job %s] text-only ZIP failed; trying document.txt", job
                    )
                    uploaded = await _send_document(
                        message,
                        text_file,
                        f"{sanitize_filename(Path(filename).stem or 'document')}-text.txt",
                        caption,
                        job,
                        attempts=1,
                    )

            if not uploaded:
                log.error("[job %s] could not upload any result", job)
                await _safe_edit(status, msg("upload_failed", lang))
                return

            log.info(
                "[job %s] upload finished in %.1fs",
                job,
                time.monotonic() - upload_started,
            )

            if settings.send_text_copy:
                text_file = result.output_dir / "document.txt"
                if text_file.exists() and 0 < text_file.stat().st_size <= max_upload:
                    await _send_document(
                        message,
                        text_file,
                        f"{sanitize_filename(Path(filename).stem or 'document')}-text.txt",
                        msg("text_copy", lang),
                        job,
                        attempts=1,
                    )

            log.info("[job %s] finished in %.1fs", job, time.monotonic() - started)
            try:
                await status.delete()
            except Exception:
                pass

    except PipelineError as exc:
        detail = str(exc)
        log.error("[job %s] failed: %s", job, detail.splitlines()[0])
        if "password protected" in detail.lower():
            await _safe_edit(status, msg("encrypted", lang))
        else:
            await _safe_edit(
                status, msg("error", lang, detail=html.escape(detail[:2000]))
            )
    except Exception:
        log.exception("[job %s] unexpected failure", job)
        await _safe_edit(status, msg("generic_error", lang))
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _summary(result, elapsed: float, lang: str, downgraded: bool, zip_path: Path) -> str:
    engine = (
        f"{result.engine} ({', '.join(result.engine_languages)})"
        if result.engine
        else "n/a"
    )
    extra = ""
    if downgraded:
        extra += msg("downgraded", lang)
    warning_count = len(result.warnings) + sum(len(page.warnings) for page in result.pages)
    if warning_count:
        extra += msg("warnings", lang, count=warning_count)
    caption = msg(
        "done",
        lang,
        elapsed=elapsed,
        pages=result.processed_pages,
        native=result.native_pages,
        ocr=result.ocr_pages,
        images=len(result.images),
        tables=len(result.tables),
        engine=engine,
        size=human_size(zip_path.stat().st_size),
        extra=extra,
    )
    return caption[:TELEGRAM_CAPTION_LIMIT]


# ---------------------------------------------------------------------------
# Photo / screenshot OCR
# ---------------------------------------------------------------------------


async def _process_image(
    update: Update,
    settings: Settings,
    semaphore: asyncio.Semaphore,
    *,
    file_id: str,
    file_size: int,
    suffix: str,
) -> None:
    message = update.effective_message
    assert message is not None
    lang = settings.bot_lang
    job = uuid.uuid4().hex[:6]
    log.info(
        "[job %s] image OCR request from chat %s (%s)",
        job,
        message.chat_id,
        human_size(file_size),
    )
    started = time.monotonic()

    max_bytes = settings.max_pdf_mb * 1024 * 1024
    if file_size and file_size > max_bytes:
        await message.reply_text(
            msg("too_large", lang, size=human_size(file_size), limit=f"{settings.max_pdf_mb} MB")
        )
        return

    status = await message.reply_text(msg("downloading", lang))
    tmpdir = Path(tempfile.mkdtemp(prefix="img-ocr-", dir=str(settings.temp_root)))

    try:
        try:
            telegram_file = await message.get_bot().get_file(file_id)
        except BadRequest as exc:
            if "too big" in str(exc).lower():
                await _safe_edit(
                    status,
                    msg("too_large", lang, size=human_size(file_size), limit=f"{settings.max_pdf_mb} MB"),
                    parse_mode=None,
                )
                return
            raise
        image_path = tmpdir / f"input{suffix if len(suffix) <= 6 else '.img'}"
        await telegram_file.download_to_drive(custom_path=str(image_path))

        if semaphore.locked():
            await _safe_edit(status, msg("queued", lang))
        async with semaphore:
            await _safe_edit(status, msg("processing", lang))
            ocr_started = time.monotonic()
            try:
                text, engine_name, confidence = await asyncio.to_thread(
                    _ocr_image_file, image_path, settings
                )
            except OCRUnavailableError:
                await _safe_edit(status, msg("ocr_unavailable", lang))
                return
            except OCRError as exc:
                await _safe_edit(status, msg("error", lang, detail=html.escape(str(exc))))
                return

            if not text.strip():
                await _safe_edit(status, msg("no_text", lang))
                return

            if confidence is not None:
                header = msg(
                    "photo_result",
                    lang,
                    engine=engine_name,
                    confidence=f"{confidence:.0f}%",
                )
            else:
                header = msg("photo_result", lang, engine=engine_name, confidence="n/a")

            preview = text if len(text) <= PREVIEW_LIMIT else text[:PREVIEW_LIMIT] + "…"
            # Plain text: OCR output must not be interpreted as HTML.
            await _safe_edit(status, f"{header}\n\n{preview}", parse_mode=None)

            log.info(
                "[job %s] image OCR done via %s in %.1fs (%d chars)",
                job,
                engine_name,
                time.monotonic() - ocr_started,
                len(text),
            )

            text_path = tmpdir / "ocr.txt"
            text_path.write_text(text, encoding="utf-8")
            await _send_document(
                message,
                text_path,
                "ocr-text.txt",
                msg("text_copy", lang),
                job,
                attempts=1,
            )
            log.info("[job %s] finished in %.1fs", job, time.monotonic() - started)
    except Exception:
        log.exception("[job %s] image OCR failed", job)
        await _safe_edit(status, msg("generic_error", lang))
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _ocr_image_file(path: Path, settings: Settings) -> tuple[str, str, float | None]:
    engine = create_engine(settings)
    with Image.open(path) as image:
        result = engine.ocr(image)
    text = (
        normalize_text(
            result.text,
            aggressive=settings.aggressive_normalize,
            digits=settings.normalize_digits,
        )
        if settings.normalize_text
        else result.text
    )
    return text, engine.name, result.confidence


async def _send_document(
    message: Message,
    path: Path,
    filename: str,
    caption: str,
    job: str,
    *,
    attempts: int = 2,
) -> bool:
    """Upload with retries; network timeouts are common on large files."""
    for attempt in range(1, attempts + 1):
        try:
            with path.open("rb") as handle:
                await message.reply_document(
                    document=handle,
                    filename=filename,
                    caption=(caption or "")[:TELEGRAM_CAPTION_LIMIT],
                    parse_mode="HTML" if caption else None,
                    read_timeout=300,
                    write_timeout=300,
                )
            log.info(
                "[job %s] uploaded %s (%s)",
                job,
                filename,
                human_size(path.stat().st_size),
            )
            return True
        except RetryAfter as exc:
            wait = float(getattr(exc, "retry_after", 3)) + 1.0
            log.warning("[job %s] upload rate-limited; waiting %.0fs", job, wait)
            await asyncio.sleep(wait)
        except NetworkError as exc:
            log.warning(
                "[job %s] upload failed (%s), attempt %d/%d",
                job,
                type(exc).__name__,
                attempt,
                attempts,
            )
            if attempt < attempts:
                await asyncio.sleep(2 * attempt)
        except BadRequest as exc:
            log.error("[job %s] upload rejected: %s", job, exc)
            return False
    return False


async def _safe_edit(message: Message, text: str, parse_mode: str | None = "HTML") -> None:
    try:
        await message.edit_text(text[:4000], parse_mode=parse_mode)
    except Exception:
        pass
