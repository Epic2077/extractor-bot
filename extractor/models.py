"""Data models shared across the extraction pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ExtractedImage:
    name: str
    path: Path
    page: int
    width: int
    height: int
    xref: int
    colorspace: str | None = None
    sha256: str = ""


@dataclass
class TableResult:
    page: int
    index: int
    rows: int
    cols: int
    csv: str
    file: str = ""


@dataclass
class PageResult:
    index: int
    text: str = ""
    source: str = "empty"  # native | ocr | hybrid | empty
    native_chars: int = 0
    ocr_chars: int = 0
    image_coverage: float = 0.0
    warnings: list[str] = field(default_factory=list)


@dataclass
class ExtractionResult:
    source_name: str
    page_count: int
    processed_pages: int
    truncated: bool
    pages: list[PageResult]
    images: list[ExtractedImage]
    tables: list[TableResult]
    metadata: dict
    engine: str | None
    engine_languages: list[str]
    warnings: list[str]
    output_dir: Path

    @property
    def ocr_pages(self) -> int:
        return sum(1 for p in self.pages if p.source in ("ocr", "hybrid"))

    @property
    def native_pages(self) -> int:
        return sum(1 for p in self.pages if p.source == "native")

    @property
    def empty_pages(self) -> int:
        return sum(1 for p in self.pages if p.source == "empty")
