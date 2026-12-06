"""Environment-driven configuration (12-factor)."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

VALID_ENGINES = {"auto", "tesseract", "easyocr"}
VALID_MODES = {"auto", "always", "never"}
VALID_LANGS = {"en", "fa", "both"}


def _env_str(name: str, default: str = "") -> str:
    return os.getenv(name, default) or default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.getenv(name)
    if raw is None:
        return default
    items = [part.strip() for part in raw.replace("+", ",").split(",") if part.strip()]
    return tuple(items) or default


def _env_digits(name: str, default: str) -> str:
    raw = os.getenv(name, default).strip().lower()
    return raw if raw in {"keep", "persian", "ascii"} else default


@dataclass(frozen=True)
class Settings:
    bot_token: str
    bot_lang: str = "both"

    # OCR
    ocr_engine: str = "auto"
    ocr_strategy: str = "balanced"  # fast | balanced | accuracy
    ocr_mode: str = "auto"
    ocr_min_native_chars: int = 50
    ocr_retry_min_chars: int = 20
    ocr_dpi: int = 300
    tesseract_langs: tuple[str, ...] = ("fas", "eng")
    tesseract_cmd: str | None = None
    tesseract_psm: int = 3
    tessdata_dir: Path | None = None
    easyocr_langs: tuple[str, ...] = ("fa", "en")
    easyocr_gpu: str = "auto"
    easyocr_max_pixels: int = 1_500_000

    # Output
    render_pages: bool = False
    render_dpi: int = 100
    min_image_side: int = 32
    skip_fullpage_images: bool = True
    normalize_text: bool = True
    aggressive_normalize: bool = False
    normalize_digits: str = "persian"
    extract_tables: str = "auto"  # auto | true | false
    keep_raw_text: bool = False
    send_text_copy: bool = True

    # Limits / runtime
    max_pdf_mb: int = 20
    max_upload_mb: int = 45
    max_pages: int = 200
    concurrent_jobs: int = 2
    temp_root: Path = Path(tempfile.gettempdir())
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, *, require_token: bool = True) -> "Settings":
        token = _env_str("BOT_TOKEN").strip()
        if require_token and not token:
            raise RuntimeError(
                "BOT_TOKEN is not set. Copy .env.example to .env and paste the "
                "token from @BotFather."
            )

        ocr_engine = _env_str("OCR_ENGINE", "auto").lower()
        if ocr_engine not in VALID_ENGINES:
            ocr_engine = "auto"

        ocr_mode = _env_str("OCR_MODE", "auto").lower()
        if ocr_mode not in VALID_MODES:
            ocr_mode = "auto"

        ocr_strategy = _env_str("OCR_STRATEGY", "balanced").lower()
        if ocr_strategy not in {"fast", "balanced", "accuracy"}:
            ocr_strategy = "balanced"

        bot_lang = _env_str("BOT_LANG", "both").lower()
        if bot_lang not in VALID_LANGS:
            bot_lang = "both"

        extract_tables = _env_str("EXTRACT_TABLES", "auto").lower()
        if extract_tables not in {"auto", "true", "false"}:
            extract_tables = "auto"

        tessdata_env = _env_str("TESSDATA_DIR").strip()
        if tessdata_env:
            tessdata_dir: Path | None = Path(tessdata_env).expanduser()
        elif Path("tessdata").is_dir():
            tessdata_dir = Path("tessdata")
        else:
            tessdata_dir = None

        tesseract_cmd = _env_str("TESSERACT_CMD").strip() or None
        if not tesseract_cmd and os.name == "nt":
            # The UB Mannheim installer does not add itself to PATH.
            for candidate in (
                r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            ):
                if Path(candidate).is_file():
                    tesseract_cmd = candidate
                    break

        temp_root = Path(_env_str("TEMP_DIR", tempfile.gettempdir())).expanduser()

        return cls(
            bot_token=token,
            bot_lang=bot_lang,
            ocr_engine=ocr_engine,
            ocr_strategy=ocr_strategy,
            ocr_mode=ocr_mode,
            ocr_min_native_chars=max(0, _env_int("OCR_MIN_NATIVE_CHARS", 50)),
            ocr_retry_min_chars=max(0, _env_int("OCR_RETRY_MIN_CHARS", 20)),
            ocr_dpi=max(150, min(600, _env_int("OCR_DPI", 300))),
            tesseract_langs=_env_list("TESSERACT_LANGS", ("fas", "eng")),
            tesseract_cmd=tesseract_cmd,
            tesseract_psm=_env_int("TESSERACT_PSM", 3),
            tessdata_dir=tessdata_dir,
            easyocr_langs=_env_list("EASYOCR_LANGS", ("fa", "en")),
            easyocr_gpu=_env_str("EASYOCR_GPU", "auto").lower(),
            easyocr_max_pixels=max(200_000, _env_int("EASYOCR_MAX_PIXELS", 1_500_000)),
            render_pages=_env_bool("RENDER_PAGES", False),
            render_dpi=max(50, min(300, _env_int("RENDER_DPI", 100))),
            min_image_side=max(1, _env_int("MIN_IMAGE_SIDE", 32)),
            skip_fullpage_images=_env_bool("SKIP_FULLPAGE_IMAGES", True),
            normalize_text=_env_bool("NORMALIZE_TEXT", True),
            aggressive_normalize=_env_bool("AGGRESSIVE_NORMALIZE", False),
            normalize_digits=_env_digits("NORMALIZE_DIGITS", "persian"),
            extract_tables=extract_tables,
            keep_raw_text=_env_bool("KEEP_RAW_TEXT", False),
            send_text_copy=_env_bool("SEND_TEXT_COPY", True),
            max_pdf_mb=max(1, _env_int("MAX_PDF_MB", 20)),
            max_upload_mb=max(1, min(49, _env_int("MAX_UPLOAD_MB", 45))),
            max_pages=max(1, _env_int("MAX_PAGES", 200)),
            concurrent_jobs=max(1, _env_int("CONCURRENT_JOBS", 2)),
            temp_root=temp_root,
            log_level=_env_str("LOG_LEVEL", "INFO").upper(),
        )

    def as_dict(self) -> dict:
        """Safe, JSON-friendly snapshot (never exposes the token)."""
        data = {
            "bot_lang": self.bot_lang,
            "ocr_engine": self.ocr_engine,
            "ocr_strategy": self.ocr_strategy,
            "ocr_mode": self.ocr_mode,
            "ocr_min_native_chars": self.ocr_min_native_chars,
            "ocr_retry_min_chars": self.ocr_retry_min_chars,
            "ocr_dpi": self.ocr_dpi,
            "tesseract_langs": list(self.tesseract_langs),
            "tesseract_psm": self.tesseract_psm,
            "tessdata_dir": str(self.tessdata_dir) if self.tessdata_dir else None,
            "easyocr_langs": list(self.easyocr_langs),
            "easyocr_gpu": self.easyocr_gpu,
            "easyocr_max_pixels": self.easyocr_max_pixels,
            "render_pages": self.render_pages,
            "render_dpi": self.render_dpi,
            "min_image_side": self.min_image_side,
            "skip_fullpage_images": self.skip_fullpage_images,
            "normalize_text": self.normalize_text,
            "aggressive_normalize": self.aggressive_normalize,
            "normalize_digits": self.normalize_digits,
            "extract_tables": self.extract_tables,
            "keep_raw_text": self.keep_raw_text,
            "send_text_copy": self.send_text_copy,
            "max_pdf_mb": self.max_pdf_mb,
            "max_upload_mb": self.max_upload_mb,
            "max_pages": self.max_pages,
            "concurrent_jobs": self.concurrent_jobs,
        }
        return data
