"""
Watermark configuration callbacks (wm:*).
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


def register_watermark_handlers(app: Client) -> None:
    @app.on_callback_query(filters.regex(r"^wm:"))
    async def cb_watermark(client: Client, query: CallbackQuery) -> None:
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
        if not lim.allow_watermark:
            await query.answer("🔒 Watermarks are restricted for your tier.", show_alert=True)
            return

        settings = copy.deepcopy(job.get("encoding_settings") or {})
        wm = dict(settings.get("watermark") or {})

        if action == "tog":
            wm["enabled"] = not bool(wm.get("enabled", False))
        elif action == "tp":
            wm["type"] = parts[3]
            wm["enabled"] = True
        elif action == "mov":
            wm["moving"] = not bool(wm.get("moving", False))
        elif action == "pos":
            wm["position"] = parts[3]
        elif action == "asktxt":
            await set_awaiting_input(
                job["user_id"],
                query.message.chat.id,
                {"kind": "wm", "job_id": job_id, "field": "text", "msg_id": query.message.id, "view": "watermark"},
            )
            await query.answer()
            await query.message.reply_text(
                "✏️ Send watermark text: (or /cancel_input)",
                reply_markup=prompt_reply_markup(query.message),
            )
            return
        elif action == "askimg":
            await set_awaiting_input(
                job["user_id"],
                query.message.chat.id,
                {"kind": "wm_img", "job_id": job_id, "msg_id": query.message.id, "view": "watermark"},
            )
            await query.answer()
            await query.message.reply_text(
                "🖼️ Send watermark image (PNG with transparency recommended): (or /cancel_input)",
                reply_markup=prompt_reply_markup(query.message),
            )
            return
        elif action == "askop":
            await set_awaiting_input(
                job["user_id"],
                query.message.chat.id,
                {"kind": "wm", "job_id": job_id, "field": "opacity", "msg_id": query.message.id, "view": "watermark"},
            )
            await query.answer()
            await query.message.reply_text(
                "💧 Send watermark opacity between 0.1 and 1.0 (e.g. <code>0.7</code>): (or /cancel_input)",
                reply_markup=prompt_reply_markup(query.message),
            )
            return
        elif action == "askfs":
            await set_awaiting_input(
                job["user_id"],
                query.message.chat.id,
                {"kind": "wm", "job_id": job_id, "field": "font_size", "msg_id": query.message.id, "view": "watermark"},
            )
            await query.answer()
            await query.message.reply_text(
                "🔤 Send font size (12–100, e.g. <code>28</code>): (or /cancel_input)",
                reply_markup=prompt_reply_markup(query.message),
            )
            return
        elif action == "askmg":
            await set_awaiting_input(
                job["user_id"],
                query.message.chat.id,
                {"kind": "wm", "job_id": job_id, "field": "margin", "msg_id": query.message.id, "view": "watermark"},
            )
            await query.answer()
            await query.message.reply_text(
                "📏 Send margin in pixels (e.g. <code>20</code>): (or /cancel_input)",
                reply_markup=prompt_reply_markup(query.message),
            )
            return
        elif action == "askdur":
            await set_awaiting_input(
                job["user_id"],
                query.message.chat.id,
                {"kind": "wm", "job_id": job_id, "field": "duration", "msg_id": query.message.id, "view": "watermark"},
            )
            await query.answer()
            await query.message.reply_text(
                "⏱ Send display window as <code>start-end</code> in seconds (e.g. <code>5-30</code>, or <code>0-0</code> for always): (or /cancel_input)",
                reply_markup=prompt_reply_markup(query.message),
            )
            return

        settings["watermark"] = wm
        await db.update_job(job_id, {"encoding_settings": settings})
        await query.answer("Watermark updated ✓")
        text, kb = await render_encoding_view(job_id, view="watermark")
        try:
            await query.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
