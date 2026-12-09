from django.core.cache import cache


def get_client_ip(request) -> str:
    """Return client IP respecting X-Forwarded-For when present."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def is_rate_limited(scope: str, identifier: str, limit: int, window_seconds: int) -> bool:
    """Fixed-window cache rate limiter. Returns True once limit is exceeded."""
    cache_key = f"rl:{scope}:{identifier}"
    added = cache.add(cache_key, 1, timeout=window_seconds)
    if added:
        return False
    try:
        count = cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, timeout=window_seconds)
        return False
    return count > limit
