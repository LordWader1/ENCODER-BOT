"""
Human-readable formatting helpers for sizes, durations, progress bars, and Telegram HTML text.
"""

from __future__ import annotations

import html
from datetime import datetime, timezone
from typing import Any, Optional

from pyrogram.errors import FloodWait, MessageIdInvalid, MessageNotModified


def escape_html(text: str | None) -> str:
    if text is None:
        return ""
    return html.escape(str(text), quote=False)


def format_bytes(size: int | float | None) -> str:
    if not size or size <= 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    idx = 0
    while value >= 1024 and idx < len(units) - 1:
        value /= 1024.0
        idx += 1
    if idx == 0:
        return f"{int(value)} B"
    return f"{value:.2f} {units[idx]}"


def format_duration(seconds: int | float | None) -> str:
    if seconds is None or seconds < 0:
        return "00:00"
    total = int(round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def progress_bar(percent: float, length: int = 12) -> str:
    clamped = max(0.0, min(100.0, float(percent)))
    filled = int(round((clamped / 100.0) * length))
    empty = length - filled
    return f"[{'█' * filled}{'░' * empty}] {clamped:.1f}%"


def format_datetime(dt: Optional[datetime], default: str = "Never") -> str:
    if not dt:
        return default
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.strftime("%Y-%m-%d %H:%M UTC")


def compression_ratio_str(original_bytes: int, encoded_bytes: int) -> str:
    if original_bytes <= 0:
        return "0.0%"
    diff = original_bytes - encoded_bytes
    pct = (diff / original_bytes) * 100.0
    if pct >= 0:
        return f"{pct:.1f}% smaller (-{format_bytes(diff)})"
    return f"{abs(pct):.1f}% larger (+{format_bytes(abs(diff))})"


async def safe_edit_text(
    message: Any, text: str, reply_markup: Any = None, **kwargs: Any
) -> None:
    """Edits a Telegram message while safely ignoring MessageNotModified / deleted messages."""
    if not message:
        return
    try:
        if reply_markup is not None:
            await message.edit_text(text, reply_markup=reply_markup, **kwargs)
        else:
            await message.edit_text(text, **kwargs)
    except (MessageNotModified, MessageIdInvalid):
        pass
    except FloodWait:
        pass


async def safe_edit_reply_markup(message: Any, reply_markup: Any = None) -> None:
    """Updates inline keyboard markup while safely ignoring MessageNotModified / deleted messages."""
    if not message:
        return
    try:
        await message.edit_reply_markup(reply_markup)
    except (MessageNotModified, MessageIdInvalid):
        pass
    except FloodWait:
        pass
