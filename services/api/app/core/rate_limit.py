import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import AppError


class SlidingWindowRateLimiter:
    """In-memory sliding window limiter with optional Redis backing."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._redis = None

    def _try_redis(self, key: str, limit: int, window_seconds: int) -> bool | None:
        settings = get_settings()
        if settings.app_env == "test":
            return None
        try:
            if self._redis is None:
                import redis

                self._redis = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=0.3)
            now = time.time()
            pipe = self._redis.pipeline()
            pipe.zremrangebyscore(key, 0, now - window_seconds)
            pipe.zadd(key, {f"{now}": now})
            pipe.zcard(key)
            pipe.expire(key, window_seconds)
            _, _, count, _ = pipe.execute()
            return int(count) <= limit
        except Exception:
            return None

    def check(self, bucket_key: str, limit: int, window_seconds: int = 60) -> None:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return

        redis_ok = self._try_redis(f"rl:{bucket_key}", limit, window_seconds)
        if redis_ok is not None:
            if not redis_ok:
                raise AppError("RATE_LIMITED", "Too many requests. Please slow down.", status_code=429)
            return

        now = time.monotonic()
        dq = self._buckets[bucket_key]
        cutoff = now - window_seconds
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= limit:
            raise AppError("RATE_LIMITED", "Too many requests. Please slow down.", status_code=429)
        dq.append(now)

    def reset(self) -> None:
        self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(request: Request, scope: str, limit: int) -> None:
    client_host = request.client.host if request.client else "unknown"
    rate_limiter.check(f"{scope}:{client_host}", limit=limit, window_seconds=60)
