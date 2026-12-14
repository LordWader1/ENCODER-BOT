"""
Atomic daily quota reservation, cancellation release, and usage reporting.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from database import db
from utils.limits import EffectiveLimits, get_effective_limits


async def reserve_quota_for_job(
    job_id: str,
    user_id: int,
    group_doc: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, EffectiveLimits, str]:
    """
    Reserves 1 daily quota slot atomically when a job is accepted.
    Prevents duplicate reservations for the same job_id.
    Returns (allowed, effective_limits, error_message).
    """
    limits = await get_effective_limits(user_id, group_doc=group_doc)
    date_str = await db.get_today_str()

    marked = await db.mark_quota_reserved_once(job_id, date_str)
    if not marked:
        # Already reserved for this job
        return True, limits, ""

    allowed, usage = await db.reserve_daily_quota(
        user_id=user_id,
        daily_limit=limits.daily_limit,
        date_str=date_str,
    )
    if not allowed:
        # Roll back the job's quota_reserved flag since reservation failed
        await db.update_job(job_id, {"quota_reserved": False})
        used = int(usage.get("accepted_jobs", 0))
        return (
            False,
            limits,
            (
                f"📊 <b>Daily Quota Reached</b>\n\n"
                f"You have used <b>{used}/{limits.daily_limit}</b> accepted jobs today "
                f"(Tier: <b>{limits.tier.title()}</b>).\n"
                "Please wait for the daily reset or upgrade to Premium."
            ),
        )

    return True, limits, ""


async def release_quota_if_prestart(job_id: str, count_as_cancelled: bool = True) -> bool:
    """
    Releases the reserved daily quota slot if the job was cancelled or rejected
    BEFORE processing started. Never double-releases.
    """
    prev_job = await db.clear_quota_reserved_once(job_id)
    if not prev_job:
        return False
    date_str = prev_job.get("quota_date") or await db.get_today_str()
    await db.release_daily_quota(
        user_id=prev_job["user_id"],
        date_str=date_str,
        count_as_cancelled=count_as_cancelled,
    )
    return True


async def record_job_terminal_usage(job_id: str, status: str) -> None:
    """Updates daily completed/failed/cancelled counters for a finished job."""
    job = await db.get_job(job_id)
    if not job:
        return
    date_str = job.get("quota_date") or await db.get_today_str()
    mapping = {
        "completed": "completed_jobs",
        "failed": "failed_jobs",
        "cancelled": "cancelled_jobs",
    }
    field = mapping.get(status)
    if field:
        await db.record_job_outcome_usage(job["user_id"], date_str, field)


async def get_remaining_daily_quota(
    user_id: int,
    group_doc: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[int], int, int, EffectiveLimits]:
    """
    Returns (remaining_or_none_if_unlimited, accepted_today, daily_limit, limits).
    """
    limits = await get_effective_limits(user_id, group_doc=group_doc)
    usage = await db.get_daily_usage(user_id)
    accepted = int(usage.get("accepted_jobs", 0))
    if limits.daily_limit <= 0:
        return None, accepted, 0, limits
    remaining = max(0, limits.daily_limit - accepted)
    return remaining, accepted, limits.daily_limit, limits
