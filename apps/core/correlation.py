"""
Request correlation-ID middleware.

Generates a per-request correlation ID (honoring an inbound X-Request-ID),
makes it available to logging via ``apps.core.correlation.get_correlation_id``
and to log records through ``apps.core.log.CorrelationFilter``, and echoes it
on responses so clients and support staff can tie error reports to specific
log entries.
"""
import threading
import uuid

_current_correlation_id = threading.local()


def get_correlation_id():
    return getattr(_current_correlation_id, 'value', None)


class RequestCorrelationMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        correlation_id = request.headers.get('X-Request-ID') or uuid.uuid4().hex
        # Bound the length; client-supplied values are not trusted.
        correlation_id = correlation_id[:64]
        _current_correlation_id.value = correlation_id
        try:
            response = self.get_response(request)
        finally:
            _current_correlation_id.value = None
        response['X-Request-ID'] = correlation_id
        return response
