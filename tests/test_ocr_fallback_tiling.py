from __future__ import annotations

import unittest

import numpy as np

from extractor.ocr.base import OCREngine, OCRError, OCRResult, OCRUnavailableError
from extractor.ocr.fallback import FallbackOCREngine
from extractor.ocr.tiling import overlap_prefix, tile_bounds


class TilingTests(unittest.TestCase):
    def test_bounds_cover_image_and_respect_budget(self) -> None:
        gray = np.full((1000, 500), 255, dtype=np.uint8)
        bounds = tile_bounds(gray, max_pixels=100_000)  # target height 200
        self.assertEqual(bounds[0][0], 0)
        self.assertEqual(bounds[-1][1], 1000)
        for (top, bottom), (next_top, _) in zip(bounds, bounds[1:]):
            self.assertEqual(bottom, next_top)  # contiguous
            self.assertGreater(bottom, top)
            self.assertLessEqual(bottom - top, 200)

    def test_dark_text_rows_do_not_break_coverage(self) -> None:
        gray = np.full((800, 400), 255, dtype=np.uint8)
        gray[::40] = 0  # text-like dark scanlines
        bounds = tile_bounds(gray, max_pixels=80_000)
        self.assertEqual(bounds[0][0], 0)
        self.assertEqual(bounds[-1][1], 800)

    def test_small_image_single_tile(self) -> None:
        gray = np.full((100, 100), 255, dtype=np.uint8)
        self.assertEqual(tile_bounds(gray, max_pixels=1_000_000), [(0, 100)])

    def test_overlap_prefix(self) -> None:
        self.assertEqual(overlap_prefix(["a", "b"], ["b", "c"]), 1)
        self.assertEqual(overlap_prefix(["a", "b"], ["x", "y"]), 0)
        self.assertEqual(overlap_prefix(["a", "b", "c"], ["b", "c"], max_check=2), 2)
        self.assertEqual(overlap_prefix([], ["a"]), 0)


class _FakeEngine(OCREngine):
    def __init__(self, name: str, *, fail: bool = False, text: str = "ok") -> None:
        self.name = name
        self.fail = fail
        self.text = text

    def languages(self) -> list[str]:
        return ["xx"]

    def ocr(self, image) -> OCRResult:
        if self.fail:
            raise OCRError(f"{self.name} exploded")
        return OCRResult(text=self.text, confidence=90.0, engine=self.name)


def _builder(
    name: str, *, fail: bool = False, unavailable: bool = False, text: str = "ok"
):
    def build():
        if unavailable:
            raise OCRUnavailableError(f"{name} not installed")
        return _FakeEngine(name, fail=fail, text=text)

    return build


class FallbackTests(unittest.TestCase):
    def test_skips_unavailable_engine(self) -> None:
        engine = FallbackOCREngine(
            [("a", _builder("a", unavailable=True)), ("b", _builder("b"))]
        )
        result = engine.ocr(object())
        self.assertEqual(result.text, "ok")
        self.assertEqual(engine.name, "b")
        self.assertEqual(engine.languages(), ["xx"])

    def test_falls_back_after_runtime_failure(self) -> None:
        engine = FallbackOCREngine(
            [("a", _builder("a", fail=True)), ("b", _builder("b"))]
        )
        result = engine.ocr(object())
        self.assertEqual(result.engine, "b")
        self.assertTrue(any("a exploded" in note for note in engine.notes))

    def test_raises_when_all_fail(self) -> None:
        engine = FallbackOCREngine(
            [("a", _builder("a", fail=True)), ("b", _builder("b", fail=True))]
        )
        with self.assertRaises(OCRError):
            engine.ocr(object())

    def test_weak_result_is_rechecked_and_longer_wins(self) -> None:
        engine = FallbackOCREngine(
            [
                ("tess", _builder("tess", text="ok")),
                ("easy", _builder("easy", text="a much longer OCR result")),
            ],
            retry_if=lambda result: len(result.text.strip()) < 10,
        )
        result = engine.ocr(object())
        self.assertEqual(result.engine, "easy")
        self.assertEqual(result.text, "a much longer OCR result")
        self.assertTrue(any("re-checked" in note for note in engine.notes))

    def test_weak_result_kept_when_recheck_fails(self) -> None:
        engine = FallbackOCREngine(
            [
                ("tess", _builder("tess", text="ok")),
                ("easy", _builder("easy", fail=True)),
            ],
            retry_if=lambda result: len(result.text.strip()) < 10,
        )
        result = engine.ocr(object())
        self.assertEqual(result.engine, "tess")
        self.assertEqual(result.text, "ok")

    def test_strong_result_is_not_rechecked(self) -> None:
        engine = FallbackOCREngine(
            [
                ("tess", _builder("tess", text="long enough text here")),
                ("easy", _builder("easy", text="different text")),
            ],
            retry_if=lambda result: len(result.text.strip()) < 10,
        )
        result = engine.ocr(object())
        self.assertEqual(result.engine, "tess")

    def test_raises_when_none_available(self) -> None:
        engine = FallbackOCREngine(
            [("a", _builder("a", unavailable=True)), ("b", _builder("b", unavailable=True))]
        )
        with self.assertRaises(OCRUnavailableError):
            engine.ocr(object())


if __name__ == "__main__":
    unittest.main()
