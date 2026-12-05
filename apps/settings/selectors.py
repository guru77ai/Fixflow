"""
Selectors for the settings application.

System settings are a platform-level resource. Private (non-public) settings
are only ever visible to platform operators; ordinary and anonymous callers
receive only settings explicitly marked ``is_public`` and whose keys are not
sensitive. This keeps private values out of list, detail, and HTML responses.
"""
from apps.core import tenant

from .models import SystemSetting, OrganizationSetting, BranchSetting, UserSetting
from .services import is_sensitive_key


class SettingsSelector:
    """
    Selector for settings queries.
    """

    def __init__(self, request):
        self.request = request
        self.user = request.user

    def _is_platform_operator(self):
        return tenant.is_platform_operator(self.user)

    def get_system_setting(self, pk):
        """
        Get a system setting by ID.

        Private settings resolve to ``None`` for non-operators, so callers
        cannot learn whether a protected setting exists.
        """
        try:
            setting = SystemSetting.objects.get(pk=pk)
        except SystemSetting.DoesNotExist:
            return None

        if not setting.is_public and not self._is_platform_operator():
            return None
        if setting.is_public and is_sensitive_key(setting.key):
            # Defense in depth: a sensitive key must never be readable here,
            # even if it was flagged public before this policy existed.
            return None

        return self.get_system_setting_data(setting)

    def get_system_settings(self, **filters):
        """
        Get the list of system settings visible to the caller.

        Non-operators see only explicitly public, non-sensitive settings.
        """
        queryset = SystemSetting.objects.all()

        if not self._is_platform_operator():
            queryset = queryset.filter(is_public=True).exclude(
                key__iregex=r'(secret|password|passwd|token|api[_-]?key|private[_-]?key|credential)'
            )

        # Apply filters
        if 'category_id' in filters:
            queryset = queryset.filter(category_id=filters['category_id'])

        if 'key' in filters:
            queryset = queryset.filter(key=filters['key'])

        if 'is_public' in filters:
            queryset = queryset.filter(is_public=filters['is_public'])

        if 'search' in filters and filters['search']:
            search = filters['search']
            queryset = queryset.filter(
                key__icontains=search
            )

        return [
            self.get_system_setting_data(setting) for setting in queryset.order_by('category__order', 'key')
        ]

    def get_system_setting_data(self, setting):
        """
        Get system setting data for responses.
        """
        return {
            'id': str(setting.id),
            'category': {
                'id': str(setting.category.id) if setting.category else None,
                'name': setting.category.name if setting.category else None,
                'code': setting.category.code if setting.category else None,
            } if setting.category else None,
            'key': setting.key,
            'value': setting.value,
            'value_type': setting.value_type,
            'value_display': self.get_value_display(setting),
            'description': setting.description,
            'is_editable': setting.is_editable,
            'is_public': setting.is_public,
            'created_at': setting.created_at,
            'updated_at': setting.updated_at,
        }

    def get_value_display(self, setting):
        """
        Get the display value for a setting based on its type.
        """
        if setting.value_type == 'boolean':
            return 'Yes' if setting.get_value() else 'No'
        elif setting.value_type == 'json':
            return '[JSON Data]'
        else:
            return setting.value

    def get_organization_setting(self, pk):
        """
        Get an organization setting by ID.
        """
        try:
            setting = OrganizationSetting.objects.get(pk=pk)

            # Check organization access
            if not self.has_organization_access(setting.organization_id):
                return None

            return self.get_organization_setting_data(setting)
        except OrganizationSetting.DoesNotExist:
            return None

    def get_organization_settings(self, organization_id, **filters):
        """
        Get a list of organization settings.
        """
        queryset = OrganizationSetting.objects.filter(organization_id=organization_id)

        # Check organization access
        if not self.has_organization_access(organization_id):
            return []

        # Apply filters
        if 'category_id' in filters:
            queryset = queryset.filter(category_id=filters['category_id'])

        if 'key' in filters:
            queryset = queryset.filter(key=filters['key'])

        if 'search' in filters and filters['search']:
            search = filters['search']
            queryset = queryset.filter(
                key__icontains=search
            )

        return [
            self.get_organization_setting_data(setting) for setting in queryset.order_by('category__order', 'key')
        ]

    def get_organization_setting_data(self, setting):
        """
        Get organization setting data for responses.
        """
        return {
            'id': str(setting.id),
            'organization': {
                'id': str(setting.organization.id),
                'name': setting.organization.name,
                'code': setting.organization.code,
            },
            'category': {
                'id': str(setting.category.id) if setting.category else None,
                'name': setting.category.name if setting.category else None,
                'code': setting.category.code if setting.category else None,
            } if setting.category else None,
            'key': setting.key,
            'value': setting.value,
            'value_type': setting.value_type,
            'value_display': self.get_value_display(setting),
            'description': setting.description,
            'created_at': setting.created_at,
            'updated_at': setting.updated_at,
        }

    def has_organization_access(self, organization_id):
        """
        Check if user has active access to an organization.
        """
        if not getattr(self.user, 'is_authenticated', False):
            return False

        if tenant.is_platform_operator(self.user):
            return True

        from apps.organizations.models import Organization
        try:
            organization = Organization.objects.get(pk=organization_id)
        except (Organization.DoesNotExist, ValueError, TypeError):
            return False
        if not organization.is_active:
            return False
        return tenant.get_active_membership(self.user, organization) is not None
