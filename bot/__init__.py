"""Bot-extraction package."""

import logging

# PyMuPDF's SWIG bindings print warnings to stderr; keep logs sane.
logging.getLogger("pymupdf").setLevel(logging.ERROR)
