"""
Throttled Telegram progress reporter for downloads, FFmpeg encoding, and uploads.
Uses non-blocking background message edits for periodic progress ticks so slow
Telegram API edit responses never stall active download/upload/FFmpeg loops.
"""

from __future__ import annotations

import asyncio
import time
from typing import Callable, Optional

from pyrogram.errors import FloodWait, MessageNotModified
from pyrogram.types import InlineKeyboardMarkup, Message

from utils.formatting import escape_html, format_bytes, format_duration, progress_bar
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
        self._bg_task: Optional[asyncio.Task] = None

    def should_update(self) -> bool:
        return (
            bool(self.message)
            and (time.monotonic() - self._last_edit) >= self.min_interval
            and (self._bg_task is None or self._bg_task.done())
        )

    async def _do_edit(self, text: str) -> None:
        if not self.message:
            return
        async with self._lock:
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

    async def update(self, text: str, force: bool = False) -> None:
        if not self.message:
            return
        now = time.monotonic()
        if not force and (now - self._last_edit) < self.min_interval:
            return
        if text == self._last_text and not force:
            return

        if force:
            await self._do_edit(text)
            return

        if self._bg_task is not None and not self._bg_task.done():
            return
        # Update timestamp eagerly so overlapping callbacks don't spawn duplicate edits
        self._last_edit = now
        self._bg_task = asyncio.create_task(self._do_edit(text))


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
        f"<b>{escape_html(stage_title)}</b>\n\n"
        f"📄 <b>File:</b> <code>{escape_html(file_name)}</code>\n"
        f"🆔 <b>Job:</b> <code>{escape_html(job_id)}</code>\n"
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
        f"📄 <b>File:</b> <code>{escape_html(file_name)}</code>\n"
        f"🆔 <b>Job:</b> <code>{escape_html(job_id)}</code>\n"
        f"🎬 <b>Config:</b> <code>{escape_html(codec)}</code> | <code>{escape_html(preset)}</code>\n"
        f"📊 {progress_bar(percent)}\n"
        f"⏱ <b>Processed:</b> {format_duration(out_time_sec)} / {format_duration(total_duration)}\n"
        f"⚡ <b>Speed:</b> <code>{escape_html(speed or 'N/A')}</code> | "
        f"<b>Bitrate:</b> <code>{escape_html(bitrate or 'N/A')}</code>\n"
        f"📦 <b>Current Size:</b> {format_bytes(out_size_bytes)}"
    )
