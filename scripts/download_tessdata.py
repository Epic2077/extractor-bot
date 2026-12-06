"""Download Tesseract language data locally (no admin install needed).

Usage:
    python scripts/download_tessdata.py                 # fas + eng, tessdata_best
    python scripts/download_tessdata.py --langs fas eng ara
    python scripts/download_tessdata.py --dest tessdata

Tesseract itself still has to be installed:
  Windows: https://github.com/UB-Mannheim/tesseract/wiki
  macOS:   brew install tesseract tesseract-lang
  Linux:   apt install tesseract-ocr tesseract-ocr-fas
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

VARIANTS = {
    "best": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/{lang}.traineddata",
    "fast": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/{lang}.traineddata",
}


def download(lang: str, dest: Path, variant: str) -> None:
    url = VARIANTS[variant].format(lang=lang)
    target = dest / f"{lang}.traineddata"
    print(f"→ {lang}: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "extractor-bot/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    target.write_bytes(data)
    print(f"  saved {target} ({len(data) / 1024 / 1024:.1f} MB)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--langs", nargs="+", default=["fas", "eng"])
    parser.add_argument("--dest", type=Path, default=Path("tessdata"))
    parser.add_argument("--variant", choices=sorted(VARIANTS), default="best")
    args = parser.parse_args()

    args.dest.mkdir(parents=True, exist_ok=True)
    failures = 0
    for lang in args.langs:
        try:
            download(lang, args.dest, args.variant)
        except Exception as exc:  # noqa: BLE001 - report and continue
            failures += 1
            print(f"  ✗ {lang}: {exc}", file=sys.stderr)

    if failures:
        print(f"{failures} language(s) failed to download.", file=sys.stderr)
        return 1
    print(f"\nDone. Data in {args.dest.resolve()} — the bot picks it up automatically.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
