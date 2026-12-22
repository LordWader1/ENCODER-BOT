"""
Admin maintenance controls: /maintenance, /restart, and adm:maint* callbacks.
"""

from __future__ import annotations

import asyncio
import os

from pyrogram import Client, filters
from pyrogram.types import CallbackQuery, Message

from database import db
from keyboards.admin import admin_maintenance_keyboard
from services.queue import queue_manager
from utils.logger import logger
from utils.formatting import safe_edit_text
from utils.permissions import has_admin_permission


def _format_maint_text(s: dict) -> str:
    pm_on = bool(s.get("pm_mode_enabled", True))
    inline_on = bool(s.get("inline_mode_enabled", True))
    grp_on = bool(s.get("group_mode_enabled", True))
    return (
        "🔧 <b>ACCESS &amp; MAINTENANCE CONTROLS</b>\n\n"
        f"• Bot PM Tasks: <b>{'🟢 Open' if pm_on else '🔴 Closed (Authorized Groups Only)'}</b>\n"
        f"• Inline Mode: <b>{'🟢 Open' if inline_on else '🔴 Closed'}</b>\n"
        f"• Group Mode: <b>{'🟢 Open' if grp_on else '🔴 Closed'}</b>\n"
        f"• Maintenance Mode: <b>{'🔧 ON' if s.get('maintenance_mode') else '🟢 OFF'}</b>\n"
        f"• Stop New Jobs: <b>{'⏸ ON' if s.get('stop_new_jobs') else '▶️ OFF'}</b>\n"
        f"• Active Jobs: <b>{queue_manager.active_count}</b> | "
        f"Queued Jobs: <b>{queue_manager.pending_count}</b>\n\n"
        "<i>Note: Closing Bot PM Tasks blocks regular users from running encoding tasks in PM while keeping authorized groups active.</i>"
    )


async def perform_graceful_restart() -> None:
    logger.warning("Graceful restart requested by admin.")
    await asyncio.sleep(1.5)
    await queue_manager.stop()
    await db.close()
    os._exit(0)


def register_admin_maintenance(app: Client) -> None:
    @app.on_message(filters.command(["maintenance", "access"]))
    async def cmd_maintenance(client: Client, message: Message) -> None:
        if not message.from_user:
            return
        uid = message.from_user.id
        if not (
            await has_admin_permission(uid, "manage_maintenance")
            or await has_admin_permission(uid, "manage_access")
        ):
            await message.reply_text("⛔ Permission denied.")
            return
        s = await db.get_admin_settings()
        await message.reply_text(_format_maint_text(s), reply_markup=admin_maintenance_keyboard(s))

    @app.on_message(filters.command("pmmode"))
    async def cmd_pmmode(client: Client, message: Message) -> None:
        if not message.from_user or not await has_admin_permission(message.from_user.id, "manage_access"):
            await message.reply_text("⛔ Missing <code>manage_access</code> permission.")
            return
        s = await db.get_admin_settings()
        arg = message.command[1].lower() if len(message.command) > 1 else ""
        if arg in {"on", "open", "true", "enable"}:
            new_val = True
        elif arg in {"off", "close", "false", "disable"}:
            new_val = False
        else:
            new_val = not bool(s.get("pm_mode_enabled", True))
        s = await db.update_admin_settings({"pm_mode_enabled": new_val})
        await message.reply_text(
            f"🔌 Bot PM Tasks are now <b>{'🟢 OPEN' if new_val else '🔴 CLOSED (Authorized Groups Only)'}</b>."
        )

    @app.on_message(filters.command("inlinemode"))
    async def cmd_inlinemode(client: Client, message: Message) -> None:
        if not message.from_user or not await has_admin_permission(message.from_user.id, "manage_access"):
            await message.reply_text("⛔ Missing <code>manage_access</code> permission.")
            return
        s = await db.get_admin_settings()
        arg = message.command[1].lower() if len(message.command) > 1 else ""
        if arg in {"on", "open", "true", "enable"}:
            new_val = True
        elif arg in {"off", "close", "false", "disable"}:
            new_val = False
        else:
            new_val = not bool(s.get("inline_mode_enabled", True))
        s = await db.update_admin_settings({"inline_mode_enabled": new_val})
        await message.reply_text(
            f"🔍 Inline Mode is now <b>{'🟢 OPEN' if new_val else '🔴 CLOSED'}</b>."
        )

    @app.on_message(filters.command("restart"))
    async def cmd_restart(client: Client, message: Message) -> None:
        if not message.from_user or not await has_admin_permission(message.from_user.id, "manage_maintenance"):
            await message.reply_text("⛔ Permission denied.")
            return
        await message.reply_text(
            "♻️ Stopping workers and exiting process cleanly so the process supervisor (Heroku/Docker/systemd) restarts the bot..."
        )
        asyncio.create_task(perform_graceful_restart())

    @app.on_callback_query(filters.regex(r"^adm:maint$"))
    async def cb_maint_home(client: Client, query: CallbackQuery) -> None:
        uid = query.from_user.id
        if not (
            await has_admin_permission(uid, "manage_maintenance")
            or await has_admin_permission(uid, "manage_access")
        ):
            await query.answer("⛔ Permission denied.", show_alert=True)
            return
        s = await db.get_admin_settings()
        await query.answer()
        await safe_edit_text(query.message, _format_maint_text(s), reply_markup=admin_maintenance_keyboard(s))

    @app.on_callback_query(filters.regex(r"^adm:acc:(pm|inline|group)$"))
    async def cb_access_toggle(client: Client, query: CallbackQuery) -> None:
        if not await has_admin_permission(query.from_user.id, "manage_access"):
            await query.answer("⛔ Missing manage_access permission.", show_alert=True)
            return
        target = query.data.split(":")[2]
        field_map = {
            "pm": "pm_mode_enabled",
            "inline": "inline_mode_enabled",
            "group": "group_mode_enabled",
        }
        field = field_map[target]
        s = await db.get_admin_settings()
        new_val = not bool(s.get(field, True))
        s = await db.update_admin_settings({field: new_val})
        label = {"pm": "Bot PM Tasks", "inline": "Inline Mode", "group": "Group Mode"}[target]
        await query.answer(f"{label}: {'Open' if new_val else 'Closed'}")
        await safe_edit_text(query.message, _format_maint_text(s), reply_markup=admin_maintenance_keyboard(s))

    @app.on_callback_query(filters.regex(r"^adm:maint:(tog|stopnew|cancelq|cancela|restart)$"))
    async def cb_maint_action(client: Client, query: CallbackQuery) -> None:
        if not await has_admin_permission(query.from_user.id, "manage_maintenance"):
            await query.answer("⛔ Permission denied.", show_alert=True)
            return
        action = query.data.split(":")[2]
        s = await db.get_admin_settings()

        if action == "tog":
            s = await db.update_admin_settings({"maintenance_mode": not bool(s.get("maintenance_mode"))})
            await query.answer("Maintenance mode toggled.")
        elif action == "stopnew":
            s = await db.update_admin_settings({"stop_new_jobs": not bool(s.get("stop_new_jobs"))})
            await query.answer("New-job acceptance toggled.")
        elif action == "cancelq":
            cnt = await queue_manager.cancel_all_jobs(statuses=("queued",))
            await query.answer(f"Cancelled {cnt} queued job(s).", show_alert=True)
        elif action == "cancela":
            cnt = await queue_manager.cancel_all_jobs(statuses=("downloading", "encoding", "uploading"))
            await query.answer(f"Sent cancel signal to {cnt} active job(s).", show_alert=True)
        elif action == "restart":
            await query.answer("Restarting process...", show_alert=True)
            await query.message.edit_text(
                "♻️ Exiting worker process cleanly for process-manager restart..."
            )
            asyncio.create_task(perform_graceful_restart())
            return

        await safe_edit_text(query.message, _format_maint_text(s), reply_markup=admin_maintenance_keyboard(s))
