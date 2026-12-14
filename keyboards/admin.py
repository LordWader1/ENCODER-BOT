"""
Admin dashboard, user management, limits, premium, groups, force-sub, encoding config,
broadcast, statistics, roles, and maintenance keyboards.
"""

from __future__ import annotations

from typing import Any, Dict, List

from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def admin_main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("👥 Users", callback_data="adm:users"),
                InlineKeyboardButton("💎 Premium", callback_data="adm:prem"),
            ],
            [
                InlineKeyboardButton("⚖️ Free/Prem Limits", callback_data="adm:lim"),
                InlineKeyboardButton("🏢 Groups", callback_data="adm:grp"),
            ],
            [
                InlineKeyboardButton("📢 Force Sub", callback_data="adm:fsub"),
                InlineKeyboardButton("⚙️ Encoding Config", callback_data="adm:enc"),
            ],
            [
                InlineKeyboardButton("📣 Broadcast", callback_data="adm:bc"),
                InlineKeyboardButton("📈 Statistics", callback_data="adm:stats"),
            ],
            [
                InlineKeyboardButton("🛡️ Admin Roles", callback_data="adm:roles"),
                InlineKeyboardButton("🔧 Access & Maint", callback_data="adm:maint"),
            ],
            [
                InlineKeyboardButton("🔄 Refresh", callback_data="adm:home"),
                InlineKeyboardButton("🏠 User Home", callback_data="menu:start"),
            ],
        ]
    )


def admin_users_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🔍 Search User by ID", callback_data="adm:usr:search")],
            [
                InlineKeyboardButton("📋 Recent Users", callback_data="adm:usr:list:0"),
                InlineKeyboardButton("🚫 Banned Users", callback_data="adm:usr:banned:0"),
            ],
            [InlineKeyboardButton("⬅️ Back to Admin", callback_data="adm:home")],
        ]
    )


def admin_user_detail_keyboard(user_doc: Dict[str, Any]) -> InlineKeyboardMarkup:
    uid = user_doc["user_id"]
    banned = bool(user_doc.get("banned"))
    prem = bool(user_doc.get("premium_status"))
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✅ Unban User" if banned else "🚫 Ban User",
                    callback_data=f"adm:usr:{'unban' if banned else 'ban'}:{uid}",
                ),
                InlineKeyboardButton(
                    "❌ Remove Premium" if prem else "💎 Grant 30d Prem",
                    callback_data=f"adm:usr:{'rmprem' if prem else 'addprem30'}:{uid}",
                ),
            ],
            [
                InlineKeyboardButton("⏳ Custom Prem Days", callback_data=f"adm:usr:premcustom:{uid}"),
                InlineKeyboardButton("♾️ Permanent Prem", callback_data=f"adm:usr:premperm:{uid}"),
            ],
            [
                InlineKeyboardButton("➕ Extend +30d", callback_data=f"adm:usr:premext30:{uid}"),
                InlineKeyboardButton("🔄 Reset Daily Limit", callback_data=f"adm:usr:rstquota:{uid}"),
            ],
            [InlineKeyboardButton("📜 User Activity", callback_data=f"adm:usr:act:{uid}")],
            [InlineKeyboardButton("⬅️ Back to Users", callback_data="adm:users")],
        ]
    )


def admin_limits_keyboard(settings: Dict[str, Any]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Free Size: {settings.get('free_file_size_limit', 1800)} MB",
                    callback_data="adm:lim:ask:free_file_size_limit",
                ),
                InlineKeyboardButton(
                    f"Free Daily: {settings.get('free_daily_limit', 5)}",
                    callback_data="adm:lim:ask:free_daily_limit",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Free Conc: {settings.get('free_concurrent_limit', 1)}",
                    callback_data="adm:lim:ask:free_concurrent_limit",
                ),
                InlineKeyboardButton(
                    f"Free Batch: {settings.get('free_batch_limit', 5)}",
                    callback_data="adm:lim:ask:free_batch_limit",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Prem Size: {settings.get('premium_file_size_limit', 1800)} MB",
                    callback_data="adm:lim:ask:premium_file_size_limit",
                ),
                InlineKeyboardButton(
                    f"Prem Daily: {settings.get('premium_daily_limit', 0) or 'Unlim'}",
                    callback_data="adm:lim:ask:premium_daily_limit",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Prem Conc: {settings.get('premium_concurrent_limit', 2)}",
                    callback_data="adm:lim:ask:premium_concurrent_limit",
                ),
                InlineKeyboardButton(
                    f"Prem Batch: {settings.get('premium_batch_limit', 10)}",
                    callback_data="adm:lim:ask:premium_batch_limit",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Free Merge: {settings.get('free_max_merge_files', 5)} clips",
                    callback_data="adm:lim:ask:free_max_merge_files",
                ),
                InlineKeyboardButton(
                    f"Prem Merge: {settings.get('premium_max_merge_files', 10)} clips",
                    callback_data="adm:lim:ask:premium_max_merge_files",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Free Max Dur: {settings.get('free_max_duration_sec', 0) or 'Unlim'}s",
                    callback_data="adm:lim:ask:free_max_duration_sec",
                ),
                InlineKeyboardButton("🎛️ Free Functions", callback_data="adm:lim:freefuncs"),
            ],
            [
                InlineKeyboardButton("🎬 Free Codecs/Formats", callback_data="adm:lim:freeopts"),
                InlineKeyboardButton("⬅️ Back", callback_data="adm:home"),
            ],
        ]
    )


def admin_groups_keyboard(is_in_group: bool = False) -> InlineKeyboardMarkup:
    rows: List[List[InlineKeyboardButton]] = []
    if is_in_group:
        rows.append([InlineKeyboardButton("✅ Authorize Current Group", callback_data="adm:grp:authcur")])
    rows.extend(
        [
            [
                InlineKeyboardButton("📋 View Authorized Groups", callback_data="adm:grp:list:0"),
                InlineKeyboardButton("🔍 Search Group ID", callback_data="adm:grp:search"),
            ],
            [
                InlineKeyboardButton("🗑️ Remove Group Auth", callback_data="adm:grp:askrm"),
                InlineKeyboardButton("📊 Group Statistics", callback_data="adm:grp:stats"),
            ],
            [InlineKeyboardButton("⬅️ Back to Admin", callback_data="adm:home")],
        ]
    )
    return InlineKeyboardMarkup(rows)


def admin_fsub_keyboard(enabled: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Force Sub: {'🟢 Enabled' if enabled else '🔴 Disabled'}",
                    callback_data="adm:fsub:tog",
                )
            ],
            [
                InlineKeyboardButton("➕ Add Channel", callback_data="adm:fsub:add"),
                InlineKeyboardButton("➖ Remove Channel", callback_data="adm:fsub:rm"),
            ],
            [
                InlineKeyboardButton("✏️ Edit Message", callback_data="adm:fsub:msg"),
                InlineKeyboardButton("📋 View Channels", callback_data="adm:fsub:list"),
            ],
            [InlineKeyboardButton("⬅️ Back to Admin", callback_data="adm:home")],
        ]
    )


def admin_encoding_keyboard(settings: Dict[str, Any]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Codec: {settings.get('default_codec', 'libx264')}",
                    callback_data="adm:enc:ask:default_codec",
                ),
                InlineKeyboardButton(
                    f"Format: {settings.get('default_format', 'mp4')}",
                    callback_data="adm:enc:ask:default_format",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"CRF: {settings.get('default_crf', 23)}",
                    callback_data="adm:enc:ask:default_crf",
                ),
                InlineKeyboardButton(
                    f"Preset: {settings.get('default_preset', 'medium')}",
                    callback_data="adm:enc:ask:default_preset",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Max FFmpeg: {settings.get('max_ffmpeg_processes', 2)}",
                    callback_data="adm:enc:ask:max_ffmpeg_processes",
                ),
                InlineKeyboardButton(
                    f"Max Conc: {settings.get('concurrent_job_limit', 2)}",
                    callback_data="adm:enc:ask:concurrent_job_limit",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Max Dur(s): {settings.get('max_encoding_duration', 7200)}",
                    callback_data="adm:enc:ask:max_encoding_duration",
                ),
                InlineKeyboardButton(
                    f"HW Accel: {'🟢' if settings.get('hw_accel_enabled', True) else '🔴'}",
                    callback_data="adm:enc:tog:hw_accel_enabled",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Auto Cleanup: {'🟢' if settings.get('auto_cleanup', True) else '🔴'}",
                    callback_data="adm:enc:tog:auto_cleanup",
                ),
                InlineKeyboardButton(
                    f"TZ: {settings.get('timezone', 'UTC')}",
                    callback_data="adm:enc:ask:timezone",
                ),
            ],
            [InlineKeyboardButton("⬅️ Back to Admin", callback_data="adm:home")],
        ]
    )


def admin_maintenance_keyboard(settings: Dict[str, Any]) -> InlineKeyboardMarkup:
    maint = bool(settings.get("maintenance_mode", False))
    stop_new = bool(settings.get("stop_new_jobs", False))
    pm_on = bool(settings.get("pm_mode_enabled", True))
    inline_on = bool(settings.get("inline_mode_enabled", True))
    grp_on = bool(settings.get("group_mode_enabled", True))
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"PM Tasks: {'🟢 Open' if pm_on else '🔴 Closed'}",
                    callback_data="adm:acc:pm",
                ),
                InlineKeyboardButton(
                    f"Inline Mode: {'🟢 Open' if inline_on else '🔴 Closed'}",
                    callback_data="adm:acc:inline",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Group Mode: {'🟢 Open' if grp_on else '🔴 Closed'}",
                    callback_data="adm:acc:group",
                ),
                InlineKeyboardButton(
                    "🟢 Maint OFF" if maint else "🔧 Maint ON",
                    callback_data="adm:maint:tog",
                ),
            ],
            [
                InlineKeyboardButton(
                    "▶️ Resume New Jobs" if stop_new else "⏸ Stop New Jobs",
                    callback_data="adm:maint:stopnew",
                ),
                InlineKeyboardButton("♻️ Process Restart", callback_data="adm:maint:restart"),
            ],
            [
                InlineKeyboardButton("🗑️ Cancel Queued Jobs", callback_data="adm:maint:cancelq"),
                InlineKeyboardButton("🛑 Cancel Active Jobs", callback_data="adm:maint:cancela"),
            ],
            [InlineKeyboardButton("⬅️ Back to Admin", callback_data="adm:home")],
        ]
    )


def admin_broadcast_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🌍 All Users", callback_data="adm:bc:target:all"),
                InlineKeyboardButton("💎 Premium Users", callback_data="adm:bc:target:premium"),
            ],
            [
                InlineKeyboardButton("🆓 Free Users", callback_data="adm:bc:target:free"),
                InlineKeyboardButton("🏢 Authorized Groups", callback_data="adm:bc:target:groups"),
            ],
            [InlineKeyboardButton("⬅️ Back to Admin", callback_data="adm:home")],
        ]
    )
