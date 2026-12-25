"""
Configuration loader for the Advanced Telegram Video Encoder Bot.
Loads environment variables from .env (when present) and provides typed defaults.
Dynamic limits changed at runtime are stored in MongoDB and take precedence over these initial defaults.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from typing import List
from dotenv import load_dotenv

load_dotenv()


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "y"}


def _parse_int(value: str | None, default: int = 0) -> int:
    if value is None or not value.strip():
        return default
    try:
        return int(value.strip())
    except ValueError:
        return default


def _parse_int_list(value: str | None) -> List[int]:
    if not value:
        return []
    result: List[int] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            result.append(int(part))
        except ValueError:
            continue
    return result


def _default_temp_dir() -> str:
    env_dir = os.getenv("TEMP_DIR", "").strip()
    if env_dir:
        return env_dir
    return os.path.join(tempfile.gettempdir(), "video_encoder")


@dataclass(frozen=True)
class Config:
    # Telegram API
    API_ID: int = _parse_int(os.getenv("API_ID"), 0)
    API_HASH: str = os.getenv("API_HASH", "").strip()
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
    BOT_USERNAME: str = os.getenv("BOT_USERNAME", "").strip().lstrip("@")

    # MongoDB
    MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://localhost:27017").strip()
    DATABASE_NAME: str = os.getenv("DATABASE_NAME", "video_encoder").strip()

    # Ownership & Admins
    OWNER_ID: int = _parse_int(os.getenv("OWNER_ID"), 0)
    ADMIN_IDS: List[int] = field(default_factory=lambda: _parse_int_list(os.getenv("ADMIN_IDS")))
    LOG_CHANNEL: int = _parse_int(os.getenv("LOG_CHANNEL"), 0)

    # Paths & Timezone
    TEMP_DIR: str = field(default_factory=_default_temp_dir)
    DOWNLOAD_DIR: str = os.path.join(os.getcwd(), "downloads")
    TIMEZONE: str = os.getenv("TIMEZONE", "UTC").strip() or "UTC"

    # Free user defaults
    FREE_MAX_FILE_SIZE_MB: int = _parse_int(os.getenv("FREE_MAX_FILE_SIZE_MB"), 1800)
    FREE_DAILY_FILE_LIMIT: int = _parse_int(os.getenv("FREE_DAILY_FILE_LIMIT"), 5)
    FREE_MAX_CONCURRENT_JOBS: int = _parse_int(os.getenv("FREE_MAX_CONCURRENT_JOBS"), 1)
    FREE_MAX_BATCH_SIZE: int = _parse_int(os.getenv("FREE_MAX_BATCH_SIZE"), 5)
    FREE_MAX_MERGE_FILES: int = _parse_int(os.getenv("FREE_MAX_MERGE_FILES"), 5)

    # Premium user defaults
    PREMIUM_MAX_FILE_SIZE_MB: int = _parse_int(os.getenv("PREMIUM_MAX_FILE_SIZE_MB"), 1800)
    PREMIUM_DAILY_FILE_LIMIT: int = _parse_int(os.getenv("PREMIUM_DAILY_FILE_LIMIT"), 0)
    PREMIUM_MAX_CONCURRENT_JOBS: int = _parse_int(os.getenv("PREMIUM_MAX_CONCURRENT_JOBS"), 2)
    PREMIUM_MAX_BATCH_SIZE: int = _parse_int(os.getenv("PREMIUM_MAX_BATCH_SIZE"), 10)
    PREMIUM_MAX_MERGE_FILES: int = _parse_int(os.getenv("PREMIUM_MAX_MERGE_FILES"), 10)

    # Group settings
    GROUP_MODE_ENABLED: bool = _parse_bool(os.getenv("GROUP_MODE_ENABLED"), True)
    GROUP_AUTH_REQUIRED: bool = _parse_bool(os.getenv("GROUP_AUTH_REQUIRED"), True)
    GROUP_DELIVERY_MODE: str = os.getenv("GROUP_DELIVERY_MODE", "ask").strip().lower()
    GROUP_MAX_CONCURRENT_JOBS: int = _parse_int(os.getenv("GROUP_MAX_CONCURRENT_JOBS"), 2)

    # Private Chat & Inline mode
    PM_MODE_ENABLED: bool = _parse_bool(os.getenv("PM_MODE_ENABLED"), True)
    INLINE_MODE_ENABLED: bool = _parse_bool(os.getenv("INLINE_MODE_ENABLED"), True)

    # Concurrency, Scalability & Resource Limits
    MAX_CONCURRENT_JOBS: int = _parse_int(os.getenv("MAX_CONCURRENT_JOBS"), 1)
    MAX_FFMPEG_PROCESSES: int = _parse_int(os.getenv("MAX_FFMPEG_PROCESSES"), 1)
    MAX_QUEUE_SIZE: int = _parse_int(os.getenv("MAX_QUEUE_SIZE"), 500)
    BOT_WORKERS: int = _parse_int(os.getenv("BOT_WORKERS"), 16)
    MAX_CONCURRENT_TRANSMISSIONS: int = _parse_int(os.getenv("MAX_CONCURRENT_TRANSMISSIONS"), 16)
    PYROFORK_SLEEP_THRESHOLD: int = _parse_int(os.getenv("PYROFORK_SLEEP_THRESHOLD"), 30)
    PYROFORK_IPV6: bool = _parse_bool(os.getenv("PYROFORK_IPV6"), False)
    DIRECT_DOWNLOAD_THREADS: int = _parse_int(os.getenv("DIRECT_DOWNLOAD_THREADS"), 8)
    RATE_LIMIT_PER_MIN: int = _parse_int(os.getenv("RATE_LIMIT_PER_MIN"), 20)
    MAX_ENCODING_DURATION: int = _parse_int(os.getenv("MAX_ENCODING_DURATION"), 7200)
    DOWNLOAD_TIMEOUT_SECONDS: int = _parse_int(os.getenv("DOWNLOAD_TIMEOUT_SECONDS"), 1800)
    MIN_FREE_DISK_MB: int = _parse_int(os.getenv("MIN_FREE_DISK_MB"), 300)
    MAX_RAM_USAGE_PERCENT: int = _parse_int(os.getenv("MAX_RAM_USAGE_PERCENT"), 88)
    LOW_MEMORY_MODE: str = os.getenv("LOW_MEMORY_MODE", "auto").strip().lower() or "auto"
    FFMPEG_THREADS: int = _parse_int(os.getenv("FFMPEG_THREADS"), 0)

    # Telegram MTProto Bot API transfer ceiling (~2000 MiB)
    TELEGRAM_MAX_FILE_SIZE_MB: int = 2000

    # Maintenance
    MAINTENANCE_MODE: bool = _parse_bool(os.getenv("MAINTENANCE_MODE"), False)

    def all_initial_admins(self) -> List[int]:
        admins = set(self.ADMIN_IDS)
        if self.OWNER_ID:
            admins.add(self.OWNER_ID)
        return sorted(admins)

    def ensure_directories(self) -> None:
        os.makedirs(self.TEMP_DIR, exist_ok=True)
        os.makedirs(self.DOWNLOAD_DIR, exist_ok=True)

    def validate(self) -> List[str]:
        errors: List[str] = []
        if not self.API_ID:
            errors.append("API_ID is missing or zero.")
        if not self.API_HASH:
            errors.append("API_HASH is missing.")
        if not self.BOT_TOKEN:
            errors.append("BOT_TOKEN is missing.")
        if not self.MONGO_URI:
            errors.append("MONGO_URI is missing.")
        if not self.OWNER_ID:
            errors.append("OWNER_ID is missing or zero.")
        return errors


config = Config()
