"""OCR engine interface + shared image preparation."""

from __future__ import annotations

import abc
from dataclasses import dataclass

from PIL import Image, ImageOps


class OCRUnavailableError(RuntimeError):
    """The engine cannot be used at all (not installed / no language data)."""


class OCRError(RuntimeError):
    """The engine is installed but failed on a specific image."""


@dataclass
class OCRResult:
    text: str
    confidence: float | None = None  # 0..100 when the engine reports it
    engine: str = ""


class OCREngine(abc.ABC):
    name: str = "base"

    @abc.abstractmethod
    def languages(self) -> list[str]:
        """Language identifiers actually in use."""

    @abc.abstractmethod
    def ocr(self, image: Image.Image) -> OCRResult:
        """Run OCR on a full-page image."""


def prepare_image(image: Image.Image, preprocess: bool) -> Image.Image:
    """Normalize mode/orientation; optional grayscale+autocontrast for OCR."""
    image = ImageOps.exif_transpose(image)
    if image.mode not in ("RGB", "L"):
        image = image.convert("RGB")
    if not preprocess:
        return image
    gray = image.convert("L")
    return ImageOps.autocontrast(gray, cutoff=0)
