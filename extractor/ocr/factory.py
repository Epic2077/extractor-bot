"""Pick the best available OCR backend for the current settings."""

from __future__ import annotations

import logging

from .base import OCREngine
from .easyocr_engine import EasyOCREngine
from .fallback import FallbackOCREngine
from .tesseract_engine import TesseractEngine

log = logging.getLogger(__name__)


def _easyocr_factory(settings):
    return lambda: EasyOCREngine(
        list(settings.easyocr_langs),
        gpu=getattr(settings, "easyocr_gpu", "auto"),
        max_pixels=int(getattr(settings, "easyocr_max_pixels", 1_500_000)),
    )


def _tesseract_factory(settings):
    return lambda: TesseractEngine(
        list(settings.tesseract_langs),
        cmd=getattr(settings, "tesseract_cmd", None),
        tessdata_dir=getattr(settings, "tessdata_dir", None),
        psm=int(getattr(settings, "tesseract_psm", 3)),
    )


def create_engine(settings) -> OCREngine:
    """Create an OCR engine chain for the current settings.

    ``OCR_ENGINE`` explicitly forces one engine. With ``auto`` the
    ``OCR_STRATEGY`` decides:

    * ``fast``     Tesseract first, EasyOCR only if Tesseract cannot run.
    * ``balanced`` (default) Tesseract first; if a page yields almost no text,
      re-check that page with EasyOCR and keep the longer result.
    * ``accuracy`` EasyOCR first, Tesseract as the safety net.
    """
    configured = (getattr(settings, "ocr_engine", "auto") or "auto").lower()
    easy = _easyocr_factory(settings)
    tess = _tesseract_factory(settings)

    if configured == "easyocr":
        return easy()
    if configured == "tesseract":
        return tess()

    strategy = (getattr(settings, "ocr_strategy", "balanced") or "balanced").lower()
    if strategy == "accuracy":
        return FallbackOCREngine([("easyocr", easy), ("tesseract", tess)])

    retry_min = int(getattr(settings, "ocr_retry_min_chars", 20))
    if strategy == "fast":
        return FallbackOCREngine([("tesseract", tess), ("easyocr", easy)])

    return FallbackOCREngine(
        [("tesseract", tess), ("easyocr", easy)],
        retry_if=lambda result: len(result.text.strip()) < retry_min,
    )
