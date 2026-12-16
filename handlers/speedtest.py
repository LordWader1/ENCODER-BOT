"""
/speedtest command handler measuring download speed, upload speed, and latency.
"""

from __future__ import annotations

import asyncio

from pyrogram import Client, filters
from pyrogram.types import Message

from utils.formatting import escape_html, progress_bar
from utils.logger import logger
from utils.permissions import check_user_not_banned


def _run_speedtest_sync() -> dict:
    import speedtest  # type: ignore

    st = speedtest.Speedtest(secure=True)
    st.get_best_server()
    dl_bps = st.download()
    ul_bps = st.upload(pre_allocate=False)
    res = st.results.dict()
    return {
        "download_mbps": dl_bps / 1_000_000.0,
        "upload_mbps": ul_bps / 1_000_000.0,
        "ping_ms": float(res.get("ping", 0.0)),
        "server": res.get("server", {}),
        "client": res.get("client", {}),
    }


def register_speedtest_handlers(app: Client) -> None:
    @app.on_message(filters.command("speedtest"))
    async def cmd_speedtest(client: Client, message: Message) -> None:
        if not await check_user_not_banned(message):
            return
        status_msg = await message.reply_text("🚀 Running server speedtest... Please wait 15–30 seconds.")
        loop = asyncio.get_running_loop()
        try:
            data = await asyncio.wait_for(loop.run_in_executor(None, _run_speedtest_sync), timeout=90)
            dl = data["download_mbps"]
            ul = data["upload_mbps"]
            ping = data["ping_ms"]
            srv = data.get("server") or {}
            dl_bar = progress_bar(min(100.0, (dl / 1000.0) * 100.0), length=10)
            ul_bar = progress_bar(min(100.0, (ul / 1000.0) * 100.0), length=10)

            text = (
                f"⚡ <b>SERVER SPEEDTEST REPORT</b>\n\n"
                f"⬇️ <b>Download:</b> <code>{dl:.2f} Mbps</code>\n"
                f"   {dl_bar}\n"
                f"⬆️ <b>Upload:</b> <code>{ul:.2f} Mbps</code>\n"
                f"   {ul_bar}\n"
                f"🏓 <b>Latency (Ping):</b> <code>{ping:.1f} ms</code>\n\n"
                f"🌍 <b>Test Server:</b> {escape_html(str(srv.get('sponsor', 'Unknown')))} "
                f"({escape_html(str(srv.get('name', '')))}, {escape_html(str(srv.get('country', '')))})"
            )
            await status_msg.edit_text(text)
        except Exception as exc:
            logger.warning("Speedtest failed: %s", exc)
            await status_msg.edit_text(f"❌ Speedtest failed: <code>{escape_html(str(exc)[:300])}</code>")
