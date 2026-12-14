"""
Memory-bounded per-user sliding-window rate limiter for high-traffic deployments.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Deque, Dict, Tuple

from config import config


class SlidingWindowRateLimiter:
    """Limits per-user command bursts while pruning inactive buckets to keep RAM bounded."""

    def __init__(self, max_per_minute: int | None = None, max_tracked_users: int = 50000) -> None:
        self.max_per_minute = max_per_minute if max_per_minute is not None else max(5, config.RATE_LIMIT_PER_MIN)
        self.max_tracked_users = max_tracked_users
        self._hits: Dict[int, Deque[float]] = {}

    def check(self, user_id: int) -> Tuple[bool, int]:
        """Returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - 60.0

        if len(self._hits) >= self.max_tracked_users:
            self._prune(cutoff)

        dq = self._hits.get(user_id)
        if dq is None:
            dq = deque()
            self._hits[user_id] = dq

        while dq and dq[0] <= cutoff:
            dq.popleft()

        if len(dq) >= self.max_per_minute:
            retry_after = max(1, int(dq[0] + 60.0 - now) + 1)
            return False, retry_after

        dq.append(now)
        return True, 0

    def _prune(self, cutoff: float) -> None:
        stale = [uid for uid, dq in self._hits.items() if not dq or dq[-1] <= cutoff]
        for uid in stale:
            self._hits.pop(uid, None)
        # If still oversized, drop oldest entries
        if len(self._hits) >= self.max_tracked_users:
            drop_count = len(self._hits) // 4
            for uid in list(self._hits.keys())[:drop_count]:
                self._hits.pop(uid, None)


rate_limiter = SlidingWindowRateLimiter()
