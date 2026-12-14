"""
Resource checks (disk space, RAM, CPU) and automatic temporary directory cleanup.
"""

from __future__ import annotations

import os
import shutil
import time
from typing import Tuple

import psutil

from config import config
from utils.logger import logger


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
    """Removes orphaned job directories older than max_age_seconds."""
    if not os.path.exists(config.TEMP_DIR):
        return 0
    now = time.time()
    removed = 0
    for entry in os.scandir(config.TEMP_DIR):
        try:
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
    if mem.percent >= config.MAX_RAM_USAGE_PERCENT:
        return False, (
            f"⚠️ Server memory usage is currently high ({mem.percent:.0f}%). "
            "Please try again shortly."
        )

    return True, ""


def get_system_metrics() -> dict:
    mem = psutil.virtual_memory()
    os.makedirs(config.TEMP_DIR, exist_ok=True)
    disk = psutil.disk_usage(config.TEMP_DIR)
    # interval=None avoids blocking the asyncio event loop
    cpu_pct = psutil.cpu_percent(interval=None)
    return {
        "cpu_percent": cpu_pct,
        "ram_used_mb": mem.used / (1024 * 1024),
        "ram_total_mb": mem.total / (1024 * 1024),
        "ram_percent": mem.percent,
        "disk_used_gb": disk.used / (1024 ** 3),
        "disk_total_gb": disk.total / (1024 ** 3),
        "disk_free_mb": disk.free / (1024 * 1024),
        "disk_percent": disk.percent,
    }
