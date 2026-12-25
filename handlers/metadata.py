"""
Metadata editing & stripping callbacks (meta:*).
"""

from __future__ import annotations

import copy

from pyrogram import Client, filters
from pyrogram.types import CallbackQuery

from database import db
from handlers.state import (
    get_configuring_session,
    prompt_reply_markup,
    render_encoding_view,
    set_awaiting_input,
)
from utils.limits import get_effective_limits
from utils.permissions import check_user_not_banned, verify_callback_owner


def register_metadata_handlers(app: Client) -> None:
    @app.on_callback_query(filters.regex(r"^meta:"))
    async def cb_metadata(client: Client, query: CallbackQuery) -> None:
        if not await check_user_not_banned(query):
            return
        parts = query.data.split(":")
        action = parts[1]
        job_id = parts[2]
        job = await db.get_job(job_id)
        sess = get_configuring_session(job_id)
        if not job or not sess:
            await query.answer("Session expired.", show_alert=True)
            return
        if not await verify_callback_owner(query, job["user_id"]):
            return
        lim = await get_effective_limits(job["user_id"], group_doc=sess.get("group_doc"))
        if not lim.allow_metadata:
            await query.answer("🔒 Metadata editing is restricted for your tier.", show_alert=True)
            return

        settings = copy.deepcopy(job.get("encoding_settings") or {})

        if action == "strip":
            settings["remove_metadata"] = not bool(settings.get("remove_metadata", False))
            await db.update_job(job_id, {"encoding_settings": settings})
            await query.answer(f"Strip metadata: {'ON' if settings['remove_metadata'] else 'OFF'}")
            text, kb = await render_encoding_view(job_id, view="metadata")
            try:
                await query.message.edit_text(text, reply_markup=kb)
            except Exception:
                pass
        elif action == "ask":
            field = parts[3]
            await set_awaiting_input(
                job["user_id"],
                query.message.chat.id,
                {"kind": "meta", "job_id": job_id, "field": field, "msg_id": query.message.id, "view": "metadata"},
            )
            await query.answer()
            extra = " (ISO format e.g. <code>2026-01-01T12:00:00Z</code>)" if field == "creation_time" else ""
            await query.message.reply_text(
                f"🏷️ Send new <b>{field}</b> value{extra} (or <code>clear</code> to empty, /cancel_input to abort):",
                reply_markup=prompt_reply_markup(query.message),
            )
