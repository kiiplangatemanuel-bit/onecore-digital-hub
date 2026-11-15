"""Dependency-free process-local authentication abuse controls.

This is a per-worker safety net, not a distributed quota service. Production
deployments must also enforce rate limits at a trusted ingress or WAF.
"""
from collections import defaultdict, deque
from threading import Lock
from time import monotonic


class LoginRateLimiter:
    def __init__(self, max_attempts: int = 5, window_seconds: int = 60):
        if max_attempts < 1 or window_seconds < 1:
            raise ValueError("Rate limit settings must be positive")
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = monotonic()
        with self._lock:
            if len(self._attempts) >= 10000 and key not in self._attempts:
                cutoff = now - self.window_seconds
                for candidate in list(self._attempts):
                    bucket = self._attempts[candidate]
                    while bucket and bucket[0] <= cutoff:
                        bucket.popleft()
                    if not bucket:
                        self._attempts.pop(candidate, None)
                if len(self._attempts) >= 10000:
                    return False
            bucket = self._attempts[key]
            cutoff = now - self.window_seconds
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_attempts:
                return False
            bucket.append(now)
            return True

    def reset(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)


class RedisLoginRateLimiter:
    """Shared fixed-window limiter backed by Redis for multi-worker deployments.

    Redis errors fail closed: callers receive a denial rather than silently
    falling back to a per-process counter that can be bypassed across workers.
    """

    _INCREMENT_SCRIPT = """
    local count = redis.call('INCR', KEYS[1])
    if count == 1 then
        redis.call('EXPIRE', KEYS[1], ARGV[1])
    end
    return count
    """

    def __init__(
        self,
        redis_url: str,
        max_attempts: int = 5,
        window_seconds: int = 60,
        *,
        key_prefix: str = "onecore:ratelimit",
        client=None,
    ):
        if not redis_url and client is None:
            raise ValueError("REDIS_URL is required for the shared rate limiter")
        if max_attempts < 1 or window_seconds < 1:
            raise ValueError("Rate limit settings must be positive")
        if not key_prefix or len(key_prefix) > 100:
            raise ValueError("Rate limit key prefix is invalid")
        if client is None:
            try:
                import redis
            except ImportError as exc:
                raise RuntimeError("The redis package is required when REDIS_URL is configured") from exc
            client = redis.Redis.from_url(
                redis_url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
                health_check_interval=30,
            )
        self.client = client
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.key_prefix = key_prefix

    @staticmethod
    def _client_digest(key: str) -> str:
        import hashlib
        return hashlib.sha256(str(key).encode("utf-8")).hexdigest()

    def _redis_key(self, key: str) -> str:
        return f"{self.key_prefix}:{self._client_digest(key)}"

    def allow(self, key: str) -> bool:
        try:
            count = int(self.client.eval(
                self._INCREMENT_SCRIPT, 1, self._redis_key(key), self.window_seconds
            ))
            return count <= self.max_attempts
        except Exception:
            # Authentication abuse controls must not fail open during an
            # infrastructure outage. Monitoring should alert on Redis errors.
            return False

    def reset(self, key: str) -> None:
        try:
            self.client.delete(self._redis_key(key))
        except Exception:
            # A failed reset leaves the caller throttled until the key expires.
            return
