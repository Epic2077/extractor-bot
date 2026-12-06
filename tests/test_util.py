from __future__ import annotations

import unittest

from extractor.util import human_size, sanitize_filename


class UtilTests(unittest.TestCase):
    def test_persian_name_preserved(self) -> None:
        self.assertEqual(sanitize_filename("گزارش سالانه"), "گزارش_سالانه")

    def test_illegal_chars_replaced(self) -> None:
        self.assertEqual(sanitize_filename('a<b>c:d/e'), "a_b_c_d_e")

    def test_empty_uses_fallback(self) -> None:
        self.assertEqual(sanitize_filename("   "), "document")
        self.assertEqual(sanitize_filename("..."), "document")

    def test_length_capped(self) -> None:
        self.assertLessEqual(len(sanitize_filename("x" * 500)), 80)

    def test_human_size(self) -> None:
        self.assertEqual(human_size(512), "512 B")
        self.assertEqual(human_size(1536), "1.5 KB")


if __name__ == "__main__":
    unittest.main()
