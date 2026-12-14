"""
In-memory fake Database and Pyrofork objects for testing business logic,
quotas, group authorization, force subscription, callbacks, and queue flows.
"""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo


class FakeDB:
    """In-memory async drop-in replacement for database.Database in unit/integration tests."""

    def __init__(self) -> None:
        self.users: Dict[int, Dict[str, Any]] = {}
        self.groups: Dict[int, Dict[str, Any]] = {}
        self.jobs: Dict[str, Dict[str, Any]] = {}
        self.daily_usage: Dict[tuple[int, str], Dict[str, Any]] = {}
        self.admins: Dict[int, Dict[str, Any]] = {}
        self.force_sub_channels: Dict[tuple[Any, Any], Dict[str, Any]] = {}
        self.batches: Dict[str, Dict[str, Any]] = {}
        self.sessions: Dict[str, Dict[str, Any]] = {}
        self.admin_settings: Dict[str, Any] = {
            "_id": "global",
            "free_file_size_limit": 1800,
            "free_daily_limit": 5,
            "free_concurrent_limit": 1,
            "free_batch_limit": 5,
            "free_allowed_codecs": ["libx264", "libx265", "libsvtav1"],
            "free_allowed_formats": ["mp4", "mkv", "avi"],
            "free_allowed_resolutions": ["original", "1080p", "720p", "540p", "480p", "360p"],
            "free_allow_ddl": True,
            "free_allow_batch": True,
            "free_allow_merge": True,
            "free_max_merge_files": 5,
            "free_allow_af": True,
            "free_allow_subtitles": True,
            "free_allow_watermark": True,
            "free_allow_metadata": True,
            "free_allow_advanced": False,
            "free_allow_10bit": False,
            "free_allow_custom_res": False,
            "free_max_duration_sec": 0,
            "premium_file_size_limit": 1800,
            "premium_daily_limit": 0,
            "premium_concurrent_limit": 2,
            "premium_batch_limit": 10,
            "premium_max_merge_files": 10,
            "concurrent_job_limit": 2,
            "max_ffmpeg_processes": 2,
            "max_queue_size": 500,
            "max_encoding_duration": 7200,
            "hw_accel_enabled": True,
            "auto_cleanup": True,
            "timezone": "UTC",
            "default_codec": "libx264",
            "default_format": "mp4",
            "default_crf": 23,
            "default_preset": "medium",
            "default_resolution": "original",
            "maintenance_mode": False,
            "stop_new_jobs": False,
            "pm_mode_enabled": True,
            "inline_mode_enabled": True,
            "group_mode_enabled": True,
            "force_subscription_settings": {"enabled": False, "message": "Join required channels."},
            "admin_unrestricted_bypass": True,
            "global_stats": {"total_encoded": 0, "total_downloads": 0, "total_uploads": 0, "total_bytes_saved": 0},
        }

    async def get_admin_settings(self) -> Dict[str, Any]:
        return copy.deepcopy(self.admin_settings)

    async def update_admin_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        self.admin_settings.update(updates)
        return copy.deepcopy(self.admin_settings)

    async def increment_global_stat(self, field: str, amount: int = 1) -> None:
        gs = self.admin_settings["global_stats"]
        gs[field] = gs.get(field, 0) + amount

    async def get_today_str(self) -> str:
        tz_name = self.admin_settings.get("timezone", "UTC") or "UTC"
        if tz_name.upper() == "UTC":
            return datetime.now(timezone.utc).strftime("%Y-%m-%d")
        try:
            tz: Any = ZoneInfo(tz_name)
        except Exception:
            tz = timezone.utc
        return datetime.now(tz).strftime("%Y-%m-%d")

    async def ensure_user(self, user_id: int, username: str | None = None, first_name: str | None = None) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        if user_id not in self.users:
            from database import DEFAULT_USER_SETTINGS
            self.users[user_id] = {
                "user_id": user_id,
                "username": username or "",
                "first_name": first_name or "User",
                "premium_status": False,
                "premium_expiry": None,
                "banned": False,
                "user_settings": copy.deepcopy(DEFAULT_USER_SETTINGS),
                "registered_at": now,
                "last_active": now,
                "stats": {"encoded_count": 0, "downloads_count": 0, "uploads_count": 0, "bytes_saved": 0},
            }
        else:
            self.users[user_id]["last_active"] = now
        return await self.get_user(user_id)  # type: ignore

    async def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        doc = self.users.get(user_id)
        if not doc:
            return None
        if doc.get("premium_status") and doc.get("premium_expiry") is not None:
            if doc["premium_expiry"] <= datetime.now(timezone.utc):
                doc["premium_status"] = False
                doc["premium_expiry"] = None
        return copy.deepcopy(doc)

    async def set_user_premium(self, user_id: int, enabled: bool, days: Optional[int] = None, extend: bool = False):
        doc = self.users.get(user_id)
        if not doc:
            return None
        if not enabled:
            doc["premium_status"] = False
            doc["premium_expiry"] = None
        elif days is None or days <= 0:
            doc["premium_status"] = True
            doc["premium_expiry"] = None
        else:
            doc["premium_status"] = True
            base = datetime.now(timezone.utc)
            if extend and doc.get("premium_expiry") and doc["premium_expiry"] > base:
                base = doc["premium_expiry"]
            doc["premium_expiry"] = base + timedelta(days=days)
        return copy.deepcopy(doc)

    async def set_user_ban(self, user_id: int, banned: bool):
        if user_id in self.users:
            self.users[user_id]["banned"] = banned
            return copy.deepcopy(self.users[user_id])
        return None

    async def update_user_settings(self, user_id: int, updates: Dict[str, Any]):
        self.users[user_id]["user_settings"].update(updates)
        return copy.deepcopy(self.users[user_id])

    async def reset_user_settings(self, user_id: int):
        from database import DEFAULT_USER_SETTINGS
        self.users[user_id]["user_settings"] = copy.deepcopy(DEFAULT_USER_SETTINGS)
        return copy.deepcopy(self.users[user_id])

    async def increment_user_stat(self, user_id: int, field: str, amount: int = 1) -> None:
        if user_id in self.users:
            self.users[user_id]["stats"][field] = self.users[user_id]["stats"].get(field, 0) + amount

    async def get_admin(self, user_id: int) -> Optional[Dict[str, Any]]:
        return copy.deepcopy(self.admins.get(user_id))

    async def upsert_admin(self, user_id: int, role: str, added_by: int, permissions=None):
        from database import DEFAULT_ADMIN_PERMISSIONS
        self.admins[user_id] = {
            "user_id": user_id,
            "role": role,
            "permissions": permissions or copy.deepcopy(DEFAULT_ADMIN_PERMISSIONS[role]),
            "added_by": added_by,
        }
        return copy.deepcopy(self.admins[user_id])

    async def update_admin_permissions(self, user_id: int, permissions: Dict[str, bool]):
        if user_id in self.admins:
            self.admins[user_id]["permissions"] = permissions
            return copy.deepcopy(self.admins[user_id])
        return None

    async def get_group(self, group_id: int) -> Optional[Dict[str, Any]]:
        return copy.deepcopy(self.groups.get(group_id))

    async def authorize_group(self, group_id: int, group_title: str, authorized_by: int) -> Dict[str, Any]:
        from database import DEFAULT_GROUP_SETTINGS
        existing = self.groups.get(group_id, {})
        self.groups[group_id] = {
            "group_id": group_id,
            "group_title": group_title,
            "authorized": True,
            "authorized_by": authorized_by,
            "authorized_at": datetime.now(timezone.utc),
            "group_settings": existing.get("group_settings") or copy.deepcopy(DEFAULT_GROUP_SETTINGS),
        }
        return copy.deepcopy(self.groups[group_id])

    async def unauthorize_group(self, group_id: int):
        if group_id in self.groups:
            self.groups[group_id]["authorized"] = False
            return copy.deepcopy(self.groups[group_id])
        return None

    async def update_group_settings(self, group_id: int, updates: Dict[str, Any]):
        if group_id in self.groups:
            self.groups[group_id]["group_settings"].update(updates)
            return copy.deepcopy(self.groups[group_id])
        return None

    async def get_daily_usage(self, user_id: int, date_str: str | None = None) -> Dict[str, Any]:
        d = date_str or await self.get_today_str()
        rec = self.daily_usage.get((user_id, d))
        if not rec:
            return {"user_id": user_id, "date": d, "accepted_jobs": 0, "completed_jobs": 0, "failed_jobs": 0, "cancelled_jobs": 0}
        return copy.deepcopy(rec)

    async def reserve_daily_quota(self, user_id: int, daily_limit: int, date_str: str | None = None):
        d = date_str or await self.get_today_str()
        rec = self.daily_usage.setdefault(
            (user_id, d),
            {"user_id": user_id, "date": d, "accepted_jobs": 0, "completed_jobs": 0, "failed_jobs": 0, "cancelled_jobs": 0},
        )
        if daily_limit > 0 and rec["accepted_jobs"] >= daily_limit:
            return False, copy.deepcopy(rec)
        rec["accepted_jobs"] += 1
        return True, copy.deepcopy(rec)

    async def release_daily_quota(self, user_id: int, date_str: str, count_as_cancelled: bool = True) -> None:
        rec = self.daily_usage.get((user_id, date_str))
        if rec and rec["accepted_jobs"] > 0:
            rec["accepted_jobs"] -= 1
            if count_as_cancelled:
                rec["cancelled_jobs"] += 1

    async def record_job_outcome_usage(self, user_id: int, date_str: str, outcome: str) -> None:
        rec = self.daily_usage.setdefault(
            (user_id, date_str),
            {"user_id": user_id, "date": date_str, "accepted_jobs": 0, "completed_jobs": 0, "failed_jobs": 0, "cancelled_jobs": 0},
        )
        rec[outcome] = rec.get(outcome, 0) + 1

    async def create_job(self, job_doc: Dict[str, Any]) -> Dict[str, Any]:
        doc = copy.deepcopy(job_doc)
        doc.setdefault("created_at", datetime.now(timezone.utc))
        doc.setdefault("completed_at", None)
        doc.setdefault("started_at", None)
        doc.setdefault("quota_reserved", False)
        self.jobs[doc["job_id"]] = doc
        return copy.deepcopy(doc)

    async def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        doc = self.jobs.get(job_id)
        return copy.deepcopy(doc) if doc else None

    async def update_job(self, job_id: str, updates: Dict[str, Any]):
        if job_id in self.jobs:
            self.jobs[job_id].update(updates)
            return copy.deepcopy(self.jobs[job_id])
        return None

    async def mark_quota_reserved_once(self, job_id: str, date_str: str) -> bool:
        job = self.jobs.get(job_id)
        if not job or job.get("quota_reserved"):
            return False
        job["quota_reserved"] = True
        job["quota_date"] = date_str
        return True

    async def clear_quota_reserved_once(self, job_id: str):
        job = self.jobs.get(job_id)
        if not job or not job.get("quota_reserved") or job.get("started_at") is not None:
            return None
        prev = copy.deepcopy(job)
        job["quota_reserved"] = False
        return prev

    async def count_active_jobs_for_user(self, user_id: int, include_queued: bool = True) -> int:
        statuses = {"downloading", "encoding", "uploading"}
        if include_queued:
            statuses.add("queued")
        return sum(
            1
            for j in self.jobs.values()
            if j["user_id"] == user_id and j["status"] in statuses
        )

    async def count_active_jobs_for_group(self, group_id: int, include_queued: bool = True) -> int:
        statuses = {"downloading", "encoding", "uploading"}
        if include_queued:
            statuses.add("queued")
        return sum(
            1
            for j in self.jobs.values()
            if j.get("group_id") == group_id and j["status"] in statuses
        )

    async def list_jobs(self, query=None, sort_dir=1, limit=50):
        res = []
        for j in self.jobs.values():
            if not query:
                res.append(copy.deepcopy(j))
                continue
            ok = True
            for k, v in query.items():
                if isinstance(v, dict) and "$in" in v:
                    if j.get(k) not in v["$in"]:
                        ok = False
                elif j.get(k) != v:
                    ok = False
            if ok:
                res.append(copy.deepcopy(j))
        return res[:limit]

    async def mark_interrupted_jobs_on_startup(self) -> int:
        cnt = 0
        for j in self.jobs.values():
            if j["status"] in {"queued", "downloading", "encoding", "uploading"}:
                j["status"] = "interrupted"
                cnt += 1
        return cnt

    async def add_force_sub_channel(self, channel_id, channel_title, invite_url, added_by, button_label="", group_id=None):
        doc = {
            "channel_id": channel_id,
            "channel_title": channel_title,
            "invite_url": invite_url,
            "button_label": button_label or f"Join {channel_title}",
            "enabled": True,
            "group_id": group_id,
        }
        self.force_sub_channels[(channel_id, group_id)] = doc
        return copy.deepcopy(doc)

    async def list_force_sub_channels(self, group_id=None, enabled_only=False):
        return [
            copy.deepcopy(c)
            for c in self.force_sub_channels.values()
            if c.get("group_id") == group_id and (not enabled_only or c.get("enabled"))
        ]
