"""
Telegram media downloader and SSRF-safe direct HTTP/HTTPS downloader.
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Optional
from urllib.parse import unquote, urljoin, urlparse

import aiohttp
from pyrogram import Client
from pyrogram.errors import FloodWait
from pyrogram.types import Message

from config import config
from services.cleanup import check_system_resources
from services.progress import ProgressReporter, format_transfer_progress
from utils.logger import logger
from utils.validators import sanitize_filename, validate_url_ssrf


class DownloadCancelledError(Exception):
    pass


class DownloadSizeExceededError(Exception):
    pass


async def download_telegram_media(
    client: Client,
    message: Message,
    dest_dir: str,
    job_id: str,
    max_bytes: int,
    reporter: Optional[ProgressReporter],
    cancel_event: asyncio.Event,
    file_name_hint: str = "video.mp4",
    max_retries: int = 3,
) -> str:
    """Downloads Telegram video/document with progress reporting, retries, and cancellation."""
    os.makedirs(dest_dir, exist_ok=True)
    safe_name = sanitize_filename(file_name_hint, "video.mp4")
    dest_path = os.path.join(dest_dir, safe_name)

    media_obj = message.video or message.document or message.animation
    expected_size = getattr(media_obj, "file_size", 0) or 0
    if max_bytes > 0 and expected_size > max_bytes:
        raise DownloadSizeExceededError(
            f"File size ({expected_size / (1024 * 1024):.1f} MB) exceeds allowed limit "
            f"({max_bytes / (1024 * 1024):.0f} MB)."
        )

    last_exc: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        if cancel_event.is_set():
            raise DownloadCancelledError("Download cancelled.")

        started_at = time.monotonic()
        loop = asyncio.get_running_loop()

        def _progress_cb(current: int, total: int) -> None:
            if cancel_event.is_set():
                raise DownloadCancelledError("Download cancelled.")
            if reporter:
                text = format_transfer_progress(
                    "⬇️ DOWNLOADING TELEGRAM MEDIA",
                    safe_name,
                    current,
                    total or expected_size,
                    started_at,
                    job_id,
                )
                asyncio.run_coroutine_threadsafe(reporter.update(text), loop)

        try:
            downloaded = await asyncio.wait_for(
                client.download_media(
                    message,
                    file_name=dest_path,
                    progress=_progress_cb,
                ),
                timeout=config.DOWNLOAD_TIMEOUT_SECONDS,
            )
            if cancel_event.is_set():
                raise DownloadCancelledError("Download cancelled.")
            if not downloaded or not os.path.exists(downloaded):
                raise RuntimeError("Telegram download returned no file.")
            actual_size = os.path.getsize(downloaded)
            if max_bytes > 0 and actual_size > max_bytes:
                os.remove(downloaded)
                raise DownloadSizeExceededError("Downloaded file exceeds allowed limit.")
            return downloaded
        except DownloadCancelledError:
            raise
        except DownloadSizeExceededError:
            raise
        except FloodWait as fw:
            wait_s = min(int(getattr(fw, "value", 5)) + 1, 60)
            logger.warning("FloodWait during Telegram download (attempt %d): %ss", attempt, wait_s)
            await asyncio.sleep(wait_s)
            last_exc = fw
        except Exception as exc:
            last_exc = exc
            logger.warning("Telegram download attempt %d/%d failed: %s", attempt, max_retries, exc)
            if attempt < max_retries:
                await asyncio.sleep(2 * attempt)

    raise RuntimeError(f"Failed to download Telegram media after {max_retries} attempts: {last_exc}")


async def download_direct_url(
    url: str,
    dest_dir: str,
    job_id: str,
    max_bytes: int,
    reporter: Optional[ProgressReporter],
    cancel_event: asyncio.Event,
    timeout_seconds: Optional[int] = None,
    max_redirects: int = 5,
) -> str:
    """
    Downloads media from an HTTP/HTTPS URL with strict SSRF protection, manual redirect
    validation, streaming size enforcement, timeout, and cancellation.
    """
    os.makedirs(dest_dir, exist_ok=True)
    total_timeout = int(timeout_seconds or config.DOWNLOAD_TIMEOUT_SECONDS)

    ok, err, _ = await validate_url_ssrf(url)
    if not ok:
        raise ValueError(f"URL rejected: {err}")

    timeout = aiohttp.ClientTimeout(total=total_timeout, connect=20, sock_read=60)
    headers = {"User-Agent": "VideoEncoderBot/1.0"}

    current_url = url.strip()
    dest_path: Optional[str] = None

    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
        response: Optional[aiohttp.ClientResponse] = None
        try:
            for hop in range(max_redirects + 1):
                if cancel_event.is_set():
                    raise DownloadCancelledError("Download cancelled.")

                ok, err, _ = await validate_url_ssrf(current_url)
                if not ok:
                    raise ValueError(f"Redirect URL rejected: {err}")

                resp = await session.get(current_url, allow_redirects=False)
                if resp.status in {301, 302, 303, 307, 308}:
                    loc = resp.headers.get("Location")
                    await resp.release()
                    if not loc:
                        raise ValueError("Redirect response missing Location header.")
                    if hop >= max_redirects:
                        raise ValueError("Too many HTTP redirects.")
                    current_url = urljoin(current_url, loc)
                    continue

                response = resp
                break

            if response is None:
                raise RuntimeError("No HTTP response received.")

            if response.status >= 400:
                raise RuntimeError(f"HTTP error {response.status}: {response.reason}")

            content_len = int(response.headers.get("Content-Length") or 0)
            if max_bytes > 0 and content_len > max_bytes:
                raise DownloadSizeExceededError(
                    f"Remote file ({content_len / (1024 * 1024):.1f} MB) exceeds limit "
                    f"({max_bytes / (1024 * 1024):.0f} MB)."
                )

            if content_len > 0:
                ok_res, res_err = check_system_resources(required_mb=(content_len / (1024 * 1024)) * 1.2)
                if not ok_res:
                    raise RuntimeError(res_err)

            # Determine filename from Content-Disposition or URL path
            filename = ""
            cd = response.headers.get("Content-Disposition", "")
            if "filename=" in cd:
                part = cd.split("filename=", 1)[1].split(";")[0].strip().strip('"\'')
                filename = unquote(part)
            if not filename:
                parsed_path = urlparse(current_url).path
                filename = unquote(os.path.basename(parsed_path)) or f"direct_{job_id}.mp4"

            safe_name = sanitize_filename(filename, f"direct_{job_id}.mp4")
            dest_path = os.path.join(dest_dir, safe_name)

            downloaded = 0
            started_at = time.monotonic()

            with open(dest_path, "wb") as fh:
                async for chunk in response.content.iter_chunked(256 * 1024):
                    if cancel_event.is_set():
                        raise DownloadCancelledError("Download cancelled.")
                    downloaded += len(chunk)
                    if max_bytes > 0 and downloaded > max_bytes:
                        raise DownloadSizeExceededError(
                            f"Download aborted: size exceeded {max_bytes / (1024 * 1024):.0f} MB limit."
                        )
                    fh.write(chunk)
                    if reporter:
                        text = format_transfer_progress(
                            "🌐 DOWNLOADING DIRECT URL",
                            safe_name,
                            downloaded,
                            content_len,
                            started_at,
                            job_id,
                        )
                        await reporter.update(text)

            if downloaded == 0:
                raise RuntimeError("Downloaded file is empty.")

            return dest_path
        except Exception:
            if dest_path and os.path.exists(dest_path):
                try:
                    os.remove(dest_path)
                except OSError:
                    pass
            raise
        finally:
            if response is not None:
                response.release()
