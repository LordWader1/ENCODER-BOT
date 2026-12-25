"""
Admin global encoding & worker configuration callbacks (adm:enc*).
"""

from __future__ import annotations

from pyrogram import Client, filters
from pyrogram.types import CallbackQuery

from config import config
from database import db
from handlers.state import prompt_reply_markup, set_awaiting_input
from keyboards.admin import admin_encoding_keyboard
from utils.formatting import safe_edit_text
from utils.permissions import has_admin_permission


def format_admin_encoding_text(s: dict) -> str:
    return (
        "⚙️ <b>GLOBAL ENCODING CONFIGURATION</b>\n\n"
        f"• Default Codec: <code>{s.get('default_codec', 'libx264')}</code> | "
        f"Format: <code>{s.get('default_format', 'mp4')}</code>\n"
        f"• Default CRF: <code>{s.get('default_crf', 23)}</code> | "
        f"Preset: <code>{s.get('default_preset', 'medium')}</code>\n"
        f"• Max FFmpeg Processes: <code>{s.get('max_ffmpeg_processes', config.MAX_FFMPEG_PROCESSES)}</code> | "
        f"Max Concurrent Jobs: <code>{s.get('concurrent_job_limit', config.MAX_CONCURRENT_JOBS)}</code>\n"
        f"• Max Encoding Duration: <code>{s.get('max_encoding_duration', 7200)}s</code>\n"
        f"• HW Acceleration: <code>{'ON' if s.get('hw_accel_enabled', True) else 'OFF'}</code> | "
        f"Auto Cleanup: <code>{'ON' if s.get('auto_cleanup', True) else 'OFF'}</code>\n"
        f"• Daily Quota Timezone: <code>{s.get('timezone', 'UTC')}</code>"
    )


def register_admin_encoding(app: Client) -> None:
    @app.on_callback_query(filters.regex(r"^adm:enc$"))
    async def cb_enc_home(client: Client, query: CallbackQuery) -> None:
        if not await has_admin_permission(query.from_user.id, "manage_encoding"):
            await query.answer("⛔ Permission denied.", show_alert=True)
            return
        s = await db.get_admin_settings()
        await query.answer()
        await safe_edit_text(query.message, format_admin_encoding_text(s), reply_markup=admin_encoding_keyboard(s))

    @app.on_callback_query(filters.regex(r"^adm:enc:"))
    async def cb_enc_action(client: Client, query: CallbackQuery) -> None:
        if not await has_admin_permission(query.from_user.id, "manage_encoding"):
            await query.answer("⛔ Permission denied.", show_alert=True)
            return
        parts = query.data.split(":")
        action = parts[2]
        field = parts[3]
        s = await db.get_admin_settings()

        if action == "tog":
            s = await db.update_admin_settings({field: not bool(s.get(field, True))})
            await query.answer("Updated ✓")
            await safe_edit_text(query.message, format_admin_encoding_text(s), reply_markup=admin_encoding_keyboard(s))
        elif action == "ask":
            await set_awaiting_input(
                query.from_user.id,
                query.message.chat.id,
                {"kind": "adm_enc", "field": field, "msg_id": query.message.id},
            )
            await query.answer()
            await query.message.reply_text(
                f"✏️ Send new value for <code>{field}</code>: (or /cancel_input)",
                reply_markup=prompt_reply_markup(query.message),
            )
