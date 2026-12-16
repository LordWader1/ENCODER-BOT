"""
Throttled Telegram progress reporter for downloads, FFmpeg encoding, and uploads.
"""

from __future__ import annotations

import asyncio
import time
from typing import Callable, Optional

from pyrogram.errors import FloodWait, MessageNotModified
from pyrogram.types import InlineKeyboardMarkup, Message

from utils.formatting import format_bytes, format_duration, progress_bar
from utils.logger import logger


class ProgressReporter:
    """Rate-limited message updater to avoid Telegram FloodWait during long operations."""

    def __init__(
        self,
        message: Optional[Message],
        min_interval: float = 4.5,
        reply_markup_factory: Optional[Callable[[], InlineKeyboardMarkup]] = None,
    ) -> None:
        self.message = message
        self.min_interval = min_interval
        self.reply_markup_factory = reply_markup_factory
        self._last_edit: float = 0.0
        self._last_text: str = ""
        self._lock = asyncio.Lock()

    def should_update(self) -> bool:
        return bool(self.message) and (time.monotonic() - self._last_edit) >= self.min_interval

    async def update(self, text: str, force: bool = False) -> None:
        if not self.message:
            return
        now = time.monotonic()
        if not force and (now - self._last_edit) < self.min_interval:
            return
        if text == self._last_text and not force:
            return

        async with self._lock:
            now = time.monotonic()
            if not force and (now - self._last_edit) < self.min_interval:
                return
            markup = self.reply_markup_factory() if self.reply_markup_factory else None
            try:
                await self.message.edit_text(text, reply_markup=markup)
                self._last_edit = time.monotonic()
                self._last_text = text
            except MessageNotModified:
                self._last_edit = time.monotonic()
            except FloodWait as fw:
                wait_s = int(getattr(fw, "value", 5))
                logger.debug("FloodWait on progress edit: sleeping %ss", wait_s)
                self._last_edit = time.monotonic() + wait_s
            except Exception as exc:
                logger.debug("Progress message update skipped: %s", exc)


def format_transfer_progress(
    stage_title: str,
    file_name: str,
    current_bytes: int,
    total_bytes: int,
    started_at: float,
    job_id: str,
) -> str:
    elapsed = max(0.1, time.monotonic() - started_at)
    speed = current_bytes / elapsed
    pct = (current_bytes / total_bytes * 100.0) if total_bytes > 0 else 0.0
    eta = ((total_bytes - current_bytes) / speed) if (total_bytes > 0 and speed > 0) else 0.0
    return (
        f"<b>{stage_title}</b>\n\n"
        f"📄 <b>File:</b> <code>{file_name}</code>\n"
        f"🆔 <b>Job:</b> <code>{job_id}</code>\n"
        f"📊 {progress_bar(pct)}\n"
        f"📦 <b>Size:</b> {format_bytes(current_bytes)} / "
        f"{format_bytes(total_bytes) if total_bytes > 0 else 'Unknown'}\n"
        f"⚡ <b>Speed:</b> {format_bytes(speed)}/s\n"
        f"⏱ <b>ETA:</b> {format_duration(eta)}"
    )


def format_encode_progress(
    file_name: str,
    job_id: str,
    percent: float,
    out_time_sec: float,
    total_duration: float,
    speed: str,
    bitrate: str,
    out_size_bytes: int,
    codec: str,
    preset: str,
) -> str:
    return (
        f"⚙️ <b>ENCODING IN PROGRESS</b>\n\n"
        f"📄 <b>File:</b> <code>{file_name}</code>\n"
        f"🆔 <b>Job:</b> <code>{job_id}</code>\n"
        f"🎬 <b>Config:</b> <code>{codec}</code> | <code>{preset}</code>\n"
        f"📊 {progress_bar(percent)}\n"
        f"⏱ <b>Processed:</b> {format_duration(out_time_sec)} / {format_duration(total_duration)}\n"
        f"⚡ <b>Speed:</b> <code>{speed or 'N/A'}</code> | "
        f"<b>Bitrate:</b> <code>{bitrate or 'N/A'}</code>\n"
        f"📦 <b>Current Size:</b> {format_bytes(out_size_bytes)}"
    )
