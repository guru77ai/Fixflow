"""
Base DRF view classes that make tenant-policy composition explicit.

The global REST_FRAMEWORK defaults are ``IsAuthenticated`` +
``TenantContextPermission``. Any view that overrides ``permission_classes``
must therefore re-declare the full policy it intends to enforce; "just
IsAuthenticated" silently removes tenant-context resolution and leaves
``request.organization`` unset, which selectors then have to interpret.

Convention:

- ``TenantAPIView`` — authenticated request with a validated organization
  (and optional branch) context. Use for every organization-scoped endpoint.
- ``PlatformAPIView`` — authenticated platform operator. Use for
  platform-wide resources (backups, platform audits).
- Plain ``APIView`` with ``[IsAuthenticated]`` is reserved for genuinely
  global or user-owned endpoints; each one carries a docstring explaining
  why tenant context is not required (see the static policy test in
  ``apps.core.tests.test_api_policy``).
"""
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.core.permissions import PlatformOperatorPermission, TenantContextPermission


class TenantAPIView(APIView):
    """
    Authenticated, tenant-validated endpoint.

    ``TenantContextPermission`` runs after authentication and resolves
    ``request.organization`` / ``request.branch`` through the shared tenant
    resolver, failing closed (403) when context is missing or unauthorized.
    """

    permission_classes = [IsAuthenticated, TenantContextPermission]


class PlatformAPIView(APIView):
    """
    Authenticated platform-operator endpoint.

    Tenant context is deliberately not required: platform resources are not
    organization-scoped.
    """

    permission_classes = [IsAuthenticated, PlatformOperatorPermission]
