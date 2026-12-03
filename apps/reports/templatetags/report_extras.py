"""Template filters for report templates."""
from django import template
from django.utils.translation import gettext_lazy as _

register = template.Library()


@register.filter
def percent_of(value, total):
    """Return ``value`` as a percentage of ``total`` (safe against zero)."""
    try:
        value = float(value)
        total = float(total)
    except (TypeError, ValueError):
        return 0
    if total <= 0:
        return 0
    return round((value / total) * 100, 1)
