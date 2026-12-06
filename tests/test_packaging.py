from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from extractor.models import ExtractedImage, ExtractionResult, PageResult, TableResult
from extractor.packaging import build_zip, write_document_text, write_manifest
from bot.config import Settings


class PackagingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        out_dir = base / "out"
        (out_dir / "pages").mkdir(parents=True)
        (out_dir / "images").mkdir()
        (out_dir / "tables").mkdir()

        page_file = out_dir / "pages" / "page-001.txt"
        page_file.write_text("سلام دنیا", encoding="utf-8")
        image_file = out_dir / "images" / "img-p001-01.png"
        image_file.write_bytes(b"\x89PNG fake")

        self.page = PageResult(
            index=1, text="سلام دنیا", source="native", native_chars=9
        )
        self.image = ExtractedImage(
            name="img-p001-01.png",
            path=image_file,
            page=1,
            width=10,
            height=10,
            xref=7,
            sha256="abc",
        )
        self.table = TableResult(
            page=1, index=1, rows=2, cols=2, csv="a,b\n1,2\n", file="tables/page-001-table-01.csv"
        )
        (out_dir / "tables" / "page-001-table-01.csv").write_text(self.table.csv, encoding="utf-8-sig")

        self.result = ExtractionResult(
            source_name="نمونه.pdf",
            page_count=1,
            processed_pages=1,
            truncated=False,
            pages=[self.page],
            images=[self.image],
            tables=[self.table],
            metadata={"title": "t"},
            engine="easyocr",
            engine_languages=["fa", "en"],
            warnings=[],
            output_dir=out_dir,
        )
        self.settings = Settings(bot_token="")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_document_text_has_page_markers(self) -> None:
        path = write_document_text(self.result)
        content = path.read_text(encoding="utf-8")
        self.assertIn("===== Page 1 [native] =====", content)
        self.assertIn("سلام دنیا", content)

    def test_manifest_is_utf8_json(self) -> None:
        path = write_manifest(self.result, self.settings)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["pages"]["processed"], 1)
        self.assertEqual(data["counts"]["images"], 1)
        self.assertEqual(data["ocr"]["engine"], "easyocr")
        self.assertNotIn("bot_token", data["options"])

    def test_full_zip_contains_binary(self) -> None:
        write_document_text(self.result)
        write_manifest(self.result, self.settings)
        zip_path = build_zip(self.result)
        with zipfile.ZipFile(zip_path) as archive:
            names = archive.namelist()
        self.assertTrue(any("document.txt" in name for name in names))
        self.assertTrue(any("images/img-p001-01.png" in name for name in names))

    def test_text_only_zip_excludes_binary(self) -> None:
        write_document_text(self.result)
        write_manifest(self.result, self.settings)
        zip_path = build_zip(self.result, include_binary=False, archive_name="x-text")
        with zipfile.ZipFile(zip_path) as archive:
            names = archive.namelist()
        self.assertFalse(any("/images/" in name for name in names))
        self.assertTrue(any("document.txt" in name for name in names))


if __name__ == "__main__":
    unittest.main()
