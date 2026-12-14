"""
Dynamic tier limit resolution combining MongoDB admin_settings, user membership, and group overrides.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from config import config
from database import db
from utils.permissions import get_admin_record


@dataclass
class EffectiveLimits:
    tier: str  # "admin" | "premium" | "free"
    max_file_size_mb: int
    daily_limit: int  # 0 = unlimited
    max_concurrent_jobs: int
    max_batch_size: int
    allowed_codecs: List[str]
    allowed_formats: List[str]
    allowed_resolutions: List[str]
    queue_priority: int  # lower number = higher priority (0 admin, 1 premium, 2 free)
    can_use_advanced: bool
    allow_ddl: bool = True
    allow_batch: bool = True
    allow_merge: bool = True
    max_merge_files: int = 5
    allow_af: bool = True
    allow_subtitles: bool = True
    allow_watermark: bool = True
    allow_metadata: bool = True
    allow_10bit: bool = True
    allow_custom_res: bool = True
    max_duration_sec: int = 0  # 0 = unlimited


async def get_effective_limits(
    user_id: int,
    group_doc: Optional[Dict[str, Any]] = None,
) -> EffectiveLimits:
    admin_settings = await db.get_admin_settings()
    user_doc = await db.get_user(user_id)
    admin_rec = await get_admin_record(user_id)

    all_codecs = ["libx264", "libx265", "libsvtav1"]
    all_formats = ["mp4", "mkv", "avi"]
    all_resolutions = ["original", "1080p", "720p", "540p", "480p", "360p", "custom"]

    if admin_rec and admin_settings.get("admin_unrestricted_bypass", True):
        limits = EffectiveLimits(
            tier="admin",
            max_file_size_mb=config.TELEGRAM_MAX_FILE_SIZE_MB,
            daily_limit=0,
            max_concurrent_jobs=int(admin_settings.get("concurrent_job_limit", config.MAX_CONCURRENT_JOBS)),
            max_batch_size=max(20, int(admin_settings.get("premium_batch_limit", 10))),
            max_merge_files=max(20, int(admin_settings.get("premium_max_merge_files", config.PREMIUM_MAX_MERGE_FILES))),
            allowed_codecs=all_codecs,
            allowed_formats=all_formats,
            allowed_resolutions=all_resolutions,
            queue_priority=0,
            can_use_advanced=True,
        )
    elif user_doc and user_doc.get("premium_status"):
        max_mb = min(
            int(admin_settings.get("premium_file_size_limit", config.PREMIUM_MAX_FILE_SIZE_MB)),
            config.TELEGRAM_MAX_FILE_SIZE_MB,
        )
        limits = EffectiveLimits(
            tier="premium",
            max_file_size_mb=max_mb,
            daily_limit=int(admin_settings.get("premium_daily_limit", config.PREMIUM_DAILY_FILE_LIMIT)),
            max_concurrent_jobs=int(
                admin_settings.get("premium_concurrent_limit", config.PREMIUM_MAX_CONCURRENT_JOBS)
            ),
            max_batch_size=int(admin_settings.get("premium_batch_limit", config.PREMIUM_MAX_BATCH_SIZE)),
            max_merge_files=int(admin_settings.get("premium_max_merge_files", config.PREMIUM_MAX_MERGE_FILES)),
            allowed_codecs=all_codecs,
            allowed_formats=all_formats,
            allowed_resolutions=all_resolutions,
            queue_priority=1,
            can_use_advanced=True,
        )
    else:
        max_mb = min(
            int(admin_settings.get("free_file_size_limit", config.FREE_MAX_FILE_SIZE_MB)),
            config.TELEGRAM_MAX_FILE_SIZE_MB,
        )
        free_res = list(
            admin_settings.get(
                "free_allowed_resolutions",
                ["original", "1080p", "720p", "540p", "480p", "360p"],
            )
        )
        allow_custom_res = bool(admin_settings.get("free_allow_custom_res", False))
        if allow_custom_res and "custom" not in free_res:
            free_res.append("custom")
        limits = EffectiveLimits(
            tier="free",
            max_file_size_mb=max_mb,
            daily_limit=int(admin_settings.get("free_daily_limit", config.FREE_DAILY_FILE_LIMIT)),
            max_concurrent_jobs=int(
                admin_settings.get("free_concurrent_limit", config.FREE_MAX_CONCURRENT_JOBS)
            ),
            max_batch_size=int(admin_settings.get("free_batch_limit", config.FREE_MAX_BATCH_SIZE)),
            allowed_codecs=list(admin_settings.get("free_allowed_codecs", ["libx264", "libx265", "libsvtav1"])),
            allowed_formats=list(admin_settings.get("free_allowed_formats", ["mp4", "mkv", "avi"])),
            allowed_resolutions=free_res,
            queue_priority=2,
            can_use_advanced=bool(admin_settings.get("free_allow_advanced", False)),
            allow_ddl=bool(admin_settings.get("free_allow_ddl", True)),
            allow_batch=bool(admin_settings.get("free_allow_batch", True)),
            allow_merge=bool(admin_settings.get("free_allow_merge", True)),
            max_merge_files=int(admin_settings.get("free_max_merge_files", config.FREE_MAX_MERGE_FILES)),
            allow_af=bool(admin_settings.get("free_allow_af", True)),
            allow_subtitles=bool(admin_settings.get("free_allow_subtitles", True)),
            allow_watermark=bool(admin_settings.get("free_allow_watermark", True)),
            allow_metadata=bool(admin_settings.get("free_allow_metadata", True)),
            allow_10bit=bool(admin_settings.get("free_allow_10bit", False)),
            allow_custom_res=allow_custom_res,
            max_duration_sec=int(admin_settings.get("free_max_duration_sec", 0)),
        )

    # Apply group restrictions (cannot exceed global limits unless owner explicitly enabled override)
    if group_doc and limits.tier != "admin":
        gs = group_doc.get("group_settings", {})
        allow_override = bool(gs.get("allow_override_global", False))

        grp_max_mb = int(gs.get("max_file_size_mb") or 0)
        if grp_max_mb > 0:
            if allow_override:
                limits.max_file_size_mb = min(grp_max_mb, config.TELEGRAM_MAX_FILE_SIZE_MB)
            else:
                limits.max_file_size_mb = min(limits.max_file_size_mb, grp_max_mb)

        grp_daily = int(gs.get("daily_jobs_per_member") or 0)
        if grp_daily > 0:
            if allow_override or limits.daily_limit == 0:
                limits.daily_limit = grp_daily
            else:
                limits.daily_limit = min(limits.daily_limit, grp_daily)

        grp_batch = int(gs.get("max_batch_size") or 0)
        if grp_batch > 0:
            if allow_override:
                limits.max_batch_size = grp_batch
            else:
                limits.max_batch_size = min(limits.max_batch_size, grp_batch)

        grp_codecs = gs.get("allowed_codecs")
        if grp_codecs:
            filtered = [c for c in limits.allowed_codecs if c in grp_codecs]
            if filtered:
                limits.allowed_codecs = filtered

        grp_formats = gs.get("allowed_formats")
        if grp_formats:
            filtered_fmt = [f for f in limits.allowed_formats if f in grp_formats]
            if filtered_fmt:
                limits.allowed_formats = filtered_fmt

    return limits
