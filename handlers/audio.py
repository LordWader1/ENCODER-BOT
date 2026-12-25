"""
/af command and audio encoding + track rearrangement callbacks (aud:* and af:*).
"""

from __future__ import annotations

import copy
from typing import List

from pyrogram import Client, filters
from pyrogram.enums import ChatType
from pyrogram.types import CallbackQuery, Message

from database import db
from handlers.download import initiate_telegram_media_flow
from handlers.state import (
    get_configuring_session,
    prompt_reply_markup,
    render_encoding_view,
    set_awaiting_input,
)
from services.ffprobe import MediaInfo
from utils.formatting import safe_edit_text
from utils.limits import get_effective_limits
from utils.permissions import check_pm_access, check_user_not_banned, verify_callback_owner


def register_audio_handlers(app: Client) -> None:
    @app.on_message(filters.command("af"))
    async def cmd_af(client: Client, message: Message) -> None:
        if not await check_user_not_banned(message):
            return
        if not await check_pm_access(message):
            return
        user = message.from_user
        if user:
            grp_doc = (
                await db.get_group(message.chat.id)
                if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}
                else None
            )
            lim = await get_effective_limits(user.id, group_doc=grp_doc)
            if not lim.allow_af:
                await message.reply_text("🔒 Audio track rearrangement (/af) is restricted for your tier by an administrator.")
                return
        target = message.reply_to_message
        if not target:
            await message.reply_text("🎧 Reply to a video or video document with /af to rearrange audio tracks.")
            return
        await initiate_telegram_media_flow(client, message, target, command_name="af", initial_view="af")

    @app.on_callback_query(filters.regex(r"^aud:"))
    async def cb_audio(client: Client, query: CallbackQuery) -> None:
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

        settings = copy.deepcopy(job.get("encoding_settings") or {})

        if action == "c":
            settings["audio_codec"] = parts[3]
        elif action == "br":
            settings["audio_bitrate"] = parts[3]
        elif action == "ch":
            settings["audio_channels"] = parts[3]
        elif action == "sr":
            settings["sample_rate"] = int(parts[3])
        elif action in {"askvol", "asksync"}:
            field = "audio_volume" if action == "askvol" else "audio_sync_ms"
            prompt = (
                "Send audio volume multiplier (e.g. <code>1.0</code> for 100%, <code>1.5</code> for 150%, <code>0.5</code> for 50%):"
                if field == "audio_volume"
                else "Send audio sync offset in milliseconds (e.g. <code>250</code> or <code>0</code>):"
            )
            await set_awaiting_input(
                job["user_id"],
                query.message.chat.id,
                {"kind": "enc", "job_id": job_id, "field": field, "msg_id": query.message.id, "view": "audio"},
            )
            await query.answer()
            await query.message.reply_text(
                f"✏️ {prompt} (Send /cancel_input to abort)",
                reply_markup=prompt_reply_markup(query.message),
            )
            return

        await db.update_job(job_id, {"encoding_settings": settings})
        await query.answer("Audio updated ✓")
        text, kb = await render_encoding_view(job_id, view="audio")
        await safe_edit_text(query.message, text, reply_markup=kb)

    @app.on_callback_query(filters.regex(r"^af:"))
    async def cb_af_rearrange(client: Client, query: CallbackQuery) -> None:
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

        media: MediaInfo = sess["media"]
        settings = copy.deepcopy(job.get("encoding_settings") or {})
        order: List[int] = list(
            settings.get("audio_track_order") or [s.audio_order for s in media.audio_streams]
        )
        default_pos = int(settings.get("default_audio_track", 0))

        if action == "open":
            lim = await get_effective_limits(job["user_id"], group_doc=sess.get("group_doc"))
            if not lim.allow_af:
                await query.answer("🔒 Audio track rearrangement (/af) is restricted for your tier.", show_alert=True)
                return
            await query.answer()
            text, kb = await render_encoding_view(job_id, view="af")
            await safe_edit_text(query.message, text, reply_markup=kb)
            return

        if action == "def":
            pos = int(parts[3])
            if 0 <= pos < len(order):
                settings["default_audio_track"] = pos
                await db.update_job(job_id, {"encoding_settings": settings})
                await query.answer(f"Track #{order[pos]+1} set as default ⭐")
        elif action == "up":
            pos = int(parts[3])
            if 0 < pos < len(order):
                order[pos - 1], order[pos] = order[pos], order[pos - 1]
                if default_pos == pos:
                    default_pos = pos - 1
                elif default_pos == pos - 1:
                    default_pos = pos
                settings["audio_track_order"] = order
                settings["default_audio_track"] = default_pos
                await db.update_job(job_id, {"encoding_settings": settings})
                await query.answer("Moved up ⬆️")
            else:
                await query.answer("Already at top.")
        elif action == "dn":
            pos = int(parts[3])
            if 0 <= pos < len(order) - 1:
                order[pos + 1], order[pos] = order[pos], order[pos + 1]
                if default_pos == pos:
                    default_pos = pos + 1
                elif default_pos == pos + 1:
                    default_pos = pos
                settings["audio_track_order"] = order
                settings["default_audio_track"] = default_pos
                await db.update_job(job_id, {"encoding_settings": settings})
                await query.answer("Moved down ⬇️")
            else:
                await query.answer("Already at bottom.")
        elif action == "rm":
            pos = int(parts[3])
            if len(order) <= 1:
                await query.answer("At least 1 track must remain (or choose 'Remove Audio').", show_alert=True)
                return
            if 0 <= pos < len(order):
                order.pop(pos)
                settings["audio_track_order"] = order
                settings["default_audio_track"] = min(default_pos, len(order) - 1)
                await db.update_job(job_id, {"encoding_settings": settings})
                await query.answer("Track removed 🗑️")
        elif action == "rst":
            settings["audio_track_order"] = [s.audio_order for s in media.audio_streams]
            settings["default_audio_track"] = 0
            await db.update_job(job_id, {"encoding_settings": settings})
            await query.answer("Tracks reset 🔄")
        elif action == "prev":
            smap = {s.audio_order: s for s in media.audio_streams}
            preview_lines = ["Audio Track Plan:"]
            for i, a_idx in enumerate(order):
                st = smap.get(a_idx)
                badge = " [DEFAULT]" if i == default_pos else ""
                preview_lines.append(
                    f"{i+1}. Stream #{a_idx+1} ({st.language if st else 'und'}){badge}"
                )
            await query.answer("\n".join(preview_lines)[:200], show_alert=True)
            return

        text, kb = await render_encoding_view(job_id, view="af")
        try:
            await query.message.edit_text(text, reply_markup=kb)
        except Exception:
            pass
