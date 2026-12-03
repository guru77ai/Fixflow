"""
Shared rate-limiting utilities for HTML views and DRF endpoints.

All limits are enforced through the Django cache so that every worker
pointing at the same cache backend shares one counter per scope. Configure
limits with the RATELIMIT_RATES setting (``{'scope': 'limit/period'}``,
period in seconds/minutes/hours/days). A scope without a configured rate
is not limited.

Identity keying:
- IP-only scopes: the client IP (REMOTE_ADDR). Do not trust spoofable
  X-Forwarded-For headers; configure the reverse proxy to populate
  REMOTE_ADDR instead.
- User-keyed scopes (names ending in ``_user``): IP + submitted username,
  so one attacker cannot lock out everyone sharing their IP, while the
  companion IP-only scope still caps per-IP volume.

If the cache backend is unavailable the limiter fails open (logs an error
and allows the request) so an outage cannot take authentication down; the
counters themselves are best-effort.
"""
import functools
import logging
import time

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
from rest_framework.throttling import BaseThrottle
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

logger = logging.getLogger('apps.security')

_UNIT_SECONDS = {'s': 1, 'm': 60, 'h': 3600, 'd': 86400}

RATE_LIMITED_MESSAGE = 'Too many requests. Please try again later.'


def get_rate(scope):
    """Return (limit, window_seconds) for a scope, or None when unlimited/invalid."""
    rates = getattr(settings, 'RATELIMIT_RATES', {}) or {}
    raw = rates.get(scope)
    if not raw:
        return None
    number, _, unit = str(raw).partition('/')
    try:
        limit = int(number)
    except ValueError:
        logger.error("Invalid RATELIMIT_RATES entry for scope '%s': %r", scope, raw)
        return None
    window = _UNIT_SECONDS.get(unit.strip()[:1].lower())
    if window is None or limit <= 0:
        logger.error("Invalid RATELIMIT_RATES entry for scope '%s': %r", scope, raw)
        return None
    return limit, window


def get_client_ip(request):
    return request.META.get('REMOTE_ADDR', 'unknown')


def _identity(request, scope):
    ip = get_client_ip(request)
    if scope.endswith('_user'):
        username = request.POST.get('username') or request.POST.get('email') or '-'
        return f'{ip}:{str(username)[:150]}'
    return ip


def allow_request(scope, request):
    """Return True when the request is within the limit for the scope."""
    rate = get_rate(scope)
    if rate is None:
        return True
    limit, window = rate
    now = int(time.time())
    window_start = now - (now % window)
    key = f'ratelimit:{scope}:{_identity(request, scope)}:{window_start}'
    try:
        count = cache.get(key)
        if count is None:
            cache.set(key, 1, window)
            return True
        if count >= limit:
            return False
        cache.incr(key)
    except Exception:
        logger.exception('Rate-limit cache unavailable; failing open for scope %s', scope)
        return True
    return True


def seconds_until_window_end(scope, now=None):
    rate = get_rate(scope)
    if rate is None:
        return 0
    _, window = rate
    now = int(time.time() if now is None else now)
    return max(window - (now % window), 1)


def rate_limit(*scopes):
    """Decorator enforcing one or more rate-limit scopes on a Django view."""
    def decorator(view_func):
        @functools.wraps(view_func)
        def wrapped(request, *args, **kwargs):
            for scope in scopes:
                if not allow_request(scope, request):
                    logger.warning(
                        'Rate limit exceeded: scope=%s ip=%s path=%s',
                        scope,
                        get_client_ip(request),
                        request.path,
                    )
                    return HttpResponse(RATE_LIMITED_MESSAGE, status=429)
            return view_func(request, *args, **kwargs)
        return wrapped
    return decorator


class CacheRateThrottle(BaseThrottle):
    """
    DRF throttle backed by the shared cache limiter.

    Uses ``view.throttle_scope`` (or the class-level ``scope``) and reads its
    rate from RATELIMIT_RATES at request time, so tests can override limits
    with ``override_settings``.
    """
    scope = None

    def allow_request(self, request, view):
        scope = self.scope or getattr(view, 'throttle_scope', None)
        if not scope:
            return True
        self.scope = scope
        return allow_request(scope, request)

    def wait(self):
        return seconds_until_window_end(self.scope)


class ThrottledTokenObtainPairView(TokenObtainPairView):
    """Token obtain endpoint protected by the 'token' rate-limit scope."""
    throttle_classes = [CacheRateThrottle]
    throttle_scope = 'token'


class ThrottledTokenRefreshView(TokenRefreshView):
    """Token refresh endpoint protected by the 'token_refresh' rate-limit scope."""
    throttle_classes = [CacheRateThrottle]
    throttle_scope = 'token_refresh'
