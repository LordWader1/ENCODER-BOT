"""
Group authorization and command access control service.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from pyrogram.enums import ChatType
from pyrogram.types import Message

from config import config
from database import db
from utils.permissions import is_bot_admin


async def check_group_access(
    message: Message,
    command_name: str,
) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    """
    Verifies whether a protected command is allowed in the current chat.
    For private chats, returns (True, None, "").
    For groups/supergroups, enforces GROUP_MODE_ENABLED, group authorization,
    encoding_enabled, and allowed_commands.
    """
    if message.chat.type == ChatType.PRIVATE:
        return True, None, ""

    if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        return False, None, "Unsupported chat type."

    adm_settings = await db.get_admin_settings()
    if not adm_settings.get("group_mode_enabled", config.GROUP_MODE_ENABLED):
        return False, None, "⚠️ Group mode is currently disabled by the bot owner."

    group_doc = await db.get_group(message.chat.id)
    if config.GROUP_AUTH_REQUIRED:
        if not group_doc or not group_doc.get("authorized"):
            return (
                False,
                group_doc,
                "🔒 <b>Group Not Authorized</b>\n\n"
                "This group is not authorized to use encoding commands.\n"
                "Ask a bot administrator to run <code>/authorize</code> in this group.",
            )

    if group_doc:
        gs = group_doc.get("group_settings", {})
        if not gs.get("encoding_enabled", True):
            return False, group_doc, "⏸ Encoding is currently disabled in this group."

        allowed_cmds = gs.get("allowed_commands")
        if allowed_cmds is not None and command_name not in allowed_cmds:
            user_id = message.from_user.id if message.from_user else 0
            if not await is_bot_admin(user_id):
                return (
                    False,
                    group_doc,
                    f"⛔ The command <code>/{command_name}</code> is disabled in this group.",
                )

    return True, group_doc, ""
