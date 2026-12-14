"""
Structured logging with secret redaction to prevent leaking tokens, API hashes, or MongoDB URIs.
"""

from __future__ import annotations

import logging
import os
import re
import sys


class SecretRedactFilter(logging.Filter):
    """Redacts sensitive credentials from log messages."""

    _PATTERNS = [
        re.compile(r"(mongodb(?:\+srv)?://[^:\s]+:)([^@\s]+)(@)", re.IGNORECASE),
        re.compile(r"(\b\d{6,12}:[A-Za-z0-9_-]{20,}\b)"),  # Telegram bot token pattern
    ]

    def __init__(self) -> None:
        super().__init__()
        self._literals = [
            v
            for v in (
                os.getenv("BOT_TOKEN", "").strip(),
                os.getenv("API_HASH", "").strip(),
                os.getenv("MONGO_URI", "").strip(),
            )
            if v and len(v) >= 6
        ]

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            redacted = self._redact(msg)
            if redacted != msg:
                record.msg = redacted
                record.args = ()
        except Exception:
            pass
        return True

    def _redact(self, text: str) -> str:
        for secret in self._literals:
            if secret in text:
                text = text.replace(secret, "[REDACTED]")
        text = self._PATTERNS[0].sub(r"\1[REDACTED]\3", text)
        text = self._PATTERNS[1].sub("[REDACTED_TOKEN]", text)
        return text


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    root = logging.getLogger()
    if root.handlers:
        return logging.getLogger("encoder_bot")

    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    handler.addFilter(SecretRedactFilter())

    root.setLevel(level)
    root.addHandler(handler)

    # Reduce noisy third-party loggers
    logging.getLogger("pyrogram").setLevel(logging.WARNING)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
    logging.getLogger("pymongo").setLevel(logging.WARNING)

    return logging.getLogger("encoder_bot")


logger = setup_logging()
