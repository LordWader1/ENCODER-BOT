"""
Asynchronous FFmpeg encoding runner with real-time progress parsing, cancellation,
timeout enforcement, and automatic hardware-to-software encoder fallback.
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any, Dict, Optional

from config import config
from services.ffmpeg import (
    build_ffmpeg_command,
    build_merge_concat_demuxer_command,
    build_merge_reencode_command,
    detect_av1_sw_encoder,
    detect_hardware_encoders,
    is_ffmpeg_available,
    normalize_video_codec,
    resolve_svtav1_preset,
)
from services.ffprobe import MediaInfo
from services.progress import ProgressReporter, format_encode_progress
from utils.logger import logger


def _extract_ffmpeg_error_summary(err_text: str, max_chars: int = 400) -> str:
    """Extracts the most informative error lines from FFmpeg stderr."""
    lines = [ln.strip() for ln in (err_text or "").splitlines() if ln.strip()]
    if not lines:
        return "Unknown FFmpeg error"
    err_lines = [
        ln
        for ln in lines
        if any(
            k in ln.lower()
            for k in ("error", "invalid", "failed", "unknown", "unrecognized", "could not", "cannot", "no such")
        )
    ]
    chosen = "\n".join(err_lines[-6:]) if err_lines else "\n".join(lines[-6:])
    return chosen[-max_chars:]


class EncodingCancelledError(Exception):
    """Raised when a job is cancelled by the user or admin."""


class EncodingTimeoutError(Exception):
    """Raised when encoding exceeds the configured maximum duration."""


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        parsed = int(str(val).strip())
        return max(0, parsed)
    except (TypeError, ValueError):
        return default


def _is_codec_param_option_error(err_text: str) -> bool:
    """Returns True only when FFmpeg rejected low-memory codec flags due to build incompatibility."""
    low = (err_text or "").lower()
    return any(
        needle in low
        for needle in (
            "unrecognized option",
            "option not found",
            "error setting option",
            "error parsing option",
            "error setting encoder",
            "error initializing encoder",
            "error configuring encoder",
            "error while opening encoder",
            "svt[error]",
            "generic error in an external library",
            "unknown option",
            "invalid argument",
            "could not set",
        )
    )


async def _run_ffmpeg_once(
    cmd: list[str],
    media: MediaInfo,
    job_id: str,
    codec_label: str,
    preset_label: str,
    reporter: Optional[ProgressReporter],
    cancel_event: asyncio.Event,
    max_duration: int,
) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    progress_state: Dict[str, str] = {}
    stderr_chunks: list[bytes] = []

    async def _read_stderr() -> None:
        assert proc.stderr is not None
        while True:
            chunk = await proc.stderr.read(4096)
            if not chunk:
                break
            stderr_chunks.append(chunk)
            # Keep only tail to prevent memory growth
            if len(stderr_chunks) > 32:
                stderr_chunks.pop(0)

    stderr_task = asyncio.create_task(_read_stderr())
    started = time.monotonic()

    try:
        assert proc.stdout is not None
        while True:
            if cancel_event.is_set():
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=5)
                except asyncio.TimeoutError:
                    proc.kill()
                raise EncodingCancelledError("Job cancelled during encoding.")

            if (time.monotonic() - started) > max_duration:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=5)
                except asyncio.TimeoutError:
                    proc.kill()
                raise EncodingTimeoutError(f"Encoding exceeded max duration ({max_duration}s).")

            try:
                line_bytes = await asyncio.wait_for(proc.stdout.readline(), timeout=1.5)
            except asyncio.TimeoutError:
                if proc.returncode is not None:
                    break
                continue

            if not line_bytes:
                break

            line = line_bytes.decode("utf-8", errors="ignore").strip()
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            progress_state[k.strip()] = v.strip()

            if k.strip() == "progress":
                out_us = _safe_int(progress_state.get("out_time_us"), 0)
                out_sec = max(0.0, out_us / 1_000_000.0)
                pct = (
                    min(99.9, (out_sec / media.duration) * 100.0)
                    if media.duration > 0
                    else 0.0
                )
                if v.strip() == "end":
                    pct = 100.0
                out_size = _safe_int(progress_state.get("total_size"), 0)
                speed = progress_state.get("speed", "N/A")
                bitrate = progress_state.get("bitrate", "N/A")

                if reporter:
                    text = format_encode_progress(
                        file_name=media.file_name,
                        job_id=job_id,
                        percent=pct,
                        out_time_sec=out_sec,
                        total_duration=media.duration,
                        speed=speed,
                        bitrate=bitrate,
                        out_size_bytes=out_size,
                        codec=codec_label,
                        preset=preset_label,
                    )
                    await reporter.update(text, force=(v.strip() == "end"))

        returncode = await proc.wait()
        await stderr_task
        err_text = b"".join(stderr_chunks).decode("utf-8", errors="ignore").strip()
        return returncode, err_text
    except BaseException:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        stderr_task.cancel()
        raise


async def run_encode_job(
    input_path: str,
    output_path: str,
    media: MediaInfo,
    settings: Dict[str, Any],
    job_id: str,
    reporter: Optional[ProgressReporter],
    cancel_event: asyncio.Event,
    hw_accel_allowed: bool = True,
    max_encoding_duration: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Executes FFmpeg encoding with optional HW acceleration and automatic software fallback.
    Returns execution summary metadata.
    """
    if not is_ffmpeg_available():
        raise RuntimeError("FFmpeg binary is not installed on this server.")

    max_dur = int(max_encoding_duration or config.MAX_ENCODING_DURATION)
    requested_codec = normalize_video_codec(settings.get("video_codec", "libx264"))
    sw_codec = requested_codec
    if sw_codec == "libsvtav1":
        sw_codec = await detect_av1_sw_encoder()
    preset = settings.get("preset", "medium")
    hw_encoder: Optional[str] = None

    if hw_accel_allowed and settings.get("use_hw_accel"):
        hw_map = await detect_hardware_encoders()
        hw_encoder = hw_map.get(requested_codec)

    started_at = time.monotonic()

    if hw_encoder:
        hw_cmd = build_ffmpeg_command(input_path, output_path, media, settings, hw_encoder=hw_encoder)
        logger.info("Job %s starting HW encode with %s", job_id, hw_encoder)
        rc, err = await _run_ffmpeg_once(
            hw_cmd,
            media,
            job_id,
            hw_encoder,
            preset,
            reporter,
            cancel_event,
            max_dur,
        )
        if rc == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 0:
            return {
                "used_codec": hw_encoder,
                "fallback_used": False,
                "duration_sec": time.monotonic() - started_at,
                "output_size": os.path.getsize(output_path),
            }
        logger.warning("Job %s HW encode (%s) failed (rc=%s), falling back to %s: %s", job_id, hw_encoder, rc, sw_codec, err[-250:])
        if os.path.exists(output_path):
            os.remove(output_path)

    sw_settings = dict(settings)
    sw_settings["video_codec"] = sw_codec
    sw_preset_label = resolve_svtav1_preset(preset) if sw_codec == "libsvtav1" else str(preset)
    sw_cmd = build_ffmpeg_command(input_path, output_path, media, sw_settings, hw_encoder=None)
    logger.info("Job %s starting SW encode with %s", job_id, sw_codec)
    rc, err = await _run_ffmpeg_once(
        sw_cmd,
        media,
        job_id,
        sw_codec,
        sw_preset_label,
        reporter,
        cancel_event,
        max_dur,
    )
    if rc != 0 and ("-svtav1-params" in sw_cmd or "-x265-params" in sw_cmd) and _is_codec_param_option_error(err):
        logger.warning("Job %s retrying %s without low-memory codec params: %s", job_id, sw_codec, err[-200:])
        if os.path.exists(output_path):
            os.remove(output_path)
        sw_cmd = build_ffmpeg_command(
            input_path, output_path, media, sw_settings, hw_encoder=None, apply_codec_mem_params=False
        )
        rc, err = await _run_ffmpeg_once(
            sw_cmd,
            media,
            job_id,
            sw_codec,
            sw_preset_label,
            reporter,
            cancel_event,
            max_dur,
        )
    if rc != 0:
        raise RuntimeError(f"FFmpeg exited with code {rc}: {_extract_ffmpeg_error_summary(err)}")
    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError("FFmpeg produced an empty or missing output file.")

    return {
        "used_codec": sw_codec,
        "fallback_used": bool(hw_encoder),
        "duration_sec": time.monotonic() - started_at,
        "output_size": os.path.getsize(output_path),
    }


async def run_merge_job(
    input_paths: list[str],
    medias: list[MediaInfo],
    output_path: str,
    settings: Dict[str, Any],
    job_id: str,
    work_dir: str,
    reporter: Optional[ProgressReporter],
    cancel_event: asyncio.Event,
    max_encoding_duration: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Merges multiple video files into one output file.
    When merge_mode == 'fast_copy', attempts stream-copy concat first and automatically
    falls back to normalized re-encoding if streams/codecs differ.
    """
    if not is_ffmpeg_available():
        raise RuntimeError("FFmpeg binary is not installed on this server.")
    if len(input_paths) < 2:
        raise ValueError("At least 2 files are required for merge.")

    max_dur = int(max_encoding_duration or config.MAX_ENCODING_DURATION)
    total_duration = sum(max(0.0, m.duration) for m in medias)
    total_size = sum(max(0, m.file_size) for m in medias)
    summary_media = MediaInfo(
        file_path=output_path,
        file_name=os.path.basename(output_path),
        file_size=total_size,
        format_name=settings.get("output_format", "mp4"),
        duration=total_duration,
        bitrate=0,
    )

    merge_mode = settings.get("merge_mode", "fast_copy")
    out_fmt = str(settings.get("output_format", "mp4")).lower()
    started_at = time.monotonic()

    if merge_mode == "fast_copy":
        concat_txt = os.path.join(work_dir, f"concat_{job_id}.txt")
        with open(concat_txt, "w", encoding="utf-8") as fh:
            for p in input_paths:
                escaped = p.replace("'", "'\\''")
                fh.write(f"file '{escaped}'\n")

        cmd = build_merge_concat_demuxer_command(concat_txt, output_path, out_fmt=out_fmt)
        logger.info("Job %s attempting fast-copy merge of %d clips", job_id, len(input_paths))
        rc, err = await _run_ffmpeg_once(
            cmd,
            summary_media,
            job_id,
            "copy (merge)",
            "fast",
            reporter,
            cancel_event,
            max_dur,
        )
        if rc == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 0:
            return {
                "used_codec": "copy (merged)",
                "fallback_used": False,
                "duration_sec": time.monotonic() - started_at,
                "output_size": os.path.getsize(output_path),
            }
        logger.warning(
            "Job %s fast-copy merge failed (rc=%s), falling back to re-encode merge: %s",
            job_id,
            rc,
            err[-250:],
        )
        if os.path.exists(output_path):
            os.remove(output_path)

    reenc_settings = dict(settings)
    v_codec = normalize_video_codec(reenc_settings.get("video_codec", "libx264"))
    if v_codec == "libsvtav1":
        v_codec = await detect_av1_sw_encoder()
    reenc_settings["video_codec"] = v_codec

    cmd = build_merge_reencode_command(input_paths, medias, output_path, reenc_settings)
    logger.info("Job %s starting re-encode merge (%s) of %d clips", job_id, v_codec, len(input_paths))
    merge_preset_label = (
        resolve_svtav1_preset(reenc_settings.get("preset", "6"))
        if v_codec == "libsvtav1"
        else str(reenc_settings.get("preset", "medium"))
    )
    rc, err = await _run_ffmpeg_once(
        cmd,
        summary_media,
        job_id,
        f"{v_codec} (merge)",
        merge_preset_label,
        reporter,
        cancel_event,
        max_dur,
    )
    if rc != 0 and ("-svtav1-params" in cmd or "-x265-params" in cmd) and _is_codec_param_option_error(err):
        if os.path.exists(output_path):
            os.remove(output_path)
        cmd = build_merge_reencode_command(
            input_paths, medias, output_path, reenc_settings, apply_codec_mem_params=False
        )
        rc, err = await _run_ffmpeg_once(
            cmd,
            summary_media,
            job_id,
            f"{v_codec} (merge)",
            merge_preset_label,
            reporter,
            cancel_event,
            max_dur,
        )
    if rc != 0:
        raise RuntimeError(f"FFmpeg merge exited with code {rc}: {_extract_ffmpeg_error_summary(err)}")
    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError("FFmpeg merge produced an empty or missing output file.")

    return {
        "used_codec": v_codec,
        "fallback_used": (merge_mode == "fast_copy"),
        "duration_sec": time.monotonic() - started_at,
        "output_size": os.path.getsize(output_path),
    }
