"""
Context processors for the core application.

These processors are strictly read-only: they never select a tenant, never
mutate the session, and never expose branches the user cannot access.
Canonical tenant context is established by TenantContextMiddleware (HTML)
or TenantContextPermission (API).
"""
from django.conf import settings
from django.utils import timezone

from apps.core import tenant


def organization_context(request):
    """Expose the validated current organization and the user's organizations."""
    context = {
        'current_organization': getattr(request, 'organization', None),
        'organizations': [],
    }

    if request.user.is_authenticated:
        context['organizations'] = list(tenant.get_user_organizations(request.user))
        if context['current_organization'] is not None:
            request.current_organization = context['current_organization']

    return context


def branch_context(request):
    """
    Expose the validated current branch and only the branches of the current
    organization the user is authorized to access.
    """
    current_organization = getattr(request, 'organization', None)
    context = {
        'current_branch': getattr(request, 'branch', None),
        'branches': [],
    }

    if request.user.is_authenticated and current_organization is not None:
        context['branches'] = list(
            tenant.get_accessible_branches(request.user, current_organization)
        )
        if context['current_branch'] is not None:
            request.current_branch = context['current_branch']

    return context


def settings_context(request):
    """Add application settings context to all templates."""
    from apps.settings.models import SystemSetting

    context = {
        'app_settings': {},
        'current_year': timezone.now().year,
        'default_currency': settings.DEFAULT_CURRENCY,
    }

    app_settings = {}
    for setting in SystemSetting.objects.filter(is_public=True):
        app_settings[setting.key] = setting.get_value()
    context['app_settings'] = app_settings

    return context
