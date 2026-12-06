from __future__ import annotations

import unittest

from extractor.normalize import ZWNJ, is_rtl_text, normalize_text


class NormalizeTests(unittest.TestCase):
    def test_arabic_variants_become_persian(self) -> None:
        self.assertEqual(normalize_text("كتاب علي"), "کتاب علی")

    def test_tatweel_removed(self) -> None:
        self.assertEqual(normalize_text("کتـــاب"), "کتاب")

    def test_presentation_form_ligature(self) -> None:
        # U+FEFB (ARABIC LIGATURE LAM WITH ALEF ISOLATED FORM) -> لا
        self.assertEqual(normalize_text("\ufefb"), "لا")

    def test_zwnj_kept_but_spaces_around_it_removed(self) -> None:
        self.assertEqual(normalize_text(f"می {ZWNJ} روم"), f"می{ZWNJ}روم")

    def test_zwnj_at_line_edge_removed(self) -> None:
        self.assertEqual(normalize_text(f"سلام{ZWNJ}\nدنیا"), "سلام\nدنیا")

    def test_blank_lines_collapsed(self) -> None:
        self.assertEqual(normalize_text("a\n\n\n\nb"), "a\n\nb")

    def test_latin_untouched(self) -> None:
        self.assertEqual(normalize_text("Hello   world "), "Hello world")

    def test_crlf_normalized(self) -> None:
        self.assertEqual(normalize_text("a\r\nb\rc"), "a\nb\nc")

    def test_rtl_detection(self) -> None:
        self.assertTrue(is_rtl_text("سلام دنیا"))
        self.assertTrue(is_rtl_text("123 سلام"))
        self.assertFalse(is_rtl_text("hello"))
        self.assertFalse(is_rtl_text(""))

    def test_aggressive_mapping_is_opt_in(self) -> None:
        self.assertEqual(normalize_text("مدرسة"), "مدرسة")
        self.assertEqual(normalize_text("مدرسة", aggressive=True), "مدرسه")

    def test_digits_keep_by_default(self) -> None:
        self.assertEqual(normalize_text("١٢٣"), "١٢٣")

    def test_digits_persian(self) -> None:
        self.assertEqual(normalize_text("١٢٣ ۱۲۳", digits="persian"), "۱۲۳ ۱۲۳")

    def test_digits_ascii(self) -> None:
        self.assertEqual(normalize_text("۱۲۳ ١٢٣", digits="ascii"), "123 123")

    def test_space_before_punctuation_removed(self) -> None:
        self.assertEqual(normalize_text("مشتری : شرکت ، نمونه"), "مشتری: شرکت، نمونه")


if __name__ == "__main__":
    unittest.main()
