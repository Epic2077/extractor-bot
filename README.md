# PDF Extractor Bot

Telegram bot that takes a PDF and extracts **everything** from it:

- **Text** from the native PDF text layer (lossless, reading order preserved), with **OCR fallback per page** for scanned pages and screenshot-only PDFs.
- **Images** embedded in the PDF, deduplicated and filtered, saved without re-encoding when possible.
- **Tables** detected in the PDF, exported as CSV (Excel-friendly UTF-8 BOM).
- **Optional page renders** at 100 DPI (`RENDER_PAGES=true`) as a visual reference.
- **Metadata** and a machine-readable `manifest.json`.

Persian/Farsi and English are the primary targets; any language supported by the installed OCR data works.

You send a PDF → you get a ZIP. You can also send a photo/screenshot → you get the OCR text.

**Speed vs accuracy:** the default `OCR_STRATEGY=balanced` runs fast Tesseract first and only re-checks pages with almost no text using EasyOCR. Set `OCR_STRATEGY=accuracy` when maximum Persian OCR quality matters more than CPU time. Logs show per-page engine, character counts and timings.

**Reliability:** EasyOCR pages are processed in memory-bounded tiles, and the engine chain survives initialization failures or per-page crashes (e.g. out of memory) by switching engines automatically. Failures are recorded in `manifest.json`.

---

## How accuracy is achieved

| Stage             | What happens                                                                                                                                                     | Why it matters                                                                                                                                                                |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Native text layer | PyMuPDF `get_text("text", sort=True)`                                                                                                                            | Exact characters, no OCR errors, correct block order for multi-column layouts                                                                                                 |
| OCR decision      | `OCR_MODE=auto` OCRs a page only when its text layer has `< OCR_MIN_NATIVE_CHARS` characters                                                                     | Screenshot pages get OCR; text pages keep perfect fidelity                                                                                                                    |
| OCR render        | Pages rasterized at `OCR_DPI=300`                                                                                                                                | Tesseract/EasyOCR accuracy peaks at 300 DPI                                                                                                                                   |
| OCR engines       | `OCR_STRATEGY=balanced` (default): Tesseract first, EasyOCR re-check for near-empty pages. `accuracy`: EasyOCR first, Tesseract fallback. `fast`: Tesseract only | Tesseract is roughly 1–4 s/page on CPU; EasyOCR handles Persian screenshots better but is much slower on CPU. The strategy lets you choose the trade-off without editing code |
| Text cleanup      | NFKC (repairs Arabic presentation forms like `ﻻ`), Arabic→Persian letters (`ي→ی`, `ك→ک`), tatweel removal, ZWNJ tidy-up, Arabic-Indic digits → Persian digits    | Fixes the artifacts that PDF extraction and OCR introduce in Persian text **without changing content**                                                                        |
| RTL ordering      | EasyOCR boxes are grouped into lines and ordered right-to-left when the line is Persian                                                                          | Prevents reversed word order on scanned Persian pages                                                                                                                         |

For a text-layer page nothing is altered. For OCR pages the raw and normalized text are both recoverable (`KEEP_RAW_TEXT=true` writes `.raw.txt` files next to each page).

```mermaid
flowchart LR
    A[PDF upload] --> B{PyMuPDF}
    B -->|text layer| C[Native text]
    B -->|images| D[Embedded images<br/>dedupe + filter]
    B -->|tables| E[CSV]
    C --> F{text layer<br/>too short?}
    F -->|yes| G[Render page 300 DPI]
    G --> H[OCR: EasyOCR / Tesseract]
    H --> I[Normalize<br/>Persian + Unicode]
    C --> J[document.txt]
    I --> J
    D --> K[(ZIP)]
    E --> K
    J --> K
    B --> L[Page renders 100 DPI]
    L --> K
```

---

## Output layout

```
report-extracted.zip
└── report/
    ├── document.txt                  # all text, page markers: ===== Page 3 [ocr] =====
    ├── manifest.json                 # per-page stats, warnings, image/table index, metadata
    ├── pages/page-001.txt            # per-page text (page-001.raw.txt if KEEP_RAW_TEXT)
    ├── images/img-p003-01.png        # deduped embedded images
    ├── tables/page-002-table-01.csv  # detected tables
    └── renders/page-001.png          # full-page renders
```

If the ZIP would exceed Telegram's 50 MB upload limit, the bot automatically sends a text/tables-only ZIP and says so in the caption.

---

## Quick start

Requires **Python 3.10+**.

```bash
git clone <this repo> && cd extractor-bot

python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 1. Get a bot token

Talk to [@BotFather](https://t.me/BotFather) → `/newbot` → copy the token.

```bash
cp .env.example .env      # Windows: copy .env.example .env
# put BOT_TOKEN=... in .env
```

### 2. Add an OCR engine (needed for scanned/screenshot PDFs)

**Option A — EasyOCR (recommended for Persian accuracy, no system install):**

```bash
pip install -r requirements-easyocr.txt
```

First OCR run downloads ~100 MB of models. `EASYOCR_LANGS=fa,en` by default.

**Option B — Tesseract:**

1. Install the binary:
   - Windows: [UB Mannheim build](https://github.com/UB-Mannheim/tesseract/wiki) (or `winget install UB-Mannheim.TesseractOCR`)
   - macOS: `brew install tesseract tesseract-lang`
   - Debian/Ubuntu: `sudo apt install tesseract-ocr tesseract-ocr-fas tesseract-ocr-eng`
2. Persian + English language data:
   - Linux/macOS with `tesseract-lang`: already included.
   - Otherwise run: `python scripts/download_tessdata.py` (downloads `fas` + `eng` into `./tessdata`, which the bot auto-detects).
3. If the binary is not on `PATH`, set `TESSERACT_CMD` (e.g. `C:\Program Files\Tesseract-OCR\tesseract.exe`).

With `OCR_ENGINE=auto` the bot tries EasyOCR first, then Tesseract. Set `OCR_ENGINE=tesseract` or `easyocr` to force one.

### 3. Run

```bash
python main.py
```

Then send the bot a PDF.

### Docker (Tesseract with Persian data preinstalled)

```bash
docker build -t extractor-bot .
docker run --rm -e BOT_TOKEN=... extractor-bot
```

---

## Configuration

All settings live in `.env` / environment variables (see `.env.example`).

| Variable                      | Default         | Meaning                                                                                           |
| ----------------------------- | --------------- | ------------------------------------------------------------------------------------------------- |
| `BOT_TOKEN`                   | —               | Telegram bot token (required)                                                                     |
| `BOT_LANG`                    | `both`          | Message language: `en`, `fa`, `both`                                                              |
| `OCR_ENGINE`                  | `auto`          | `auto` \| `tesseract` \| `easyocr`                                                                |
| `OCR_STRATEGY`                | `balanced`      | `fast` (Tesseract only) \| `balanced` (Tesseract, EasyOCR re-check) \| `accuracy` (EasyOCR first) |
| `OCR_MODE`                    | `auto`          | `auto` (only weak-text pages) \| `always` (every page) \| `never`                                 |
| `OCR_MIN_NATIVE_CHARS`        | `50`            | Pages with fewer native chars are OCRed                                                           |
| `OCR_RETRY_MIN_CHARS`         | `20`            | In `balanced`, pages with less OCR text are re-checked with EasyOCR                               |
| `OCR_DPI`                     | `300`           | Page raster resolution for OCR                                                                    |
| `TESSERACT_LANGS`             | `fas+eng`       | Tesseract language codes                                                                          |
| `TESSERACT_CMD`               | —               | Path to the Tesseract binary                                                                      |
| `TESSERACT_PSM`               | `3`             | Page segmentation mode                                                                            |
| `TESSDATA_DIR`                | auto            | Custom tessdata folder (auto-detects `./tessdata`)                                                |
| `EASYOCR_LANGS`               | `fa,en`         | EasyOCR language codes                                                                            |
| `EASYOCR_GPU`                 | `auto`          | `auto` \| `true` \| `false`                                                                       |
| `EASYOCR_MAX_PIXELS`          | `1500000`       | Pages are OCRed in strips of at most this many pixels (memory safety); lower on <=2 GB servers    |
| `RENDER_PAGES` / `RENDER_DPI` | `false` / `100` | Save a PNG per page (adds time and upload size)                                                   |
| `MIN_IMAGE_SIDE`              | `32`            | Skip embedded images smaller than this (px)                                                       |
| `SKIP_FULLPAGE_IMAGES`        | `true`          | Don't duplicate full-page images (page render covers them)                                        |
| `NORMALIZE_TEXT`              | `true`          | Persian/Unicode cleanup (safe, non-destructive)                                                   |
| `AGGRESSIVE_NORMALIZE`        | `false`         | Extra letter mapping (`ة→ه`) — changes spelling, opt-in                                           |
| `NORMALIZE_DIGITS`            | `persian`       | `keep` \| `persian` (٠→۰) \| `ascii` (٠/۰→0)                                                      |
| `EXTRACT_TABLES`              | `auto`          | `auto` (only pages with vector lines/shapes) \| `true` (every page) \| `false` (off)              |
| `KEEP_RAW_TEXT`               | `false`         | Keep the untouched native text layer per page                                                     |
| `SEND_TEXT_COPY`              | `true`          | Also send `document.txt` in chat                                                                  |
| `MAX_PDF_MB`                  | `20`            | Telegram `getFile` hard limit for bots                                                            |
| `MAX_UPLOAD_MB`               | `45`            | ZIP size cap before switching to text-only                                                        |
| `MAX_PAGES`                   | `200`           | Page cap per job                                                                                  |
| `CONCURRENT_JOBS`             | `2`             | PDFs processed in parallel                                                                        |
| `LOG_LEVEL`                   | `INFO`          | Logging level                                                                                     |

`/settings` in the chat shows the effective configuration.

---

## Telegram limits worth knowing

- Bots can download uploads only up to **20 MB** (`getFile`). Larger PDFs are rejected with a clear message. Running a [local Bot API server](https://core.telegram.org/bots/api#using-a-local-bot-api-server) lifts this; raise `MAX_PDF_MB` accordingly.
- Bots can send files up to **50 MB**; the bot keeps ZIPs under `MAX_UPLOAD_MB` and falls back to a text-only ZIP.
- OCR is CPU-bound. Tesseract usually takes ~1–4 s/page on a modern CPU. EasyOCR is heavier: a few seconds to tens of seconds per page on CPU depending on the machine, and dramatically faster on a CUDA GPU (`EASYOCR_GPU=true`).
- `OCR_STRATEGY=balanced` keeps normal pages on Tesseract and only invokes EasyOCR when a page yields almost no text. `OCR_STRATEGY=accuracy` uses EasyOCR for every OCR page (slowest, best Persian quality).
- Table detection defaults to `EXTRACT_TABLES=auto`, which skips pages without vector drawings. `find_tables()` costs ~1 s per page even when no table exists, so this is a large speedup for plain text PDFs.
- EasyOCR pages are processed in tiled strips bounded by `EASYOCR_MAX_PIXELS` (memory safety). Tiling keeps recognition input at full page resolution, so it does not reduce OCR accuracy — only more, smaller inference calls.

---

## Project layout

```
main.py                      # entry point
bot/
  app.py                     # Application wiring, command/update routing
  config.py                  # Settings (env-driven)
  handlers.py                # PDF job + photo OCR handlers
  messages.py                # EN/FA user-facing strings
  progress.py                # throttled "page x/y" edits from the worker thread
extractor/
  pipeline.py                # orchestrates extraction per page
  text.py                    # native text, image geometry, tables
  images.py                  # embedded image extraction, dedupe, filtering
  normalize.py               # Persian/Unicode cleanup
  packaging.py               # document.txt, manifest.json, ZIP
  ocr/
    base.py                  # engine interface + image prep
    tesseract_engine.py      # Tesseract backend (fas+eng)
    easyocr_engine.py        # EasyOCR backend (fa,en), RTL-aware line ordering
    tiling.py                # bounded-memory page strips for EasyOCR
    fallback.py              # engine chain that survives per-page failures
    factory.py               # auto-selection with actionable errors
scripts/
  download_tessdata.py       # fetch best/fast traineddata into ./tessdata
  smoke_test.py              # generate a sample PDF and run the full pipeline
tests/                       # unittest suite (normalization, packaging, utils)
```

---

## Verify without Telegram

```bash
python -m unittest discover -s tests -v
python scripts/smoke_test.py
```

The smoke test builds a two-page PDF (one text page, one bitmap "screenshot" page), runs extraction with readable per-page timing logs, and prints the output tree. If no OCR engine is installed it reports the OCR stage as skipped without failing the rest.

## Reading the logs

Each job gets a short id and logs its phases with timings:

```
13:45:30 | INFO | extractor.pipeline | [job a1b2c3] extracting 'report.pdf' | 17 page(s) | OCR mode=auto strategy=balanced
13:45:31 | INFO | extractor.pipeline | [job a1b2c3] page 1/17 | native | 1840 chars | 0 image(s) | 0.42s
13:45:33 | INFO | extractor.pipeline | [job a1b2c3] page 2/17 | ocr | 812 chars | OCR 812 chars via tesseract | 2 image(s) | 1.63s
13:45:40 | INFO | extractor.pipeline | [job a1b2c3] done | 17/17 pages | native=16 ocr=1 empty=0 | images=23 tables=2 | 9.8s
13:45:40 | INFO | bot.handlers      | [job a1b2c3] packaged in 0.6s: report-extracted.zip (13.4 MB)
13:45:43 | INFO | bot.handlers      | [job a1b2c3] uploaded report-extracted.zip (13.4 MB)
13:45:43 | INFO | bot.handlers      | [job a1b2c3] finished in 13.2s
```

HTTP client noise (`httpx`/`httpcore`) is silenced at INFO level; set `LOG_LEVEL=DEBUG` for more detail.

---

## Accuracy tips

- Keep `OCR_DPI=300`; lower values lose Persian diacritics and thin strokes.
- For difficult Persian scans where Tesseract drops lines or mangles digits, set `OCR_STRATEGY=accuracy` (slower) or `OCR_ENGINE=easyocr` to force EasyOCR.
- On a memory-constrained server, lower `EASYOCR_MAX_PIXELS` (e.g. 1000000). If EasyOCR still fails, the bot keeps the Tesseract result and records a warning in `manifest.json`.
- For documents where the text layer is present but garbled (broken font encodings), set `OCR_MODE=always` — OCR then competes with the native layer and the longer, cleaner result wins.
- Persian PDFs produced by some generators store text in visual order. If you see reversed lines, those files are the reason; report one and the RTL post-processing can be extended.
- `AGGRESSIVE_NORMALIZE` is for search/indexing, not archival extraction. Leave it off when text fidelity matters.

## Roadmap

- Per-chat settings (`/mode`, `/langs`) with inline keyboards.
- Word-level PDFs (`python-docx`) and searchable-PDF export (text layer over renders).
- Surya OCR backend for GPU deployments.
- Progress bars via `edit_message_reply_markup`, job cancellation.
- Resume/queue persistence across restarts.
