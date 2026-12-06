"""Application wiring and entry point."""

from __future__ import annotations

import asyncio
import logging
from functools import partial

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from .config import Settings
from .handlers import (
    cmd_settings,
    cmd_start,
    handle_document,
    handle_photo,
    handle_text,
)

log = logging.getLogger(__name__)

# Third-party loggers that drown out useful bot logs at INFO.
_NOISY_LOGGERS = (
    "httpx",
    "httpcore",
    "httpcore.http11",
    "httpcore.connection",
    "PIL",
    "pymupdf",
)


def _configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


async def _post_init(application: Application) -> None:
    me = await application.bot.get_me()
    log.info("Bot running as @%s", me.username)


async def _error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("Unhandled update error", exc_info=context.error)


def build_application(settings: Settings) -> Application:
    semaphore = asyncio.Semaphore(settings.concurrent_jobs)

    application = (
        Application.builder()
        .token(settings.bot_token)
        .concurrent_updates(True)
        .connect_timeout(30)
        .read_timeout(300)
        .write_timeout(600)
        .media_write_timeout(600)
        .post_init(_post_init)
        .build()
    )

    application.add_handler(
        CommandHandler(
            ["start", "help"],
            partial(cmd_start, settings=settings),
        )
    )
    application.add_handler(
        CommandHandler("settings", partial(cmd_settings, settings=settings))
    )
    application.add_handler(
        MessageHandler(
            filters.Document.ALL,
            partial(handle_document, settings=settings, semaphore=semaphore),
        )
    )
    application.add_handler(
        MessageHandler(
            filters.PHOTO,
            partial(handle_photo, settings=settings, semaphore=semaphore),
        )
    )
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            partial(handle_text, settings=settings),
        )
    )
    application.add_error_handler(_error_handler)
    return application


def main() -> None:
    load_dotenv()
    _configure_logging("INFO")
    settings = Settings.from_env(require_token=True)
    logging.getLogger().setLevel(getattr(logging, settings.log_level, logging.INFO))

    settings.temp_root.mkdir(parents=True, exist_ok=True)

    log.info(
        "Starting extractor bot | OCR engine=%s strategy=%s mode=%s "
        "tesseract langs=%s easyocr langs=%s render_pages=%s",
        settings.ocr_engine,
        settings.ocr_strategy,
        settings.ocr_mode,
        ",".join(settings.tesseract_langs),
        ",".join(settings.easyocr_langs),
        settings.render_pages,
    )
    application = build_application(settings)
    application.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
    )


if __name__ == "__main__":  # pragma: no cover
    main()
