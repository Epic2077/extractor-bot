"""End-to-end pipeline check without Telegram.

Generates a two-page PDF (one real text page, one "screenshot" page whose text
only exists as pixels) and runs the full extraction + packaging flow.

    python scripts/smoke_test.py

If no OCR engine is installed the screenshot page is reported as skipped —
the rest of the pipeline is still verified.
"""

from __future__ import annotations

import logging
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from bot.config import Settings  # noqa: E402
from extractor.packaging import build_zip, write_document_text, write_manifest  # noqa: E402
from extractor.pdf import fitz  # noqa: E402
from extractor.pipeline import extract_pdf  # noqa: E402

SAMPLE_TEXT = (
    "Sample invoice\n\n"
    "Customer: ACME Trading\n"
    "Invoice no: 42\n"
    "Total: 123.45 USD"
)


def _font(size: int) -> ImageFont.ImageFont:
    for candidate in ("arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def make_sample_pdf(path: Path) -> None:
    document = fitz.open()

    page1 = document.new_page()  # A4
    page1.insert_text((72, 100), SAMPLE_TEXT, fontsize=16)

    # A page that only exists as a bitmap, like a screenshot-only PDF.
    width, height = 1700, 2200
    bitmap = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(bitmap)
    draw.text(
        (120, 180),
        "Scanned page simulation\n\n"
        "This text exists only as pixels.\n"
        "OCR should recover it.",
        fill="black",
        font=_font(56),
    )
    image_path = path.parent / "scanned-page.jpg"
    bitmap.save(image_path, quality=85)

    page2 = document.new_page()
    page2.insert_image(page2.rect, filename=str(image_path))

    document.save(str(path))
    document.close()


def main() -> int:
    load_dotenv()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    settings = Settings.from_env(require_token=False)

    with tempfile.TemporaryDirectory(prefix="pdfx-smoke-") as tmp:
        workdir = Path(tmp)
        pdf_path = workdir / "sample.pdf"
        make_sample_pdf(pdf_path)
        print(f"sample PDF: {pdf_path} ({pdf_path.stat().st_size} bytes)")

        def progress(done: int, total: int, source: str) -> None:
            print(f"  page {done}/{total} -> {source}")

        result = extract_pdf(pdf_path, settings, workdir, progress, job_id="smoke")

        write_document_text(result)
        write_manifest(result, settings)
        zip_path = build_zip(result)
        text_path = result.output_dir / "document.txt"

        print("\n--- summary ---")
        print(f"pages: {result.processed_pages} (native={result.native_pages}, ocr={result.ocr_pages})")
        print(f"images: {len(result.images)}  tables: {len(result.tables)}")
        print(f"ocr engine: {result.engine} {result.engine_languages}")
        print(f"warnings: {result.warnings}")
        print(f"zip: {zip_path} ({zip_path.stat().st_size} bytes)")
        print("\n--- document.txt ---")
        print(text_path.read_text(encoding="utf-8"))

        files = sorted(p.relative_to(result.output_dir).as_posix() for p in result.output_dir.rglob("*") if p.is_file())
        print("--- output files ---")
        for name in files:
            print(f"  {name}")

        first_page = result.pages[0]
        if SAMPLE_TEXT.splitlines()[0] not in first_page.text:
            print("\nFAIL: native text was not extracted from page 1", file=sys.stderr)
            return 1

        if result.engine is None:
            print(
                "\nOCR: SKIPPED (no OCR engine available). "
                "Install EasyOCR or Tesseract to verify the screenshot page.",
            )
        elif "pixels" not in result.pages[1].text.lower():
            print("\nFAIL: OCR did not recover the bitmap page", file=sys.stderr)
            return 1
        else:
            print("\nOCR: OK — screenshot page recovered.")

        print("\nSmoke test passed.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
