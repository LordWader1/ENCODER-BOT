"""
/status, /queue, /cancel, and job cancellation callback handlers.
"""

from __future__ import annotations

from pyrogram import Client, filters
from pyrogram.types import CallbackQuery, Message

from database import db
from services.cleanup import get_system_metrics
from services.ffmpeg import detect_hardware_encoders, is_ffmpeg_available
from services.queue import queue_manager
from utils.formatting import escape_html, format_bytes, format_duration
from utils.permissions import check_user_not_banned, is_bot_admin


def register_status_handlers(app: Client) -> None:
    @app.on_message(filters.command("status"))
    async def cmd_status(client: Client, message: Message) -> None:
        if not await check_user_not_banned(message):
            return
        m = get_system_metrics()
        hw = await detect_hardware_encoders()
        hw_str = ", ".join(hw.values()) if hw else "None (Software)"
        ff_ok = "Available" if is_ffmpeg_available() else "Missing"
        text = (
            f"📡 <b>SYSTEM &amp; WORKER STATUS</b>\n\n"
            f"🖥 <b>CPU Usage:</b> {m['cpu_percent']:.1f}%\n"
            f"🧠 <b>RAM:</b> {m['ram_used_mb']:.0f} / {m['ram_total_mb']:.0f} MB ({m['ram_percent']:.1f}%)\n"
            f"💾 <b>Disk:</b> {m['disk_used_gb']:.1f} / {m['disk_total_gb']:.1f} GB "
            f"(Free: {m['disk_free_mb']:.0f} MB)\n"
            f"⏱ <b>Bot Uptime:</b> {format_duration(queue_manager.uptime_seconds)}\n"
            f"🎬 <b>FFmpeg:</b> {ff_ok} | <b>HW Encoders:</b> {escape_html(hw_str)}\n\n"
            f"⚙️ <b>Active Jobs:</b> {queue_manager.active_count}\n"
            f"📥 <b>Pending Queue:</b> {queue_manager.pending_count}\n"
            f"👷 <b>Workers:</b> {queue_manager.worker_count}"
        )
        await message.reply_text(text)

    @app.on_message(filters.command("queue"))
    async def cmd_queue(client: Client, message: Message) -> None:
        if not await check_user_not_banned(message):
            return
        active = await db.list_jobs(
            {"status": {"$in": ["downloading", "encoding", "uploading"]}}, limit=15
        )
        pending = await db.list_jobs({"status": "queued"}, limit=15)

        lines = ["📋 <b>ENCODING QUEUE</b>\n"]
        if not active and not pending:
            lines.append("Queue is currently empty.")
        else:
            if active:
                lines.append("<b>Active Jobs:</b>")
                for j in active:
                    lines.append(
                        f"• <code>{j['job_id']}</code> | {j['status'].upper()} | "
                        f"<code>{escape_html(j.get('file_name', 'media'))}</code> "
                        f"({format_bytes(j.get('file_size'))})"
                    )
            if pending:
                lines.append("\n<b>Pending Jobs:</b>")
                for idx, j in enumerate(pending, start=1):
                    lines.append(
                        f"{idx}. <code>{j['job_id']}</code> | "
                        f"<code>{escape_html(j.get('file_name', 'media'))}</code>"
                    )
        await message.reply_text("\n".join(lines))

    @app.on_message(filters.command("cancel"))
    async def cmd_cancel(client: Client, message: Message) -> None:
        if not await check_user_not_banned(message):
            return
        user = message.from_user
        assert user is not None
        args = message.text.split(maxsplit=1) if message.text else []
        job_id = args[1].strip() if len(args) > 1 else ""

        if not job_id:
            # Cancel user's most recent active/queued job
            jobs = await db.list_jobs(
                {
                    "user_id": user.id,
                    "status": {"$in": ["queued", "downloading", "encoding", "uploading"]},
                },
                limit=1,
            )
            if not jobs:
                await message.reply_text("ℹ️ You have no active or queued jobs to cancel. Pass <code>/cancel &lt;job_id&gt;</code> for a specific job.")
                return
            job_id = jobs[0]["job_id"]

        job = await db.get_job(job_id)
        if not job:
            await message.reply_text(f"❌ Job <code>{escape_html(job_id)}</code> not found.")
            return
        if job["user_id"] != user.id and not await is_bot_admin(user.id):
            await message.reply_text("⛔ You can only cancel your own jobs.")
            return

        _, msg = await queue_manager.cancel_job(job_id, cancelled_by=user.id)
        await message.reply_text(msg)

    @app.on_callback_query(filters.regex(r"^job:cancel:([a-zA-Z0-9_-]+)$"))
    async def cb_cancel_job(client: Client, query: CallbackQuery) -> None:
        if not await check_user_not_banned(query):
            return
        job_id = query.data.split(":")[2]
        job = await db.get_job(job_id)
        if not job:
            await query.answer("Job not found.", show_alert=True)
            return
        uid = query.from_user.id
        if job["user_id"] != uid and not await is_bot_admin(uid):
            await query.answer("⛔ Only the job owner or an admin can cancel this job.", show_alert=True)
            return
        _, msg = await queue_manager.cancel_job(job_id, cancelled_by=uid)
        await query.answer("Cancelling job...", show_alert=False)
        try:
            await query.message.edit_text(msg)
        except Exception:
            pass
