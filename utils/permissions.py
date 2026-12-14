"""
Authorization and permission helpers for bot admins, owners, group admins, and callbacks.
"""

from __future__ import annotations

from typing import Optional

from pyrogram import Client
from pyrogram.enums import ChatMemberStatus, ChatType
from pyrogram.types import CallbackQuery, Message

from config import config
from database import db
from utils.rate_limit import rate_limiter


def is_owner(user_id: int) -> bool:
    return bool(config.OWNER_ID and user_id == config.OWNER_ID)


async def get_admin_record(user_id: int) -> Optional[dict]:
    if is_owner(user_id):
        return {
            "user_id": user_id,
            "role": "owner",
            "permissions": {
                "manage_users": True,
                "manage_limits": True,
                "manage_premium": True,
                "manage_groups": True,
                "manage_channels": True,
                "manage_encoding": True,
                "manage_maintenance": True,
                "manage_access": True,
                "broadcast": True,
                "view_stats": True,
                "manage_admins": True,
            },
        }
    return await db.get_admin(user_id)


async def is_bot_admin(user_id: int) -> bool:
    return (await get_admin_record(user_id)) is not None


async def has_admin_permission(user_id: int, permission: str) -> bool:
    rec = await get_admin_record(user_id)
    if not rec:
        return False
    if rec.get("role") == "owner":
        return True
    return bool(rec.get("permissions", {}).get(permission, False))


async def is_group_admin(client: Client, chat_id: int, user_id: int) -> bool:
    """Checks if user is a Telegram administrator/creator in the group or a bot admin."""
    if await is_bot_admin(user_id):
        return True
    try:
        member = await client.get_chat_member(chat_id, user_id)
        return member.status in {ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR}
    except Exception:
        return False


def is_group_chat(message_or_chat_type) -> bool:
    return message_or_chat_type in {ChatType.GROUP, ChatType.SUPERGROUP}


async def verify_callback_owner(
    query: CallbackQuery,
    owner_user_id: int,
    allow_bot_admin: bool = True,
) -> bool:
    """Protects inline callbacks so only the job/menu owner or an authorized admin can act."""
    uid = query.from_user.id if query.from_user else 0
    if uid == owner_user_id:
        return True
    if allow_bot_admin and await is_bot_admin(uid):
        return True
    await query.answer("⛔ This action belongs to another user.", show_alert=True)
    return False


async def check_user_not_banned(message_or_query: Message | CallbackQuery) -> bool:
    user = message_or_query.from_user
    if not user:
        return False
    doc = await db.ensure_user(user.id, user.username, user.first_name)
    is_adm = await is_bot_admin(user.id)
    if doc.get("banned") and not is_adm:
        text = "🚫 You are banned from using this bot. Contact an administrator if you believe this is an error."
        if isinstance(message_or_query, CallbackQuery):
            await message_or_query.answer(text, show_alert=True)
        else:
            await message_or_query.reply_text(text)
        return False
    if not is_adm:
        allowed, retry_after = rate_limiter.check(user.id)
        if not allowed:
            rtext = f"⏳ Rate limit exceeded. Please wait {retry_after}s before sending more requests."
            if isinstance(message_or_query, CallbackQuery):
                await message_or_query.answer(rtext, show_alert=True)
            else:
                await message_or_query.reply_text(rtext)
            return False
    return True


async def check_pm_access(message_or_query: Message | CallbackQuery) -> bool:
    """
    When Bot PM task access is closed by an administrator (pm_mode_enabled=False),
    regular users cannot run encoding/media tasks in private chat and are directed
    to use authorized groups instead. Authorized bot admins always retain PM access.
    """
    if isinstance(message_or_query, CallbackQuery):
        chat = message_or_query.message.chat if message_or_query.message else None
    else:
        chat = message_or_query.chat

    if not chat or chat.type != ChatType.PRIVATE:
        return True

    user = message_or_query.from_user
    if user and await is_bot_admin(user.id):
        return True

    adm_settings = await db.get_admin_settings()
    if adm_settings.get("pm_mode_enabled", config.PM_MODE_ENABLED):
        return True

    text = (
        "🔒 <b>Bot PM Access Closed</b>\n\n"
        "Running tasks in Private Messages is currently disabled by the administrators.\n"
        "Please run encoding commands inside an <b>authorized Telegram group</b>."
    )
    if isinstance(message_or_query, CallbackQuery):
        await message_or_query.answer(
            "🔒 Bot PM tasks are disabled. Use an authorized group.",
            show_alert=True,
        )
    else:
        await message_or_query.reply_text(text)
    return False
