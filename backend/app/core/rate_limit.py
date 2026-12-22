import time
from collections import defaultdict, deque
from threading import Lock


class SlidingWindowRateLimiter:
    """In-memory sliding-window tracker for failed authentication attempts."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _prune(self, bucket: deque[float], now: float, window_sec: int) -> None:
        cutoff = now - window_sec
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def is_limited(self, key: str, *, max_attempts: int, window_sec: int) -> int:
        """Return Retry-After seconds if blocked, else 0."""
        now = time.monotonic()
        with self._lock:
            bucket = self._buckets[key]
            self._prune(bucket, now, window_sec)
            if len(bucket) >= max_attempts:
                oldest = bucket[0]
                return max(1, int(window_sec - (now - oldest)))
            return 0

    def record_failure(self, key: str, *, window_sec: int) -> None:
        now = time.monotonic()
        with self._lock:
            bucket = self._buckets[key]
            self._prune(bucket, now, window_sec)
            bucket.append(now)

    def clear(self, key: str) -> None:
        with self._lock:
            self._buckets.pop(key, None)

    def reset_all(self) -> None:
        with self._lock:
            self._buckets.clear()


login_rate_limiter = SlidingWindowRateLimiter()
