"""
Safe asynchronous direct download link resolver for common file hosts.
Inspired by popular Telegram encoder direct-link resolvers, using native aiohttp
instead of blocking synchronous libraries and pairing every resolved URL with SSRF checks.
"""

from __future__ import annotations

import os
import re
from typing import Optional
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import aiohttp

from utils.validators import validate_url_ssrf


_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}


def _extract_gdrive_id(url: str) -> Optional[str]:
    m = re.search(r"/file/d/([a-zA-Z0-9_-]{10,})", url)
    if m:
        return m.group(1)
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    if "id" in qs and qs["id"]:
        return qs["id"][0]
    return None


async def resolve_direct_url(
    url: str,
    session: Optional[aiohttp.ClientSession] = None,
) -> tuple[str, Optional[str]]:
    """
    Converts supported share links into direct downloadable HTTP/HTTPS URLs when possible.
    Returns (resolved_url, optional_filename_hint).
    Always validates host URLs with validate_url_ssrf before performing helper lookups.
    """
    clean_url = (url or "").strip()
    if not clean_url:
        return clean_url, None

    if clean_url.endswith("?a=view"):
        return clean_url[:-7], None

    parsed = urlparse(clean_url)
    host = (parsed.hostname or "").lower()

    # Dropbox direct download toggle
    if "dropbox.com" in host or "dropboxusercontent.com" in host:
        qs = parse_qs(parsed.query, keep_blank_values=True)
        qs["dl"] = ["1"]
        new_q = urlencode(qs, doseq=True)
        return urlunparse(parsed._replace(query=new_q)), None

    # PixelDrain file link -> direct API stream
    if "pixeldrain.com" in host:
        m = re.search(r"pixeldrain\.com/(?:u|api/file)/([a-zA-Z0-9_-]+)", clean_url)
        if m:
            fid = m.group(1)
            api_url = f"https://pixeldrain.com/api/file/{fid}?download"
            info_url = f"https://pixeldrain.com/api/file/{fid}/info"
            fname: Optional[str] = None
            try:
                ok_info, _, _ = await validate_url_ssrf(info_url)
                if ok_info:
                    own_sess = session is None
                    sess = session or aiohttp.ClientSession(headers=_BROWSER_HEADERS)
                    try:
                        async with sess.get(info_url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                            if resp.status == 200:
                                payload = await resp.json(content_type=None)
                                if isinstance(payload, dict) and payload.get("name"):
                                    fname = str(payload["name"])
                    finally:
                        if own_sess:
                            await sess.close()
            except Exception:
                pass
            return api_url, fname

    # MediaFire share link -> direct download URL
    if "mediafire.com" in host and ("/file/" in parsed.path or "/download/" in parsed.path):
        ok_mf, _, _ = await validate_url_ssrf(clean_url)
        if ok_mf:
            own_sess = session is None
            sess = session or aiohttp.ClientSession(headers=_BROWSER_HEADERS)
            try:
                async with sess.get(
                    clean_url,
                    timeout=aiohttp.ClientTimeout(total=20),
                    allow_redirects=False,
                ) as resp:
                    if resp.status == 200:
                        html_txt = await resp.text(errors="ignore")
                        m_href = re.search(
                            r'aria-label=["\']Download file["\'][^>]*href=["\']([^"\']+)["\']',
                            html_txt,
                            flags=re.IGNORECASE,
                        ) or re.search(
                            r'href=["\'](https?://download[^"\']+)["\']',
                            html_txt,
                            flags=re.IGNORECASE,
                        )
                        if m_href:
                            resolved = m_href.group(1)
                            ok_res, _, _ = await validate_url_ssrf(resolved)
                            if ok_res:
                                return resolved, os.path.basename(urlparse(resolved).path) or None
            except Exception:
                pass
            finally:
                if own_sess:
                    await sess.close()

    # Google Drive public file link -> uc direct download URL (with large-file confirm check)
    if "drive.google.com" in host or "drive.usercontent.google.com" in host:
        fid = _extract_gdrive_id(clean_url)
        if fid:
            uc_url = f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"
            ok_gd, _, _ = await validate_url_ssrf(uc_url)
            if ok_gd:
                return uc_url, None

    return clean_url, None
