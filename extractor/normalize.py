"""Text cleanup tuned for Persian/Arabic-script documents (safe by default).

The pipeline keeps extraction faithful: normalization only fixes artifacts that
PDF extraction and OCR routinely introduce:

* Unicode compatibility forms (``ﻻ`` presentation ligatures from broken text
  layers) via NFKC.
* Tatweel/kashida (``ـ``) padding.
* Arabic letter variants used by OCR for Persian text (``ي`` -> ``ی``,
  ``ك`` -> ``ک``, ``ى`` -> ``ی``).
* ZWNJ (``\\u200c``) left floating next to spaces/line breaks.
* Runs of spaces and blank lines.

Aggressive normalization (ة -> ه, ...) changes spelling and is opt-in.
"""

from __future__ import annotations

import re
import unicodedata

ZWNJ = "\u200c"
TATWEEL = "\u0640"

ARABIC_INDIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ASCII_DIGITS = "0123456789"

_ARABIC_TO_PERSIAN = str.maketrans(
    {
        "ي": "ی",  # ARABIC YEH -> PERSIAN YEH
        "ك": "ک",  # ARABIC KAF -> KEHEH
        "ى": "ی",  # ALEF MAKSURA used as YEH
    }
)

_AGGRESSIVE = str.maketrans(
    {
        "ة": "ه",
        "ۀ": "ه",
    }
)


def _first_strong_direction(text: str) -> str:
    for char in text:
        bidi = unicodedata.bidirectional(char)
        if bidi in ("L", "R", "AL"):
            return bidi
    return ""


def is_rtl_text(text: str) -> bool:
    """True when the first strong-directional character is RTL."""
    return _first_strong_direction(text or "") in ("R", "AL")


def _map_digits(text: str, mode: str) -> str:
    if mode == "persian":
        # Arabic-Indic -> Persian (same values, consistent Persian codepoints)
        return text.translate(str.maketrans(ARABIC_INDIC_DIGITS, PERSIAN_DIGITS))
    if mode == "ascii":
        return text.translate(
            str.maketrans(ARABIC_INDIC_DIGITS + PERSIAN_DIGITS, ASCII_DIGITS * 2)
        )
    return text


def normalize_text(
    text: str,
    *,
    nfkc: bool = True,
    aggressive: bool = False,
    digits: str = "keep",
) -> str:
    """Normalize extracted/OCR text without losing content.

    ``digits``: ``keep`` | ``persian`` (٠->۰) | ``ascii`` (٠/۰->0).
    """
    if not text:
        return ""

    if nfkc:
        # Important for PDFs that expose Arabic presentation forms (ﻼ ﻻ ...)
        text = unicodedata.normalize("NFKC", text)

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace(TATWEEL, "")
    text = text.translate(_ARABIC_TO_PERSIAN)
    if aggressive:
        text = text.translate(_AGGRESSIVE)
    text = _map_digits(text, digits)

    # OCR often leaves a gap before punctuation ("مشتری : شرکت").
    text = re.sub(r"[ \t]+([:;،؛])", r"\1", text)

    # Tidy spaces around ZWNJ but keep meaningful half-spaces.
    text = re.sub(r"[ \t]*\u200c[ \t]*", ZWNJ, text)
    text = text.replace(f"{ZWNJ}\n", "\n").replace(f"\n{ZWNJ}", "\n")

    # Trailing spaces + repeated spaces, keep line structure.
    text = re.sub(r"(?m)[ \t]+$", "", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip("\n")


def count_words(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))
