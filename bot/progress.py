"""Throttled, thread-safe progress updates for a Telegram status message."""

from __future__ import annotations

import asyncio
import logging
import time

log = logging.getLogger(__name__)


class ProgressReporter:
    """Callable passed into the worker thread; edits the message from afar."""

    def __init__(self, message, loop: asyncio.AbstractEventLoop, interval: float = 2.5):
        self._message = message
        self._loop = loop
        self._interval = interval
        self._last_emit = 0.0
        self._futures: set = set()

    def __call__(self, done: int, total: int, note: str = "") -> None:
        now = time.monotonic()
        if done < total and (now - self._last_emit) < self._interval:
            return
        self._last_emit = now
        suffix = f" · {note}" if note else ""
        text = f"⏳ Processing page {done}/{total}{suffix}"
        try:
            future = asyncio.run_coroutine_threadsafe(self._edit(text), self._loop)
        except RuntimeError:  # loop already closed
            return
        self._futures.add(future)
        future.add_done_callback(self._futures.discard)

    async def _edit(self, text: str) -> None:
        try:
            await self._message.edit_text(text)
        except Exception:
            # Flood control / message-not-modified / deleted message: ignore.
            pass
