"""Small shared helpers."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path

_ILLEGAL_FS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_UNDERSCORES = re.compile(r"_{2,}")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sanitize_filename(name: str, fallback: str = "document", max_len: int = 80) -> str:
    """Make a name safe for filesystem/Telegram, keeping Unicode letters."""
    name = (name or "").strip()
    name = _ILLEGAL_FS.sub("_", name)
    name = re.sub(r"[\s]+", "_", name)
    name = _UNDERSCORES.sub("_", name).strip("._ ")
    if not name:
        name = fallback
    return name[:max_len]


def human_size(num_bytes: int) -> str:
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
