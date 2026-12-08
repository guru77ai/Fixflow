"""
Middleware for organization and branch context resolution.

Delegates all membership/branch-access validation to the shared tenant
resolver (apps.core.tenant) so HTML and API requests follow identical rules.
Enforcement is skipped based on resolved URL names rather than fragile
path-prefix checks, which prevents redirect loops under i18n-prefixed routes.
"""
from django.contrib import messages
from django.shortcuts import redirect
from django.utils.translation import gettext_lazy as _
from rest_framework.views import APIView

from apps.core import tenant

# URL names (namespaced) where tenant context must not be enforced.
# Enforcing it there would create redirect loops.
EXEMPT_URL_NAMES = frozenset({
    'login', 'logout', 'register', 'password_reset', 'password_reset_done',
    'password_reset_confirm', 'password_reset_complete', 'password_change',
    'profile', 'profile_edit', 'settings', 'set_language',
    'general_settings',
    'organization_select', 'branch_select',
    'organization_create', 'organization_list',
})


def _is_exempt(request):
    match = getattr(request, 'resolver_match', None)
    if match is None:
        return False
    if match.app_name == 'admin' or (match.namespace or '').startswith('admin'):
        return True
    return match.url_name in EXEMPT_URL_NAMES


def _is_api_view(request):
    """
    DRF endpoints must not receive HTML redirects: authenticated API requests
    without tenant context are denied by TenantContextPermission (403 JSON).
    """
    match = getattr(request, 'resolver_match', None)
    view_class = getattr(match, 'view_class', None) if match else None
    return view_class is not None and issubclass(view_class, APIView)


class TenantContextMiddleware:
    """
    Resolves and validates the current organization and branch for the request.

    Sets request.organization and request.branch. Fails closed for
    authenticated users without a valid tenant context by redirecting to the
    organization/branch selection pages. Runs in process_view because
    request.resolver_match is only available after URL resolution.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if (
            not request.user.is_authenticated
            or _is_exempt(request)
            or _is_api_view(request)
        ):
            return None

        response = self.resolve_context(request)
        if response is not None:
            return response
        return None

    def resolve_context(self, request):
        organization = tenant.resolve_organization(request)
        if organization is None:
            request.organization = None
            request.branch = None
            messages.error(request, _('Please select an organization.'))
            return redirect('organization_select')

        request.organization = organization
        request.session['organization_id'] = str(organization.pk)

        branch = tenant.resolve_branch(request, organization)
        if branch is None:
            request.branch = None
            if tenant.get_accessible_branches(request.user, organization).exists():
                messages.error(request, _('Please select a branch.'))
                return redirect('branch_select')
            return None

        request.branch = branch
        request.session['branch_id'] = str(branch.pk)
        return None


# Backwards-compatible aliases.
OrganizationContextMiddleware = TenantContextMiddleware
BranchContextMiddleware = TenantContextMiddleware


class SecurityHeadersMiddleware:
    """
    Adds a Content-Security-Policy and related headers to every response.

    The policy allows only the pinned third-party CDN hosts used by the base
    template; 'unsafe-inline' remains necessary for the codebase's many inline
    scripts and styles until they are migrated to nonces.
    """

    CONTENT_SECURITY_POLICY = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' "
        "https://cdn.jsdelivr.net https://code.jquery.com "
        "https://unpkg.com https://cdn.datatables.net; "
        "style-src 'self' 'unsafe-inline' "
        "https://cdn.jsdelivr.net https://cdn.datatables.net; "
        "font-src 'self' data: https://cdn.jsdelivr.net; "
        "img-src 'self' data: https://cdn.datatables.net; "
        "connect-src 'self' https://cdn.datatables.net; "
        "frame-ancestors 'self'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault(
            'Content-Security-Policy', self.CONTENT_SECURITY_POLICY
        )
        return response
