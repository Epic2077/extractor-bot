"""Tesseract OCR backend (requires the tesseract binary + language data)."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from PIL import Image

from .base import OCREngine, OCRError, OCRResult, OCRUnavailableError, prepare_image

log = logging.getLogger(__name__)


class TesseractEngine(OCREngine):
    name = "tesseract"

    def __init__(
        self,
        languages: list[str],
        *,
        cmd: str | None = None,
        tessdata_dir: str | Path | None = None,
        psm: int = 3,
        preprocess: bool = True,
    ) -> None:
        try:
            import pytesseract
        except ImportError as exc:  # pragma: no cover
            raise OCRUnavailableError(
                "pytesseract is not installed (pip install pytesseract)"
            ) from exc

        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd

        try:
            pytesseract.get_tesseract_version()
        except Exception as exc:
            raise OCRUnavailableError(
                "Tesseract binary not found. Install Tesseract, or set TESSERACT_CMD."
            ) from exc

        self._pt = pytesseract
        self._preprocess = preprocess
        self._lock = threading.Lock()  # pytesseract uses temp files; keep it serial

        list_config = f'--tessdata-dir "{Path(tessdata_dir)}"' if tessdata_dir else ""
        try:
            installed = pytesseract.get_languages(config=list_config)
        except Exception:  # pragma: no cover - listing is best-effort
            installed = []

        requested = [lang for lang in languages if lang]
        if installed:
            usable = [lang for lang in requested if lang in installed]
            self.missing = [lang for lang in requested if lang not in installed]
        else:  # cannot list; trust the config
            usable = requested
            self.missing = []

        if not usable:
            raise OCRUnavailableError(
                "Tesseract has none of the requested languages "
                f"({', '.join(requested) or 'none'}); installed: "
                f"{', '.join(installed) or 'unknown'}. "
                "Run scripts/download_tessdata.py or install tesseract-ocr-fas."
            )

        self._lang = "+".join(usable)
        config = f"--oem 1 --psm {int(psm)}"
        if tessdata_dir:
            config += f' --tessdata-dir "{Path(tessdata_dir)}"'
        self._config = config

        if self.missing:
            log.warning("Tesseract languages not installed: %s", ", ".join(self.missing))

    def languages(self) -> list[str]:
        return self._lang.split("+")

    def ocr(self, image: Image.Image) -> OCRResult:
        prepared = prepare_image(image, self._preprocess)
        try:
            with self._lock:
                text = self._pt.image_to_string(prepared, lang=self._lang, config=self._config)
        except Exception as exc:
            raise OCRError(f"Tesseract failed: {exc}") from exc
        return OCRResult(text=text or "", engine=self.name)
