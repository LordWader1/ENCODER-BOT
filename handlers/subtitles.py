"""
Subtitle & Force-Subtitle interactive callbacks (sub:*), extraction, and external subtitle upload.
"""

from __future__ import annotations

import copy
import os

from pyrogram import Client, filters
from pyrogram.types import CallbackQuery

from database import db
from handlers.state import (
    get_configuring_session,
    prompt_reply_markup,
    render_encoding_view,
    set_awaiting_input,
)
from services.cleanup import get_job_workspace
from services.ffmpeg import extract_subtitle_stream
from services.ffprobe import MediaInfo
from utils.limits import get_effective_limits
from utils.permissions import check_user_not_banned, verify_callback_owner


def register_subtitle_handlers(app: Client) -> None:
    @app.on_callback_query(filters.regex(r"^sub:"))
    async def cb_subtitles(client: Client, query: CallbackQuery) -> None:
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
        if not lim.allow_subtitles:
            await query.answer("🔒 Subtitle customization is restricted for your tier.", show_alert=True)
            return

        media: MediaInfo = sess["media"]
        settings = copy.deepcopy(job.get("encoding_settings") or {})

        if action == "m":
            settings["sub_mode"] = parts[3]
            await db.update_job(job_id, {"encoding_settings": settings})
            await query.answer(f"Subtitle mode: {parts[3]}")
        elif action == "force":
            settings["force_subtitle"] = not bool(settings.get("force_subtitle", False))
            await db.update_job(job_id, {"encoding_settings": settings})
            await query.answer(f"Force subtitle: {'ON' if settings['force_subtitle'] else 'OFF'}")
        elif action == "sel":
            settings["selected_sub_order"] = int(parts[3])
            await db.update_job(job_id, {"encoding_settings": settings})
            await query.answer(f"Selected subtitle #{int(parts[3]) + 1}")
        elif action == "ext":
            sub_idx = int(parts[3])
            if sub_idx >= len(media.subtitle_streams):
                await query.answer("Subtitle track not found.", show_alert=True)
                return
            st = media.subtitle_streams[sub_idx]
            ext = ".ass" if st.codec in {"ass", "ssa"} else ".srt"
            out_sub = os.path.join(get_job_workspace(job_id), f"extracted_sub_{sub_idx+1}_{st.language}{ext}")
            await query.answer("Extracting subtitle...")
            ok = await extract_subtitle_stream(sess["local_path"], sub_idx, out_sub)
            if ok:
                await client.send_document(
                    chat_id=query.message.chat.id,
                    document=out_sub,
                    caption=f"📤 Extracted subtitle #{sub_idx+1} (<code>{st.language}</code> / <code>{st.codec}</code>)",
                    reply_to_message_id=query.message.id,
                )
            else:
                await query.message.reply_text("❌ Could not extract this subtitle stream (it may be bitmap-based such as PGS/VobSub).")
            return
        elif action == "asklang":
            await set_awaiting_input(
                job["user_id"],
                query.message.chat.id,
                {"kind": "enc", "job_id": job_id, "field": "preferred_sub_lang", "msg_id": query.message.id, "view": "subtitles"},
            )
            await query.answer()
            await query.message.reply_text(
                "✏️ Send preferred subtitle language code (e.g. <code>eng</code>, <code>spa</code>): (or /cancel_input)",
                reply_markup=prompt_reply_markup(query.message),
            )
            return
        elif action == "askfs":
            await set_awaiting_input(
                job["user_id"],
                query.message.chat.id,
                {"kind": "enc", "job_id": job_id, "field": "sub_font_size", "msg_id": query.message.id, "view": "subtitles"},
            )
            await query.answer()
            await query.message.reply_text(
                "✏️ Send subtitle font size (12–60, e.g. <code>24</code>): (or /cancel_input)",
                reply_markup=prompt_reply_markup(query.message),
            )
            return
        elif action == "askext":
            await set_awaiting_input(
                job["user_id"],
                query.message.chat.id,
                {"kind": "ext_sub", "job_id": job_id, "msg_id": query.message.id, "view": "subtitles"},
            )
            await query.answer()
            await query.message.reply_text(
                "📎 Upload an external subtitle file (.srt, .ass, .ssa, .vtt): (or /cancel_input)",
                reply_markup=prompt_reply_markup(query.message),
            )
            return

        text, kb = await render_encoding_view(job_id, view="subtitles")
        try:
            await query.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
