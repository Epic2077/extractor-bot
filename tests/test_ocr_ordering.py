from __future__ import annotations

import unittest

from extractor.ocr.easyocr_engine import EasyOCREngine


def box(left: float, right: float, text: str, top: float = 10.0, bottom: float = 30.0) -> dict:
    return {
        "left": left,
        "right": right,
        "top": top,
        "bottom": bottom,
        "height": bottom - top,
        "text": text,
        "confidence": 0.9,
    }


class LineOrderingTests(unittest.TestCase):
    def test_ltr_words_are_left_to_right(self) -> None:
        items = [box(220, 300, "world"), box(100, 200, "Hello")]
        self.assertEqual(EasyOCREngine._group_lines(items), ["Hello world"])

    def test_rtl_words_are_right_to_left(self) -> None:
        # Physical layout: "سلام" is the rightmost box, "دنیا" the leftmost.
        items = [box(100, 200, "دنیا"), box(220, 320, "سلام")]
        self.assertEqual(EasyOCREngine._group_lines(items), ["سلام دنیا"])

    def test_rows_are_top_to_bottom(self) -> None:
        items = [box(100, 200, "second", top=60, bottom=80), box(100, 200, "first", top=10, bottom=30)]
        self.assertEqual(EasyOCREngine._group_lines(items), ["first", "second"])

    def test_empty_input(self) -> None:
        self.assertEqual(EasyOCREngine._group_lines([]), [])


if __name__ == "__main__":
    unittest.main()
