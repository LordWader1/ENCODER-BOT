"""
Force subscription verification callback handler.
"""

from __future__ import annotations

from pyrogram import Client, filters
from pyrogram.enums import ChatType
from pyrogram.types import CallbackQuery

from services.subscription import build_force_sub_keyboard, check_user_subscriptions
from utils.permissions import verify_callback_owner


def register_force_sub_handlers(app: Client) -> None:
    @app.on_callback_query(filters.regex(r"^fsub:verify:(\d+)$"))
    async def cb_verify_fsub(client: Client, query: CallbackQuery) -> None:
        owner_id = int(query.data.split(":")[2])
        if not await verify_callback_owner(query, owner_id, allow_bot_admin=True):
            return
        group_id = (
            query.message.chat.id
            if query.message and query.message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}
            else None
        )
        passed, missing, prompt = await check_user_subscriptions(
            client, query.from_user.id, group_id=group_id
        )
        if passed:
            await query.answer("✅ Subscription verified! You may now use the bot.", show_alert=True)
            try:
                await query.message.edit_text(
                    "✅ <b>Subscription Verified!</b>\n\nYou now have full access. Run your command again."
                )
            except Exception:
                pass
        else:
            await query.answer("❌ You still need to join all required channels.", show_alert=True)
            try:
                await query.message.edit_reply_markup(
                    build_force_sub_keyboard(missing, verify_callback=f"fsub:verify:{owner_id}")
                )
            except Exception:
                pass
