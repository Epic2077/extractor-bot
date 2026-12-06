"""Ordered OCR engine chain with failure recovery and quality re-checks.

* The primary engine handles every page.
* If it cannot start or crashes on a page, the next engine becomes primary.
* With a ``retry_if`` predicate (balanced strategy), results that look weak
  (almost no text) are re-checked by a secondary engine and the longer result
  wins. This keeps normal pages fast while still catching OCR failures.
"""

from __future__ import annotations

import logging
from typing import Callable

from PIL import Image

from .base import OCREngine, OCRError, OCRResult, OCRUnavailableError

log = logging.getLogger(__name__)

EngineBuilder = Callable[[], OCREngine]
RetryPredicate = Callable[[OCRResult], bool]


class FallbackOCREngine(OCREngine):
    def __init__(
        self,
        builders: list[tuple[str, EngineBuilder]],
        retry_if: RetryPredicate | None = None,
    ) -> None:
        self._builders = builders
        self._cache: dict[int, OCREngine] = {}
        self._primary_index = 0
        self._secondary_unavailable = False
        self._retry_if = retry_if
        self.notes: list[str] = []

    @property
    def name(self) -> str:  # type: ignore[override]
        engine = self._cache.get(self._primary_index)
        if engine is not None:
            return engine.name
        if self._primary_index < len(self._builders):
            return self._builders[self._primary_index][0]
        return "auto"

    def _engine_at(self, index: int) -> OCREngine:
        if index in self._cache:
            return self._cache[index]
        label, build = self._builders[index]
        try:
            engine = build()
        except OCRUnavailableError as exc:
            self.notes.append(f"{label} unavailable: {exc}")
            raise
        log.info("OCR engine ready: %s", engine.name)
        self._cache[index] = engine
        return engine

    def _activate_primary(self) -> OCREngine:
        errors: list[str] = []
        while self._primary_index < len(self._builders):
            try:
                return self._engine_at(self._primary_index)
            except OCRUnavailableError as exc:
                errors.append(str(exc))
                self._primary_index += 1
        raise OCRUnavailableError(" | ".join(errors) or "no OCR engine configured")

    def _secondary(self) -> OCREngine | None:
        if self._secondary_unavailable:
            return None
        index = self._primary_index + 1
        while index < len(self._builders):
            try:
                return self._engine_at(index)
            except OCRUnavailableError:
                index += 1
        self._secondary_unavailable = True
        return None

    def languages(self) -> list[str]:
        return self._activate_primary().languages()

    def ocr(self, image: Image.Image) -> OCRResult:
        while True:
            engine = self._activate_primary()
            try:
                result = engine.ocr(image)
                break
            except OCRError as exc:
                message = f"{engine.name} failed on a page: {exc}"
                log.warning(message)
                self.notes.append(message)
                self._primary_index += 1
                if self._primary_index >= len(self._builders):
                    raise OCRError(
                        f"All OCR engines failed on this page. Last error: {exc}"
                    ) from exc

        if (
            self._retry_if is not None
            and not self._secondary_unavailable
            and self._retry_if(result)
        ):
            secondary = self._secondary()
            if secondary is not None and secondary is not engine:
                try:
                    alternative = secondary.ocr(image)
                except OCRError as exc:
                    self._secondary_unavailable = True
                    message = f"{secondary.name} quality re-check failed: {exc}"
                    log.warning(message)
                    self.notes.append(message)
                except Exception as exc:  # pragma: no cover - defensive
                    self._secondary_unavailable = True
                    self.notes.append(f"{secondary.name} quality re-check error: {exc}")
                else:
                    self.notes.append(
                        f"{engine.name} produced only "
                        f"{len(result.text.strip())} chars; re-checked with {secondary.name}"
                    )
                    if len(alternative.text.strip()) > len(result.text.strip()):
                        return alternative

        return result

