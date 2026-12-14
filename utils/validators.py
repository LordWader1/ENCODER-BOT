"""
Input validation, filename sanitization, SSRF protection, and safe FFmpeg parameter checks.
"""

from __future__ import annotations

import asyncio
import ipaddress
import os
import re
import socket
from typing import Iterable, List, Optional, Tuple
from urllib.parse import urlparse


ALLOWED_SCHEMES = {"http", "https"}
SUPPORTED_VIDEO_EXTS = {
    ".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv", ".m4v", ".ts", ".mpeg", ".mpg", ".3gp"
}
SUPPORTED_SUBTITLE_EXTS = {".srt", ".ass", ".ssa", ".vtt"}
SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

# Whitelisted safe FFmpeg extra flags and allowed argument patterns
SAFE_FFMPEG_FLAGS = {
    "-tune",
    "-profile:v",
    "-level",
    "-pix_fmt",
    "-g",
    "-bf",
    "-refs",
    "-b_strategy",
    "-aq-mode",
    "-rc-lookahead",
    "-movflags",
    "-x264-params",
    "-x265-params",
    "-sc_threshold",
    "-keyint_min",
    "-color_primaries",
    "-color_trc",
    "-colorspace",
    "-threads",
}
_SAFE_VALUE_RE = re.compile(r"^[A-Za-z0-9_.:,=+/-]+$")
_DISALLOWED_HOSTNAMES = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}


def sanitize_filename(filename: str | None, default: str = "video.mp4") -> str:
    if not filename:
        return default
    name = os.path.basename(filename.replace("\\", "/")).strip()
    name = name.replace("\x00", "")
    # Keep safe characters, replace others with underscore
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name or name in {".", ".."}:
        return default
    if len(name) > 150:
        stem, ext = os.path.splitext(name)
        name = f"{stem[:140]}{ext[:10]}"
    return name


def is_supported_video_filename(filename: str | None, mime_type: str | None = None) -> bool:
    if mime_type and mime_type.startswith("video/"):
        return True
    if not filename:
        return False
    _, ext = os.path.splitext(filename.lower())
    return ext in SUPPORTED_VIDEO_EXTS


def is_supported_subtitle_filename(filename: str | None) -> bool:
    if not filename:
        return False
    _, ext = os.path.splitext(filename.lower())
    return ext in SUPPORTED_SUBTITLE_EXTS


def is_supported_image_filename(filename: str | None, mime_type: str | None = None) -> bool:
    if mime_type and mime_type.startswith("image/"):
        return True
    if not filename:
        return False
    _, ext = os.path.splitext(filename.lower())
    return ext in SUPPORTED_IMAGE_EXTS


def is_ip_disallowed(ip_str: str) -> bool:
    """Returns True if the IP is loopback, private, link-local, multicast, reserved, or unspecified."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    )


def validate_url_syntax(url: str) -> Tuple[bool, str]:
    """Validates basic URL scheme, host, and credential safety before DNS resolution."""
    if not url or not isinstance(url, str):
        return False, "Empty URL."
    url = url.strip()
    if len(url) > 2048:
        return False, "URL exceeds maximum allowed length."
    if any(ch in url for ch in ("\r", "\n", "\x00", " ")):
        return False, "URL contains illegal whitespace or control characters."

    parsed = urlparse(url)
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        return False, f"Unsupported URL scheme '{parsed.scheme}'. Only HTTP and HTTPS are allowed."
    if not parsed.netloc or not parsed.hostname:
        return False, "URL does not contain a valid hostname."
    if parsed.username or parsed.password:
        return False, "URLs with embedded credentials are not permitted."

    hostname = parsed.hostname.lower().rstrip(".")
    if hostname in _DISALLOWED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        return False, f"Access to internal hostname '{hostname}' is blocked."

    # Direct IP literal check
    try:
        ipaddress.ip_address(hostname)
        if is_ip_disallowed(hostname):
            return False, f"Access to non-public IP '{hostname}' is blocked."
    except ValueError:
        pass

    return True, ""


async def validate_url_ssrf(url: str) -> Tuple[bool, str, List[str]]:
    """
    Validates URL syntax AND resolves DNS asynchronously to verify all resolved IPs are public.
    Returns (is_valid, error_message, resolved_ips).
    """
    ok, err = validate_url_syntax(url)
    if not ok:
        return False, err, []

    parsed = urlparse(url.strip())
    hostname = parsed.hostname
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)

    # Check if IP literal
    try:
        ip = ipaddress.ip_address(hostname)
        if is_ip_disallowed(str(ip)):
            return False, "Target IP address is restricted.", []
        return True, "", [str(ip)]
    except ValueError:
        pass

    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return False, f"Could not resolve hostname '{hostname}'.", []
    except Exception as exc:
        return False, f"DNS lookup failed: {exc}", []

    resolved: List[str] = []
    for info in infos:
        sockaddr = info[4]
        ip_str = sockaddr[0]
        # Strip IPv6 scope ID if present
        ip_clean = ip_str.split("%")[0]
        if is_ip_disallowed(ip_clean):
            return False, f"Resolved IP '{ip_clean}' is in a restricted network range.", []
        if ip_clean not in resolved:
            resolved.append(ip_clean)

    if not resolved:
        return False, "Hostname resolved to no valid IP addresses.", []

    return True, "", resolved


def validate_custom_ffmpeg_params(raw_params: str) -> Tuple[bool, List[str], str]:
    """
    Parses and strictly validates custom FFmpeg encoding parameters against a whitelist.
    Never uses shell=True and prevents filter/input/protocol injection.
    Returns (valid, tokens, error_message).
    """
    if not raw_params or not raw_params.strip():
        return True, [], ""

    tokens = raw_params.strip().split()
    if len(tokens) > 20:
        return False, [], "Too many custom parameters (max 20 tokens)."

    validated: List[str] = []
    i = 0
    while i < len(tokens):
        flag = tokens[i]
        if flag not in SAFE_FFMPEG_FLAGS:
            return False, [], (
                f"Parameter '{flag}' is not allowed. Permitted flags: "
                + ", ".join(sorted(SAFE_FFMPEG_FLAGS))
            )
        if i + 1 >= len(tokens):
            return False, [], f"Flag '{flag}' requires a value."
        val = tokens[i + 1]
        if not _SAFE_VALUE_RE.match(val) or len(val) > 80:
            return False, [], f"Unsafe value '{val}' for '{flag}'."
        validated.extend([flag, val])
        i += 2

    return True, validated, ""


def validate_custom_resolution(value: str) -> Optional[Tuple[int, int]]:
    """Validates WxH string like '1280x720'. Ensures even numbers between 128 and 7680."""
    m = re.match(r"^\s*(\d{3,4})\s*[xX:]\s*(\d{3,4})\s*$", value or "")
    if not m:
        return None
    w, h = int(m.group(1)), int(m.group(2))
    if w < 128 or h < 128 or w > 7680 or h > 4320:
        return None
    # Force even dimensions for H.264/H.265
    w -= w % 2
    h -= h % 2
    return w, h


def check_callback_length(data: str) -> str:
    """Ensures callback_data never exceeds Telegram's 64-byte UTF-8 limit."""
    encoded = data.encode("utf-8")
    if len(encoded) > 64:
        raise ValueError(f"Callback data exceeds 64 bytes ({len(encoded)}): {data}")
    return data
