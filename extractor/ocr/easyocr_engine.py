"""EasyOCR backend: strong Persian/Arabic accuracy, pure pip install."""

from __future__ import annotations

import logging
import threading
import unicodedata

import numpy as np
from PIL import Image

from .base import OCREngine, OCRError, OCRResult, OCRUnavailableError, prepare_image
from .tiling import overlap_prefix, tile_bounds

log = logging.getLogger(__name__)

DEFAULT_MAX_PIXELS = 1_500_000


class EasyOCREngine(OCREngine):
    name = "easyocr"

    def __init__(
        self,
        languages: list[str],
        *,
        gpu: str = "auto",
        preprocess: bool = False,
        max_pixels: int = DEFAULT_MAX_PIXELS,
    ) -> None:
        try:
            import easyocr
        except ImportError as exc:
            raise OCRUnavailableError(
                "easyocr is not installed (pip install -r requirements-easyocr.txt)"
            ) from exc

        if gpu == "auto":
            try:
                import torch

                use_gpu = bool(torch.cuda.is_available())
            except Exception:  # pragma: no cover
                use_gpu = False
        else:
            use_gpu = gpu == "true"

        try:
            # First call downloads detector/recognizer weights (~100 MB).
            self._reader = easyocr.Reader(list(languages), gpu=use_gpu, verbose=False)
        except Exception as exc:
            raise OCRUnavailableError(f"EasyOCR initialization failed: {exc}") from exc

        self._languages = list(languages)
        self._preprocess = preprocess
        self._max_pixels = max(200_000, int(max_pixels))
        self._lock = threading.Lock()  # Reader is not thread-safe

    def languages(self) -> list[str]:
        return list(self._languages)

    def ocr(self, image: Image.Image) -> OCRResult:
        prepared = prepare_image(image, self._preprocess)
        if prepared.width * prepared.height <= self._max_pixels:
            return self._ocr_once(prepared)
        return self._ocr_tiled(prepared)

    def _ocr_once(self, image: Image.Image) -> OCRResult:
        array = np.array(image.convert("RGB"))
        try:
            with self._lock:
                raw = self._reader.readtext(array)
        except Exception as exc:
            raise OCRError(f"EasyOCR failed: {exc}") from exc

        items = []
        for entry in raw or []:
            if not entry or len(entry) < 3:
                continue
            bbox, text, confidence = entry[0], str(entry[1]), float(entry[2])
            if not text.strip():
                continue
            try:
                xs = [float(point[0]) for point in bbox]
                ys = [float(point[1]) for point in bbox]
            except Exception:
                continue
            items.append(
                {
                    "left": min(xs),
                    "right": max(xs),
                    "top": min(ys),
                    "bottom": max(ys),
                    "height": max(1.0, max(ys) - min(ys)),
                    "text": text.strip(),
                    "confidence": confidence,
                }
            )

        lines = self._group_lines(items)
        confidences = [item["confidence"] for item in items]
        average = 100.0 * sum(confidences) / len(confidences) if confidences else None
        return OCRResult(text="\n".join(lines), confidence=average, engine=self.name)

    def _ocr_tiled(self, image: Image.Image) -> OCRResult:
        """OCR a large page in bounded-memory horizontal strips."""
        gray = np.asarray(image.convert("L"), dtype=np.uint8)
        bounds = tile_bounds(gray, self._max_pixels)
        log.info(
            "EasyOCR tiling: %dx%d px into %d strips",
            image.width,
            image.height,
            len(bounds),
        )

        all_lines: list[str] = []
        weighted: list[tuple[float, int]] = []
        for top, bottom in bounds:
            strip = image.crop((0, top, image.width, bottom))
            result = self._ocr_once(strip)
            lines = [line for line in result.text.splitlines() if line.strip()]
            if all_lines:
                skip = overlap_prefix(all_lines, lines)
                lines = lines[skip:]
            all_lines.extend(lines)
            if result.confidence is not None:
                weighted.append((result.confidence, max(1, len(result.text))))

        confidence = None
        if weighted:
            total_weight = sum(weight for _, weight in weighted)
            confidence = sum(conf * weight for conf, weight in weighted) / total_weight
        return OCRResult(text="\n".join(all_lines), confidence=confidence, engine=self.name)

    @staticmethod
    def _group_lines(items: list[dict]) -> list[str]:
        """Group EasyOCR boxes into visual lines, ordered for RTL or LTR."""
        if not items:
            return []

        groups: list[list[dict]] = []
        for item in sorted(items, key=lambda entry: (entry["top"], entry["left"])):
            best_group = None
            best_overlap = 0.0
            for group in groups:
                reference = group[0]
                overlap = min(reference["bottom"], item["bottom"]) - max(
                    reference["top"], item["top"]
                )
                ratio = overlap / min(reference["height"], item["height"])
                if ratio > 0.5 and ratio > best_overlap:
                    best_group, best_overlap = group, ratio
            if best_group is None:
                groups.append([item])
            else:
                best_group.append(item)

        lines: list[str] = []
        for group in groups:
            joined = " ".join(entry["text"] for entry in group)
            rtl_letters = sum(
                1 for char in joined if unicodedata.bidirectional(char) in ("R", "AL")
            )
            latin_letters = sum(1 for char in joined if unicodedata.bidirectional(char) == "L")
            is_rtl = rtl_letters > latin_letters
            ordered = sorted(group, key=lambda entry: -entry["right"] if is_rtl else entry["left"])
            lines.append(" ".join(entry["text"] for entry in ordered))
        return lines
