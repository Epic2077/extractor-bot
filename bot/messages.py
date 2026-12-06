"""Bilingual (English / Persian) user-facing strings."""

from __future__ import annotations

MESSAGES: dict[str, dict[str, str]] = {
    "start": {
        "en": (
            "📄 <b>PDF Extractor Bot</b>\n\n"
            "Send me a PDF and I will extract <b>everything</b>:\n"
            "• all text — including scanned/screenshot pages (OCR)\n"
            "• all embedded images\n"
            "• tables as CSV, plus PDF metadata\n\n"
            "You get a ZIP with <code>document.txt</code>, per-page text, "
            "page renders, images and <code>manifest.json</code>.\n\n"
            "Languages: Persian, English and any OCR language installed on the server.\n"
            "Limits: {max_pdf} MB, {max_pages} pages.\n\n"
            "Commands: /start /help /settings\n"
            "You can also send a <b>photo/screenshot</b> to OCR it."
        ),
        "fa": (
            "📄 <b>ربات استخراج از PDF</b>\n\n"
            "فایل PDF بفرستید تا <b>همه چیز</b> استخراج شود:\n"
            "• تمام متن — حتی صفحات اسکن‌شده یا عکس‌گرفته (با OCR)\n"
            "• تمام تصاویر داخل فایل\n"
            "• جدول‌ها به صورت CSV و متادیتای PDF\n\n"
            "خروجی: فایل ZIP شامل <code>document.txt</code>، متن هر صفحه، "
            "تصویر هر صفحه، تصاویر و <code>manifest.json</code>.\n\n"
            "زبان‌ها: فارسی، انگلیسی و هر زبان OCR نصب‌شده روی سرور.\n"
            "محدودیت: {max_pdf} مگابایت، {max_pages} صفحه.\n\n"
            "دستورها: /start /help /settings\n"
            "می‌توانید یک <b>عکس/اسکرین‌شات</b> هم بفرستید تا متنش استخراج شود."
        ),
    },
    "unsupported": {
        "en": "Send a PDF file (or a photo/screenshot for OCR).",
        "fa": "یک فایل PDF بفرستید (یا عکس/اسکرین‌شات برای OCR).",
    },
    "too_large": {
        "en": (
            "❌ File is {size}, over the {limit} limit.\n"
            "Telegram bots can only download files up to {limit}; "
            "compress the PDF (or split it) and try again."
        ),
        "fa": (
            "❌ حجم فایل {size} است و از محدودیت {limit} بیشتر است.\n"
            "ربات‌های تلگرام فقط فایل تا {limit} را می‌توانند دانلود کنند؛ "
            "فایل را فشرده یا تقسیم کنید و دوباره بفرستید."
        ),
    },
    "downloading": {
        "en": "📥 Downloading…",
        "fa": "📥 در حال دانلود…",
    },
    "queued": {
        "en": "🕒 Queued — your file is next…",
        "fa": "🕒 در صف — فایل شما به‌زودی پردازش می‌شود…",
    },
    "processing": {
        "en": "🔍 Extracting text, images and tables…",
        "fa": "🔍 در حال استخراج متن، تصاویر و جدول‌ها…",
    },
    "packaging": {
        "en": "📦 Packaging results…",
        "fa": "📦 در حال بسته‌بندی نتایج…",
    },
    "uploading": {
        "en": "📤 Uploading…",
        "fa": "📤 در حال ارسال…",
    },
    "text_copy": {
        "en": "Plain-text copy of the extracted content.",
        "fa": "نسخه متنی ساده محتوای استخراج‌شده.",
    },
    "done": {
        "en": (
            "✅ <b>Done in {elapsed:.1f}s</b>\n"
            "Pages: {pages} · native: {native} · OCR: {ocr}\n"
            "Images: {images} · Tables: {tables}\n"
            "OCR engine: {engine}\n"
            "ZIP: {size}{extra}"
        ),
        "fa": (
            "✅ <b>در {elapsed:.1f} ثانیه انجام شد</b>\n"
            "صفحات: {pages} · متنی: {native} · OCR: {ocr}\n"
            "تصاویر: {images} · جدول‌ها: {tables}\n"
            "موتور OCR: {engine}\n"
            "حجم ZIP: {size}{extra}"
        ),
    },
    "downgraded": {
        "en": "\n⚠️ Output exceeded the upload size limit, so images and page renders were left out of the ZIP.",
        "fa": "\n⚠️ حجم خروجی از محدودیت ارسال بیشتر بود؛ تصاویر و تصویر صفحات در ZIP قرار داده نشدند.",
    },
    "warnings": {
        "en": "\n⚠️ {count} warning(s) — see manifest.json.",
        "fa": "\n⚠️ {count} هشدار — جزئیات در manifest.json.",
    },
    "encrypted": {
        "en": "🔒 This PDF is password protected. Send an unprotected copy.",
        "fa": "🔒 این PDF با رمز محافظت شده است. نسخه بدون رمز را بفرستید.",
    },
    "ocr_unavailable": {
        "en": (
            "⚠️ OCR is not available on the server.\n"
            "Install EasyOCR (<code>pip install -r requirements-easyocr.txt</code>) "
            "or Tesseract with Persian data (<code>scripts/download_tessdata.py</code>) "
            "and restart the bot."
        ),
        "fa": (
            "⚠️ OCR روی سرور در دسترس نیست.\n"
            "EasyOCR را نصب کنید (<code>pip install -r requirements-easyocr.txt</code>) "
            "یا Tesseract را همراه داده فارسی نصب کنید "
            "(<code>scripts/download_tessdata.py</code>) و ربات را دوباره اجرا کنید."
        ),
    },
    "error": {
        "en": "❌ {detail}",
        "fa": "❌ {detail}",
    },
    "generic_error": {
        "en": "❌ Something went wrong while processing the file. Please try again.",
        "fa": "❌ هنگام پردازش فایل خطایی رخ داد. دوباره تلاش کنید.",
    },
    "upload_failed": {
        "en": (
            "✅ Extraction finished, but uploading the result failed "
            "(connection timeout).\n"
            "Try sending the PDF again. If it keeps happening, set "
            "RENDER_PAGES=false and/or lower MAX_UPLOAD_MB."
        ),
        "fa": (
            "✅ استخراج انجام شد، اما ارسال خروجی به دلیل قطع/کندی ارتباط ناموفق بود.\n"
            "دوباره فایل را بفرستید. اگر تکرار شد، RENDER_PAGES را false کنید و/یا "
            "MAX_UPLOAD_MB را کمتر کنید."
        ),
    },
    "no_text": {
        "en": "No text was found in this image.",
        "fa": "متنی در این تصویر پیدا نشد.",
    },
    "photo_result": {
        "en": "OCR result ({engine}, confidence {confidence}):",
        "fa": "نتیجه OCR ({engine}، اطمینان {confidence}):",
    },
    "settings_header": {
        "en": "⚙️ Effective settings:",
        "fa": "⚙️ تنظیمات فعلی:",
    },
}


def msg(key: str, lang: str = "both", **kwargs) -> str:
    entry = MESSAGES.get(key)
    if not entry:
        return key
    if lang == "both":
        text = f"{entry['en']}\n\n{entry['fa']}"
    else:
        text = entry.get(lang) or entry["en"]
    try:
        return text.format(**kwargs)
    except (KeyError, IndexError):
        return text
