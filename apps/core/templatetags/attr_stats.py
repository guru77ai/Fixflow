"""
Jinja-style attribute selection filters for Django templates.

`selectattr` and `rejectattr` do not exist in Django's built-in filters, so
templates that used them raised TemplateSyntaxError at render time. These
implementations work on both attribute-bearing objects and dicts.
"""
from django import template


def _get_attr(item, name):
    try:
        return getattr(item, name)
    except (AttributeError, TypeError):
        try:
            return item[name]
        except (KeyError, IndexError, TypeError):
            return False


def _match(item, name):
    return bool(_get_attr(item, name))


register = template.Library()


@register.filter
def selectattr(items, name):
    return [item for item in items if _match(item, name)]


@register.filter
def rejectattr(items, name):
    return [item for item in items if not _match(item, name)]
