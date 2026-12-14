"""
Personal user settings inline keyboards.
"""

from __future__ import annotations

from typing import Any, Dict

from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def _mark(label: str, active: bool) -> str:
    return f"✓ {label}" if active else label


def user_settings_keyboard(us: Dict[str, Any]) -> InlineKeyboardMarkup:
    codec = us.get("default_codec", "libx264")
    fmt = us.get("default_format", "mp4")
    crf = int(us.get("default_crf", 23))
    preset = us.get("default_preset", "medium")
    res = us.get("default_resolution", "original")
    acodec = us.get("default_audio_codec", "aac")
    force_sub = bool(us.get("force_subtitle", False))
    rem_meta = bool(us.get("remove_metadata", False))
    auto_enc = bool(us.get("auto_encode", False))
    notify = bool(us.get("notify_pref", True))
    wm_on = bool((us.get("watermark_pref") or {}).get("enabled", False))

    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(_mark("H.264", codec == "libx264"), callback_data="uset:vc:libx264"),
                InlineKeyboardButton(_mark("H.265", codec == "libx265"), callback_data="uset:vc:libx265"),
                InlineKeyboardButton(_mark("AV1", codec == "libsvtav1"), callback_data="uset:vc:libsvtav1"),
            ],
            [
                InlineKeyboardButton(_mark("MP4", fmt == "mp4"), callback_data="uset:fmt:mp4"),
                InlineKeyboardButton(_mark("MKV", fmt == "mkv"), callback_data="uset:fmt:mkv"),
                InlineKeyboardButton(_mark("AVI", fmt == "avi"), callback_data="uset:fmt:avi"),
            ],
            [
                InlineKeyboardButton(_mark("CRF 18", crf == 18), callback_data="uset:crf:18"),
                InlineKeyboardButton(_mark("CRF 23", crf == 23), callback_data="uset:crf:23"),
                InlineKeyboardButton(_mark("CRF 28", crf == 28), callback_data="uset:crf:28"),
                InlineKeyboardButton("Custom CRF", callback_data="uset:ask:crf"),
            ],
            [
                InlineKeyboardButton(_mark("Fast", preset == "fast"), callback_data="uset:pre:fast"),
                InlineKeyboardButton(_mark("Medium", preset == "medium"), callback_data="uset:pre:medium"),
                InlineKeyboardButton(_mark("Slow", preset == "slow"), callback_data="uset:pre:slow"),
            ],
            [
                InlineKeyboardButton(_mark("Orig", res == "original"), callback_data="uset:res:original"),
                InlineKeyboardButton(_mark("1080p", res == "1080p"), callback_data="uset:res:1080p"),
                InlineKeyboardButton(_mark("720p", res == "720p"), callback_data="uset:res:720p"),
                InlineKeyboardButton(_mark("480p", res == "480p"), callback_data="uset:res:480p"),
            ],
            [
                InlineKeyboardButton(_mark("Copy", acodec == "copy"), callback_data="uset:ac:copy"),
                InlineKeyboardButton(_mark("AAC", acodec == "aac"), callback_data="uset:ac:aac"),
                InlineKeyboardButton(_mark("OPUS", acodec == "opus"), callback_data="uset:ac:opus"),
                InlineKeyboardButton(_mark("MP3", acodec == "mp3"), callback_data="uset:ac:mp3"),
            ],
            [
                InlineKeyboardButton(f"Audio BR: {us.get('audio_bitrate', '128k')}", callback_data="uset:ask:abr"),
                InlineKeyboardButton(f"Channels: {us.get('audio_channels', 'stereo')}", callback_data="uset:chcycle"),
                InlineKeyboardButton(f"SR: {us.get('sample_rate', 48000)}", callback_data="uset:srcycle"),
            ],
            [
                InlineKeyboardButton(
                    f"Force Sub: {'🟢' if force_sub else '🔴'}",
                    callback_data="uset:tog:force_subtitle",
                ),
                InlineKeyboardButton(
                    f"Sub Lang: {us.get('preferred_sub_lang', 'eng')}",
                    callback_data="uset:ask:sublang",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Strip Meta: {'🟢' if rem_meta else '🔴'}",
                    callback_data="uset:tog:remove_metadata",
                ),
                InlineKeyboardButton(
                    f"Auto Watermark: {'🟢' if wm_on else '🔴'}",
                    callback_data="uset:togwm",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Auto Encode: {'🟢' if auto_enc else '🔴'}",
                    callback_data="uset:tog:auto_encode",
                ),
                InlineKeyboardButton(
                    f"Notify: {'🟢' if notify else '🔴'}",
                    callback_data="uset:tog:notify_pref",
                ),
            ],
            [
                InlineKeyboardButton("🔄 Reset to Defaults", callback_data="uset:reset"),
                InlineKeyboardButton("🏠 Home", callback_data="menu:start"),
            ],
        ]
    )
