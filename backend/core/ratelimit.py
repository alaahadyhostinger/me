"""Tiny cache-based rate limit. Keys use a hash of the IP, which is never stored or logged."""
import hashlib
from functools import wraps

from django.core.cache import cache
from django.http import JsonResponse


def client_ip(request):
    fwd = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR", "")) or "0"


def hit(bucket: str, request, limit: int, window: int) -> bool:
    """True while under the limit."""
    key = "rl:%s:%s" % (bucket, hashlib.sha256(client_ip(request).encode()).hexdigest()[:24])
    added = cache.add(key, 1, window)
    if added:
        return True
    try:
        n = cache.incr(key)
    except ValueError:
        cache.set(key, 1, window)
        return True
    return n <= limit


def ratelimit(bucket: str, limit: int, window: int):
    def deco(view):
        @wraps(view)
        def inner(request, *a, **kw):
            if not hit(bucket, request, limit, window):
                return JsonResponse({"error": "Too many requests. Please wait a moment."}, status=429)
            return view(request, *a, **kw)
        return inner
    return deco
