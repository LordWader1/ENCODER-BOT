"""
Group settings and authorization confirmation keyboards.
"""

from __future__ import annotations

from typing import Any, Dict

from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def group_settings_keyboard(group_id: int, gs: Dict[str, Any]) -> InlineKeyboardMarkup:
    enabled = bool(gs.get("encoding_enabled", True))
    deliv = gs.get("delivery_mode", "ask")
    fsub = bool(gs.get("force_sub_enabled", False))
    notif = bool(gs.get("notifications_enabled", True))
    codecs = gs.get("allowed_codecs", ["libx264", "libx265", "libsvtav1"])
    fmts = gs.get("allowed_formats", ["mp4", "mkv", "avi"])

    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Encoding: {'🟢 Enabled' if enabled else '🔴 Disabled'}",
                    callback_data=f"gset:tog:{group_id}:encoding_enabled",
                )
            ],
            [
                InlineKeyboardButton(
                    f"{'✓ ' if deliv=='group' else ''}Group",
                    callback_data=f"gset:del:{group_id}:group",
                ),
                InlineKeyboardButton(
                    f"{'✓ ' if deliv=='private' else ''}Private",
                    callback_data=f"gset:del:{group_id}:private",
                ),
                InlineKeyboardButton(
                    f"{'✓ ' if deliv=='ask' else ''}Ask",
                    callback_data=f"gset:del:{group_id}:ask",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"{'✓ ' if 'libx264' in codecs else ''}H.264",
                    callback_data=f"gset:cdc:{group_id}:libx264",
                ),
                InlineKeyboardButton(
                    f"{'✓ ' if 'libx265' in codecs else ''}H.265",
                    callback_data=f"gset:cdc:{group_id}:libx265",
                ),
                InlineKeyboardButton(
                    f"{'✓ ' if 'libsvtav1' in codecs else ''}AV1",
                    callback_data=f"gset:cdc:{group_id}:libsvtav1",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"{'✓ ' if 'mp4' in fmts else ''}MP4",
                    callback_data=f"gset:fmt:{group_id}:mp4",
                ),
                InlineKeyboardButton(
                    f"{'✓ ' if 'mkv' in fmts else ''}MKV",
                    callback_data=f"gset:fmt:{group_id}:mkv",
                ),
                InlineKeyboardButton(
                    f"{'✓ ' if 'avi' in fmts else ''}AVI",
                    callback_data=f"gset:fmt:{group_id}:avi",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Max MB: {gs.get('max_file_size_mb') or 'Global'}",
                    callback_data=f"gset:ask:{group_id}:max_file_size_mb",
                ),
                InlineKeyboardButton(
                    f"Daily/User: {gs.get('daily_jobs_per_member') or 'Global'}",
                    callback_data=f"gset:ask:{group_id}:daily_jobs_per_member",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Concurrent: {gs.get('max_concurrent_jobs', 2)}",
                    callback_data=f"gset:ask:{group_id}:max_concurrent_jobs",
                ),
                InlineKeyboardButton(
                    f"Max Batch: {gs.get('max_batch_size') or 'Global'}",
                    callback_data=f"gset:ask:{group_id}:max_batch_size",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Group ForceSub: {'🟢' if fsub else '🔴'}",
                    callback_data=f"gset:tog:{group_id}:force_sub_enabled",
                ),
                InlineKeyboardButton(
                    f"Notify: {'🟢' if notif else '🔴'}",
                    callback_data=f"gset:tog:{group_id}:notifications_enabled",
                ),
            ],
            [
                InlineKeyboardButton("🎛️ Allowed Commands", callback_data=f"gset:cmds:{group_id}"),
                InlineKeyboardButton("❌ Close", callback_data=f"gset:close:{group_id}"),
            ],
        ]
    )


def unauthorize_confirm_keyboard(group_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Confirm Remove", callback_data=f"gauth:unauth:{group_id}"),
                InlineKeyboardButton("❌ Cancel", callback_data=f"gauth:cancel:{group_id}"),
            ]
        ]
    )
