"""
Logging helpers: inject the request correlation ID into every log record.
"""
from apps.core.correlation import get_correlation_id


class CorrelationFilter:
    def filter(self, record):
        record.correlation_id = get_correlation_id() or '-'
        return True
