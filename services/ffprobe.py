"""
Asynchronous FFprobe integration for extracting detailed video, audio, and subtitle metadata.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from utils.logger import logger


@dataclass
class AudioStreamInfo:
    stream_index: int        # Absolute FFmpeg stream index
    audio_order: int         # Relative audio index (0:a:<audio_order>)
    codec: str
    channels: int
    channel_layout: str
    sample_rate: int
    bitrate: int
    language: str
    title: str
    is_default: bool


@dataclass
class SubtitleStreamInfo:
    stream_index: int        # Absolute FFmpeg stream index
    sub_order: int           # Relative subtitle index (0:s:<sub_order>)
    codec: str
    language: str
    title: str
    is_default: bool
    is_forced: bool
    is_text_based: bool


@dataclass
class MediaInfo:
    file_path: str
    file_name: str
    file_size: int
    format_name: str
    duration: float
    bitrate: int
    video_codec: str = "unknown"
    width: int = 0
    height: int = 0
    fps: float = 0.0
    pix_fmt: str = "unknown"
    bit_depth: int = 8
    audio_streams: List[AudioStreamInfo] = field(default_factory=list)
    subtitle_streams: List[SubtitleStreamInfo] = field(default_factory=list)

    @property
    def resolution_str(self) -> str:
        if self.width and self.height:
            return f"{self.width}x{self.height}"
        return "Unknown"

    @property
    def primary_audio_codec(self) -> str:
        if self.audio_streams:
            return self.audio_streams[0].codec
        return "None"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_name": self.file_name,
            "file_size": self.file_size,
            "format_name": self.format_name,
            "duration": self.duration,
            "bitrate": self.bitrate,
            "video_codec": self.video_codec,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "pix_fmt": self.pix_fmt,
            "bit_depth": self.bit_depth,
            "audio_streams": [
                {
                    "stream_index": s.stream_index,
                    "audio_order": s.audio_order,
                    "codec": s.codec,
                    "channels": s.channels,
                    "channel_layout": s.channel_layout,
                    "sample_rate": s.sample_rate,
                    "bitrate": s.bitrate,
                    "language": s.language,
                    "title": s.title,
                    "is_default": s.is_default,
                }
                for s in self.audio_streams
            ],
            "subtitle_streams": [
                {
                    "stream_index": s.stream_index,
                    "sub_order": s.sub_order,
                    "codec": s.codec,
                    "language": s.language,
                    "title": s.title,
                    "is_default": s.is_default,
                    "is_forced": s.is_forced,
                    "is_text_based": s.is_text_based,
                }
                for s in self.subtitle_streams
            ],
        }


TEXT_SUB_CODECS = {"subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text"}


def _parse_fps(rate_str: str | None) -> float:
    if not rate_str or rate_str in {"0/0", "N/A"}:
        return 0.0
    try:
        if "/" in rate_str:
            num, den = rate_str.split("/", 1)
            den_f = float(den)
            if den_f == 0:
                return 0.0
            return round(float(num) / den_f, 3)
        return round(float(rate_str), 3)
    except Exception:
        return 0.0


def is_ffprobe_available() -> bool:
    return shutil.which("ffprobe") is not None


async def probe_media(file_path: str) -> MediaInfo:
    """Runs ffprobe asynchronously and returns structured MediaInfo."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Media file not found: {file_path}")
    if not is_ffprobe_available():
        raise RuntimeError("ffprobe binary is not installed or not in PATH.")

    proc = await asyncio.create_subprocess_exec(
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        file_path,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
    if proc.returncode != 0:
        err = stderr.decode("utf-8", errors="ignore").strip()
        raise RuntimeError(f"ffprobe failed (code {proc.returncode}): {err[:300]}")

    data = json.loads(stdout.decode("utf-8", errors="replace"))
    fmt = data.get("format", {})
    streams = data.get("streams", [])

    file_size = int(fmt.get("size") or os.path.getsize(file_path))
    duration = float(fmt.get("duration") or 0.0)
    bitrate = int(fmt.get("bit_rate") or 0)
    format_name = str(fmt.get("format_name") or "unknown")

    info = MediaInfo(
        file_path=file_path,
        file_name=os.path.basename(file_path),
        file_size=file_size,
        format_name=format_name,
        duration=duration,
        bitrate=bitrate,
    )

    video_found = False
    audio_order = 0
    sub_order = 0

    for st in streams:
        codec_type = st.get("codec_type")
        tags = {str(k).lower(): str(v) for k, v in (st.get("tags") or {}).items()}
        disposition = st.get("disposition") or {}

        if codec_type == "video" and not video_found and not disposition.get("attached_pic"):
            video_found = True
            info.video_codec = str(st.get("codec_name") or "unknown")
            info.width = int(st.get("width") or 0)
            info.height = int(st.get("height") or 0)
            info.fps = _parse_fps(st.get("avg_frame_rate") or st.get("r_frame_rate"))
            info.pix_fmt = str(st.get("pix_fmt") or "unknown")
            bits_raw = st.get("bits_per_raw_sample")
            if bits_raw and str(bits_raw).isdigit():
                info.bit_depth = int(bits_raw)
            elif "10le" in info.pix_fmt or "10be" in info.pix_fmt:
                info.bit_depth = 10
            else:
                info.bit_depth = 8

        elif codec_type == "audio":
            info.audio_streams.append(
                AudioStreamInfo(
                    stream_index=int(st.get("index", 0)),
                    audio_order=audio_order,
                    codec=str(st.get("codec_name") or "unknown"),
                    channels=int(st.get("channels") or 2),
                    channel_layout=str(st.get("channel_layout") or ""),
                    sample_rate=int(st.get("sample_rate") or 48000),
                    bitrate=int(st.get("bit_rate") or 0),
                    language=tags.get("language", "und"),
                    title=tags.get("title", ""),
                    is_default=bool(disposition.get("default", 0)),
                )
            )
            audio_order += 1

        elif codec_type == "subtitle":
            codec_name = str(st.get("codec_name") or "unknown").lower()
            info.subtitle_streams.append(
                SubtitleStreamInfo(
                    stream_index=int(st.get("index", 0)),
                    sub_order=sub_order,
                    codec=codec_name,
                    language=tags.get("language", "und"),
                    title=tags.get("title", ""),
                    is_default=bool(disposition.get("default", 0)),
                    is_forced=bool(disposition.get("forced", 0)),
                    is_text_based=codec_name in TEXT_SUB_CODECS,
                )
            )
            sub_order += 1

    if duration <= 0 and info.bitrate > 0:
        info.duration = (file_size * 8) / info.bitrate

    logger.debug(
        "Probed %s: %s %s %.1fs audio=%d sub=%d",
        info.file_name,
        info.video_codec,
        info.resolution_str,
        info.duration,
        len(info.audio_streams),
        len(info.subtitle_streams),
    )
    return info
