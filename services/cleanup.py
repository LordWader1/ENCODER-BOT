"""
Resource checks (disk space, RAM, CPU) and automatic temporary directory cleanup.
"""

from __future__ import annotations

import ctypes
import gc
import os
import shutil
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import psutil

from config import config
from utils.logger import logger


@dataclass(frozen=True)
class MemoryProfile:
    total_ram_mb: float
    is_low_memory: bool
    is_strict_low_memory: bool  # <= 1536 MB (e.g. Heroku Eco/Basic 512MB, Standard-1X/2X 1024MB)
    recommended_threads: int
    recommended_max_ffmpeg: int


def _read_cgroup_memory_limit_mb() -> Optional[float]:
    """Reads container cgroup v2/v1 memory limit in MB when available."""
    for path in (
        "/sys/fs/cgroup/memory.max",
        "/sys/fs/cgroup/memory/memory.limit_in_bytes",
    ):
        try:
            if not os.path.exists(path):
                continue
            with open(path, "r", encoding="utf-8") as fh:
                raw = fh.read().strip()
            if not raw or raw == "max":
                continue
            val = int(raw)
            # Ignore kernel sentinel "unlimited" values (>= 1 TB)
            if 1024 * 1024 <= val < (1024 ** 4):
                return val / (1024 * 1024)
        except Exception:
            continue
    return None


def _read_cgroup_inactive_file_bytes(stat_path: str, keys: tuple[str, ...]) -> int:
    try:
        if not os.path.exists(stat_path):
            return 0
        with open(stat_path, "r", encoding="utf-8") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) == 2 and parts[0] in keys and parts[1].isdigit():
                    return int(parts[1])
    except Exception:
        pass
    return 0


def _read_cgroup_memory_usage_mb() -> Optional[float]:
    for path, stat_path, cache_keys in (
        ("/sys/fs/cgroup/memory.current", "/sys/fs/cgroup/memory.stat", ("inactive_file",)),
        (
            "/sys/fs/cgroup/memory/memory.usage_in_bytes",
            "/sys/fs/cgroup/memory/memory.stat",
            ("total_inactive_file", "inactive_file"),
        ),
    ):
        try:
            if not os.path.exists(path):
                continue
            with open(path, "r", encoding="utf-8") as fh:
                raw = fh.read().strip()
            if raw.isdigit():
                used = int(raw)
                reclaimable = _read_cgroup_inactive_file_bytes(stat_path, cache_keys)
                active_used = max(0, used - reclaimable)
                return active_used / (1024 * 1024)
        except Exception:
            continue
    return None


def get_memory_profile() -> MemoryProfile:
    """
    Determines container/host RAM limits and returns safe FFmpeg thread/process bounds.
    Handles Heroku dynos where /proc/meminfo may show host RAM rather than dyno quota.
    """
    host_mb = psutil.virtual_memory().total / (1024 * 1024)
    cgroup_mb = _read_cgroup_memory_limit_mb()
    total_mb = min(host_mb, cgroup_mb) if cgroup_mb else host_mb
    on_heroku = bool(os.getenv("DYNO"))

    mode = getattr(config, "LOW_MEMORY_MODE", "auto")
    if mode in {"true", "1", "yes", "on"}:
        is_low = True
        is_strict = True
    elif mode in {"false", "0", "no", "off"}:
        is_low = False
        is_strict = False
    else:
        is_low = on_heroku or total_mb <= 2560.0
        is_strict = (on_heroku and (cgroup_mb is None or cgroup_mb <= 1536.0)) or total_mb <= 1536.0

    cfg_threads = int(getattr(config, "FFMPEG_THREADS", 0) or 0)
    if cfg_threads > 0:
        threads = cfg_threads
    elif is_strict:
        threads = 1
    elif is_low:
        threads = 2
    else:
        threads = 0  # 0 lets FFmpeg/codecs auto-scale across all available CPU cores

    max_ff = 1 if is_strict else max(1, int(config.MAX_FFMPEG_PROCESSES))
    return MemoryProfile(
        total_ram_mb=total_mb,
        is_low_memory=is_low,
        is_strict_low_memory=is_strict,
        recommended_threads=threads,
        recommended_max_ffmpeg=max_ff,
    )


def trim_process_memory() -> None:
    """Runs Python GC and attempts Linux glibc malloc_trim(0) to return freed heap to OS."""
    try:
        gc.collect()
    except Exception:
        pass
    if os.name == "posix":
        try:
            libc = ctypes.CDLL("libc.so.6")
            libc.malloc_trim(0)
        except Exception:
            pass


def get_job_workspace(job_id: str) -> str:
    path = os.path.join(config.TEMP_DIR, f"job_{job_id}")
    os.makedirs(path, exist_ok=True)
    return path


def cleanup_path(path: str | None) -> None:
    if not path:
        return
    try:
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        elif os.path.exists(path):
            os.remove(path)
    except Exception as exc:
        logger.warning("Failed to cleanup path %s: %s", path, exc)


def cleanup_job_workspace(job_id: str) -> None:
    path = os.path.join(config.TEMP_DIR, f"job_{job_id}")
    cleanup_path(path)


def cleanup_stale_temp_dirs(max_age_seconds: int = 3600 * 6) -> int:
    """Removes orphaned job directories older than max_age_seconds without touching Pyrofork session files."""
    if not os.path.exists(config.TEMP_DIR):
        return 0
    now = time.time()
    removed = 0
    for entry in os.scandir(config.TEMP_DIR):
        try:
            if not entry.is_dir() or not entry.name.startswith("job_"):
                continue
            age = now - entry.stat().st_mtime
            if age >= max_age_seconds:
                cleanup_path(entry.path)
                removed += 1
        except Exception:
            continue
    return removed


def get_disk_free_mb(path: str | None = None) -> float:
    target = path or config.TEMP_DIR
    os.makedirs(target, exist_ok=True)
    usage = shutil.disk_usage(target)
    return usage.free / (1024 * 1024)


def check_system_resources(required_mb: float = 0.0) -> Tuple[bool, str]:
    """
    Verifies disk space and RAM constraints before accepting or running a job.
    """
    free_mb = get_disk_free_mb()
    needed = max(float(config.MIN_FREE_DISK_MB), required_mb)
    if free_mb < needed:
        return False, (
            f"⚠️ Insufficient server disk space ({free_mb:.0f} MB free, need at least {needed:.0f} MB). "
            "Please try again later."
        )

    mem = psutil.virtual_memory()
    mem_pct = mem.percent
    cgroup_limit = _read_cgroup_memory_limit_mb()
    cgroup_used = _read_cgroup_memory_usage_mb()
    if cgroup_limit and cgroup_used and cgroup_limit > 0:
        mem_pct = max(mem_pct if cgroup_limit >= (mem.total / (1024 * 1024)) else 0.0, (cgroup_used / cgroup_limit) * 100.0)

    if mem_pct >= config.MAX_RAM_USAGE_PERCENT:
        return False, (
            f"⚠️ Server memory usage is currently high ({mem_pct:.0f}%). "
            "Please try again shortly."
        )

    return True, ""


def get_system_metrics() -> dict:
    mem = psutil.virtual_memory()
    host_used_mb = mem.used / (1024 * 1024)
    host_total_mb = mem.total / (1024 * 1024)
    ram_used_mb = host_used_mb
    ram_total_mb = host_total_mb
    ram_percent = mem.percent

    cgroup_limit = _read_cgroup_memory_limit_mb()
    cgroup_used = _read_cgroup_memory_usage_mb()
    if cgroup_limit and cgroup_limit > 0 and cgroup_limit < host_total_mb:
        ram_total_mb = cgroup_limit
        if cgroup_used is not None:
            ram_used_mb = min(cgroup_limit, cgroup_used)
            ram_percent = min(100.0, (ram_used_mb / ram_total_mb) * 100.0)

    os.makedirs(config.TEMP_DIR, exist_ok=True)
    disk = psutil.disk_usage(config.TEMP_DIR)
    # interval=None avoids blocking the asyncio event loop
    cpu_pct = psutil.cpu_percent(interval=None)
    return {
        "cpu_percent": cpu_pct,
        "ram_used_mb": ram_used_mb,
        "ram_total_mb": ram_total_mb,
        "ram_percent": ram_percent,
        "disk_used_gb": disk.used / (1024 ** 3),
        "disk_total_gb": disk.total / (1024 ** 3),
        "disk_free_mb": disk.free / (1024 * 1024),
        "disk_percent": disk.percent,
    }
