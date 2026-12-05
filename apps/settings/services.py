"""
Services for the settings application.

System settings are a platform-level resource: only platform operators may
create, update, or delete them. Authorization is enforced here at the service
boundary in addition to the view boundary, so direct service callers cannot
bypass the policy.

Protected-setting semantics are enforced server-side:

- ``is_editable=False`` blocks every normal update;
- ``is_editable`` / ``is_public`` / ``key`` / ``category_id`` are privileged
  metadata and can never be changed through the normal update path, so a
  caller cannot flip ``is_editable`` back on as part of an update;
- settings whose key looks sensitive (secrets, tokens, passwords, API keys)
  can never be marked public.
"""
import re

from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit_logs.services import AuditLogService
from apps.core import tenant

from .models import SystemSetting, OrganizationSetting, BranchSetting, UserSetting

# Keys matching this pattern are treated as sensitive: their values must never
# be serialized to non-operators or exposed through public read paths.
SENSITIVE_KEY_PATTERN = re.compile(
    r'(secret|password|passwd|token|api[_-]?key|private[_-]?key|credential)',
    re.IGNORECASE,
)

# Fields a normal update may change. Everything else (key, is_editable,
# is_public, category_id) is privileged metadata.
MUTABLE_FIELDS = ('value', 'value_type', 'description')


def is_sensitive_key(key):
    return bool(key and SENSITIVE_KEY_PATTERN.search(key))


class SettingsService:
    """
    Service for settings operations.
    """

    def __init__(self, request):
        self.request = request
        self.user = request.user

    def _require_platform_operator(self):
        if not tenant.is_platform_operator(self.user):
            raise PermissionDenied('Platform operator privileges required.')

    def _audit_context(self):
        return {
            'ip_address': getattr(self.request, 'META', {}).get('REMOTE_ADDR'),
            'request_path': getattr(self.request, 'path', None),
            'user_agent': getattr(self.request, 'META', {}).get('HTTP_USER_AGENT', '')[:255],
        }

    def _audit(self, action, setting, notes):
        AuditLogService.record(
            action,
            self.user,
            entity_type='SystemSetting',
            entity_id=setting.pk,
            entity_repr=setting.key,
            notes=notes,
            **self._audit_context(),
        )

    def create_system_setting(self, data):
        """
        Create a new system setting (platform operators only).
        """
        self._require_platform_operator()

        key = data.get('key')
        if not key:
            raise ValidationError({'key': 'This field is required.'})

        if SystemSetting.objects.filter(key=key).exists():
            return None

        is_public = bool(data.get('is_public', False))
        if is_public and is_sensitive_key(key):
            raise ValidationError(
                {'is_public': 'Sensitive settings cannot be made public.'}
            )

        setting = SystemSetting.objects.create(
            category_id=data.get('category_id'),
            key=key,
            value=data.get('value'),
            value_type=data.get('value_type', 'string'),
            description=data.get('description', ''),
            is_editable=data.get('is_editable', True),
            is_public=is_public,
        )
        self._audit('create', setting, notes='System setting created')
        return self.get_system_setting_data(setting)

    def update_system_setting(self, pk, data):
        """
        Update a system setting (platform operators only).

        Privileged metadata sent by the client (is_editable, is_public, key,
        category_id) is silently ignored: it can never be changed through the
        normal update path. Protected settings (is_editable=False) reject all
        updates.
        """
        self._require_platform_operator()

        try:
            setting = SystemSetting.objects.get(pk=pk)
        except SystemSetting.DoesNotExist:
            return None

        if not setting.is_editable:
            self._audit('update', setting, notes='Denied: setting is protected')
            raise PermissionDenied('This setting is protected and cannot be modified.')

        changed = {}
        for field in MUTABLE_FIELDS:
            if field in data and data[field] != getattr(setting, field):
                changed[field] = data[field]
        if 'value_type' in changed and changed['value_type'] not in dict(
            SystemSetting.VALUE_TYPE_CHOICES
        ):
            raise ValidationError({'value_type': 'Invalid value type.'})

        if changed:
            for field, new_value in changed.items():
                setattr(setting, field, new_value)
            setting.save()
            # Audit the change without recording secret values.
            AuditLogService.record(
                'update',
                self.user,
                entity_type='SystemSetting',
                entity_id=setting.pk,
                entity_repr=setting.key,
                changed_fields=sorted(changed.keys()),
                old_values={'value': '<redacted>'} if 'value' in changed else {},
                new_values={'value': '<redacted>'} if 'value' in changed else {},
                notes='System setting updated (%s)' % ', '.join(sorted(changed.keys())),
                **self._audit_context(),
            )

        return self.get_system_setting_data(setting)

    def delete_system_setting(self, pk):
        """
        Delete a system setting (platform operators only).
        """
        self._require_platform_operator()

        try:
            setting = SystemSetting.objects.get(pk=pk)
        except SystemSetting.DoesNotExist:
            return False
        self._audit('delete', setting, notes='System setting deleted')
        setting.delete()
        return True

    def get_system_setting_data(self, setting):
        """
        Get system setting data for API responses.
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
            'description': setting.description,
            'is_editable': setting.is_editable,
            'is_public': setting.is_public,
            'created_at': setting.created_at.isoformat(),
            'updated_at': setting.updated_at.isoformat(),
        }

    def create_organization_setting(self, data):
        """
        Create a new organization setting.
        """
        organization_id = data.get('organization_id')

        # Check if user has access to the organization
        if not self.has_organization_access(organization_id):
            return None

        if OrganizationSetting.objects.filter(
            organization_id=organization_id,
            key=data.get('key')
        ).exists():
            return None

        setting = OrganizationSetting.objects.create(
            organization_id=organization_id,
            category_id=data.get('category_id'),
            key=data.get('key'),
            value=data.get('value'),
            value_type=data.get('value_type', 'string'),
            description=data.get('description', '')
        )

        return self.get_organization_setting_data(setting)

    def update_organization_setting(self, pk, data):
        """
        Update an organization setting.
        """
        try:
            setting = OrganizationSetting.objects.get(pk=pk)

            # Check permissions
            if not self.has_organization_access(setting.organization_id):
                return None

            if 'value' in data:
                setting.value = data['value']
            if 'value_type' in data:
                setting.value_type = data['value_type']
            if 'description' in data:
                setting.description = data['description']

            setting.save()

            return self.get_organization_setting_data(setting)
        except OrganizationSetting.DoesNotExist:
            return None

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
