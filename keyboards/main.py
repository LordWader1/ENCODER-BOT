"""
Main navigation, help, and general user keyboards.
"""

from __future__ import annotations

from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def start_keyboard(is_admin: bool = False, bot_username: str = "") -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton("⚙️ Settings", callback_data="menu:settings"),
            InlineKeyboardButton("📊 My Stats", callback_data="menu:mystats"),
        ],
        [
            InlineKeyboardButton("📖 Help & Commands", callback_data="menu:help"),
            InlineKeyboardButton("📡 Server Status", callback_data="menu:status"),
        ],
    ]
    if bot_username:
        rows.append(
            [
                InlineKeyboardButton(
                    "➕ Add to Group",
                    url=f"https://t.me/{bot_username}?startgroup=true",
                )
            ]
        )
    if is_admin:
        rows.append([InlineKeyboardButton("🛡️ Admin Dashboard", callback_data="adm:home")])
    return InlineKeyboardMarkup(rows)


def help_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🎬 Encoding", callback_data="help:encode"),
                InlineKeyboardButton("🎧 Audio & /af", callback_data="help:audio"),
            ],
            [
                InlineKeyboardButton("💬 Subtitles", callback_data="help:subs"),
                InlineKeyboardButton("💧 Watermark & Meta", callback_data="help:wm"),
            ],
            [
                InlineKeyboardButton("👥 Groups", callback_data="help:groups"),
                InlineKeyboardButton("💎 Plans & Quotas", callback_data="help:plans"),
            ],
            [InlineKeyboardButton("🏠 Home", callback_data="menu:start")],
        ]
    )
