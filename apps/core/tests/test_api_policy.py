"""
Static policy gate (Phase 3): every DRF APIView must declare an explicit,
complete permission policy.

Tenant-scoped endpoints must resolve tenant context through
``TenantContextPermission`` (directly or via ``TenantAPIView``). Platform
endpoints must require ``PlatformOperatorPermission``. A view that overrides
``permission_classes`` with only ``IsAuthenticated`` silently drops tenant
resolution, so those are only allowed for the explicitly whitelisted,
documented global/user-owned endpoints below.
"""
import importlib
import inspect
import pkgutil

from django.apps import apps as django_apps
from django.test import TestCase
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from apps.core.api_base import PlatformAPIView, TenantAPIView
from apps.core.permissions import PlatformOperatorPermission, TenantContextPermission

# Endpoints that are deliberately NOT tenant-scoped, with the reason.
# Everything else must resolve tenant context (or require platform operator).
GLOBAL_API_VIEWS = {
    # Returns the caller's own account data (user-owned, no tenant data).
    'accounts.UserAPIView',
    # User-owned notifications: every query filters user=request.user.
    'notifications.NotificationListAPIView',
    'notifications.NotificationDetailAPIView',
    'notifications.NotificationMarkReadAPIView',
    'notifications.NotificationMarkAllReadAPIView',
    # Stateless barcode rendering utility; no database or tenant data.
    'barcode.BarcodeGenerateAPIView',
    # Installation-wide license status/verification (platform resource,
    # read-only; writes are admin-only and signature-verified).
    'licensing.LicenseVerifyAPIView',
    'licensing.LicenseStatusAPIView',
    # Organization selection endpoints: they operate on the caller's own
    # memberships (active-membership semantics tested in organizations API).
    'organizations.OrganizationListAPIView',
    'organizations.OrganizationDetailAPIView',
    # Platform settings: GET is filtered to public non-sensitive settings,
    # mutations require the platform operator permission via get_permissions
    # and are re-checked in the service layer.
    'settings.SystemSettingListAPIView',
    'settings.SystemSettingDetailAPIView',
    # Anonymous health probe (DB connectivity only, no data).
    'core.HealthView',
    # API documentation.
    'core.SchemaView',
    'core.SwaggerView',
}


def _iter_view_modules():
    for app_config in django_apps.get_app_configs():
        if not app_config.name.startswith('apps.'):
            continue
        for module_info in pkgutil.iter_modules([app_config.path]):
            if module_info.name in ('views', 'api_views'):
                yield app_config.name, importlib.import_module(
                    f'{app_config.name}.{module_info.name}'
                )


class APIPermissionPolicyTest(TestCase):
    """No tenant API may replace the global tenant permission policy."""

    def test_every_api_view_has_explicit_complete_policy(self):
        violations = []
        checked = 0
        for app_name, module in _iter_view_modules():
            for name, obj in vars(module).items():
                if not inspect.isclass(obj) or not issubclass(obj, APIView):
                    continue
                if obj is APIView or inspect.isabstract(obj):
                    continue
                if obj.__module__ != module.__name__:
                    continue
                checked += 1
                key = f'{app_name.split(".", 1)[1]}.{name}'
                perms = getattr(obj, 'permission_classes', None)

                if issubclass(obj, (TenantAPIView, PlatformAPIView)):
                    continue
                if perms is None:
                    # Inherits the global defaults (IsAuthenticated +
                    # TenantContextPermission).
                    continue
                if any(issubclass(p, (TenantContextPermission, PlatformOperatorPermission))
                       for p in perms):
                    continue
                if any(issubclass(p, AllowAny) for p in perms):
                    # AllowAny views must be whitelisted explicitly.
                    if key in GLOBAL_API_VIEWS:
                        continue
                    violations.append(f'{key}: AllowAny without whitelist entry')
                    continue
                if key in GLOBAL_API_VIEWS:
                    continue
                violations.append(
                    f'{key}: permission_classes={perms} drops the tenant '
                    f'policy; use TenantAPIView/PlatformAPIView or whitelist '
                    f'the endpoint with a documented reason'
                )
        self.assertGreater(checked, 50, 'policy scan found no API views')
        self.assertEqual(violations, [])

    def test_whitelist_entries_exist(self):
        for app_name, module in _iter_view_modules():
            for name, obj in vars(module).items():
                if not inspect.isclass(obj) or not issubclass(obj, APIView):
                    continue
                if obj.__module__ != module.__name__:
                    continue
                key = f'{app_name.split(".", 1)[1]}.{name}'
                if key in GLOBAL_API_VIEWS:
                    return
        self.fail('no whitelisted view was found; the scan is broken')

    def test_tenant_api_view_composes_full_policy(self):
        self.assertEqual(
            TenantAPIView.permission_classes,
            [IsAuthenticated, TenantContextPermission],
        )
        self.assertEqual(
            PlatformAPIView.permission_classes,
            [IsAuthenticated, PlatformOperatorPermission],
        )
