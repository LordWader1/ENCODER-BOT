"""
Telegram media downloader and SSRF-safe direct HTTP/HTTPS downloader.
Supports multi-connection HTTP Range downloads (when the remote server supports
Accept-Ranges) and common direct-link share resolution with full SSRF validation.
"""

from __future__ import annotations

import asyncio
import math
import os
import time
from typing import Optional
from urllib.parse import unquote, urljoin, urlparse

import aiohttp
from pyrogram import Client, StopTransmission
from pyrogram.errors import FloodWait
from pyrogram.types import Message

from config import config
from services.cleanup import check_system_resources, get_memory_profile
from services.progress import ProgressReporter, format_transfer_progress
from utils.direct_links import resolve_direct_url
from utils.logger import logger
from utils.validators import sanitize_filename, validate_url_ssrf


class DownloadCancelledError(Exception):
    pass


class DownloadSizeExceededError(Exception):
    pass


async def _sleep_interruptible(seconds: float, cancel_event: asyncio.Event) -> None:
    try:
        await asyncio.wait_for(cancel_event.wait(), timeout=max(0.1, seconds))
    except asyncio.TimeoutError:
        return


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

        async def _progress_cb(current: int, total: int) -> None:
            if cancel_event.is_set():
                raise StopTransmission()
            if reporter and reporter.should_update():
                text = format_transfer_progress(
                    "⬇️ DOWNLOADING TELEGRAM MEDIA",
                    safe_name,
                    current,
                    total or expected_size,
                    started_at,
                    job_id,
                )
                await reporter.update(text)

        try:
            dl_task = asyncio.create_task(
                asyncio.wait_for(
                    client.download_media(
                        message,
                        file_name=dest_path,
                        progress=_progress_cb,
                    ),
                    timeout=config.DOWNLOAD_TIMEOUT_SECONDS,
                )
            )
            cancel_wait = asyncio.create_task(cancel_event.wait())
            done, pending = await asyncio.wait(
                [dl_task, cancel_wait],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for p in pending:
                p.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

            if cancel_event.is_set():
                raise DownloadCancelledError("Download cancelled.")
            downloaded = dl_task.result()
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
            if cancel_event.is_set():
                raise DownloadCancelledError("Download cancelled.")
            wait_s = min(int(getattr(fw, "value", 5)) + 1, 60)
            logger.warning("FloodWait during Telegram download (attempt %d): %ss", attempt, wait_s)
            await _sleep_interruptible(wait_s, cancel_event)
            last_exc = fw
        except Exception as exc:
            if cancel_event.is_set():
                raise DownloadCancelledError("Download cancelled.")
            last_exc = exc
            logger.warning("Telegram download attempt %d/%d failed: %s", attempt, max_retries, exc)
            if attempt < max_retries:
                await _sleep_interruptible(2 * attempt, cancel_event)

    raise RuntimeError(f"Failed to download Telegram media after {max_retries} attempts: {last_exc}")


async def _follow_redirects_ssrf_safe(
    session: aiohttp.ClientSession,
    initial_url: str,
    cancel_event: asyncio.Event,
    max_redirects: int = 5,
) -> tuple[aiohttp.ClientResponse, str]:
    current_url = initial_url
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

        return resp, current_url
    raise ValueError("Too many HTTP redirects.")


async def _download_parallel_ranges(
    session: aiohttp.ClientSession,
    final_url: str,
    dest_path: str,
    total_size: int,
    safe_name: str,
    job_id: str,
    reporter: Optional[ProgressReporter],
    cancel_event: asyncio.Event,
    num_conns: int,
) -> bool:
    """
    Downloads a remote file using concurrent HTTP Range requests writing at exact offsets.
    Returns True on success, False if the server refuses Range (non-206) so caller can fall back.
    """
    part_size = max(2 * 1024 * 1024, int(math.ceil(total_size / max(1, num_conns))))
    ranges: list[tuple[int, int]] = []
    pos = 0
    while pos < total_size:
        end = min(total_size - 1, pos + part_size - 1)
        ranges.append((pos, end))
        pos = end + 1

    # Pre-create target file
    with open(dest_path, "wb") as fh:
        fh.truncate(total_size)

    downloaded_total = 0
    write_lock = asyncio.Lock()
    started_at = time.monotonic()

    async def _fetch_range(idx: int, start: int, end: int) -> bool:
        nonlocal downloaded_total
        range_hdr = {"Range": f"bytes={start}-{end}"}
        resp: Optional[aiohttp.ClientResponse] = None
        try:
            resp = await session.get(final_url, headers=range_hdr, allow_redirects=False)
            if resp.status != 206:
                return False
            offset = start
            async for chunk in resp.content.iter_chunked(256 * 1024):
                if cancel_event.is_set():
                    raise DownloadCancelledError("Download cancelled.")
                async with write_lock:
                    with open(dest_path, "r+b") as fh:
                        fh.seek(offset)
                        fh.write(chunk)
                    offset += len(chunk)
                    downloaded_total += len(chunk)
                if reporter and reporter.should_update():
                    text = format_transfer_progress(
                        "🌐 DOWNLOADING DIRECT URL (MULTI-THREAD)",
                        safe_name,
                        downloaded_total,
                        total_size,
                        started_at,
                        job_id,
                    )
                    await reporter.update(text)
            return offset == (end + 1)
        finally:
            if resp is not None:
                resp.release()

    # Probe first range before committing all parallel workers in case server ignores Range
    ok_first = await _fetch_range(0, ranges[0][0], ranges[0][1])
    if not ok_first:
        return False

    if len(ranges) > 1:
        tasks = [
            asyncio.create_task(_fetch_range(i, s, e))
            for i, (s, e) in enumerate(ranges[1:], start=1)
        ]
        try:
            results = await asyncio.gather(*tasks)
            if not all(results):
                return False
        except BaseException:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise

    return os.path.exists(dest_path) and os.path.getsize(dest_path) == total_size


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
    validation, optional multi-connection HTTP Range acceleration, streaming size enforcement,
    timeout, and cancellation.
    """
    os.makedirs(dest_dir, exist_ok=True)
    total_timeout = int(timeout_seconds or config.DOWNLOAD_TIMEOUT_SECONDS)

    ok, err, _ = await validate_url_ssrf(url)
    if not ok:
        raise ValueError(f"URL rejected: {err}")

    timeout = aiohttp.ClientTimeout(total=total_timeout, connect=20, sock_read=60)
    headers = {"User-Agent": "VideoEncoderBot/2.0"}
    dest_path: Optional[str] = None

    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
        resolved_url, hint_name = await resolve_direct_url(url.strip(), session=session)
        ok_res_url, err_res_url, _ = await validate_url_ssrf(resolved_url)
        if not ok_res_url:
            raise ValueError(f"Resolved URL rejected: {err_res_url}")

        response: Optional[aiohttp.ClientResponse] = None
        try:
            response, final_url = await _follow_redirects_ssrf_safe(
                session, resolved_url, cancel_event, max_redirects=max_redirects
            )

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

            filename = ""
            cd = response.headers.get("Content-Disposition", "")
            if "filename=" in cd:
                part = cd.split("filename=", 1)[1].split(";")[0].strip().strip('"\'')
                filename = unquote(part)
            if not filename and hint_name:
                filename = hint_name
            if not filename:
                parsed_path = urlparse(final_url).path
                filename = unquote(os.path.basename(parsed_path)) or f"direct_{job_id}.mp4"

            safe_name = sanitize_filename(filename, f"direct_{job_id}.mp4")
            dest_path = os.path.join(dest_dir, safe_name)

            # Use multi-connection HTTP Range download for large files when supported
            accept_ranges = response.headers.get("Accept-Ranges", "").lower()
            mem = get_memory_profile()
            num_conns = 4 if mem.is_strict_low_memory else max(2, min(10, config.DIRECT_DOWNLOAD_THREADS))
            if (
                accept_ranges == "bytes"
                and content_len >= 4 * 1024 * 1024
                and num_conns > 1
            ):
                response.release()
                response = None
                # Re-validate final_url before parallel Range requests
                ok_final, err_final, _ = await validate_url_ssrf(final_url)
                if not ok_final:
                    raise ValueError(f"Final URL rejected: {err_final}")
                try:
                    if await _download_parallel_ranges(
                        session=session,
                        final_url=final_url,
                        dest_path=dest_path,
                        total_size=content_len,
                        safe_name=safe_name,
                        job_id=job_id,
                        reporter=reporter,
                        cancel_event=cancel_event,
                        num_conns=num_conns,
                    ):
                        return dest_path
                except DownloadCancelledError:
                    raise
                except Exception as exc:
                    logger.debug("Parallel HTTP Range download fallback to single stream: %s", exc)
                # Fall back to single stream cleanly
                response, _ = await _follow_redirects_ssrf_safe(
                    session, final_url, cancel_event, max_redirects=max_redirects
                )
                if response.status >= 400:
                    raise RuntimeError(f"HTTP error {response.status}: {response.reason}")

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
                    if reporter and reporter.should_update():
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
