"""PyMuPDF import shim (new package name first, legacy fallback)."""

try:  # PyMuPDF >= 1.24.3
    import pymupdf as fitz
except ImportError:  # pragma: no cover - older PyMuPDF
    import fitz  # type: ignore[no-redef]

__all__ = ["fitz"]
