"""
Tests for platform-level authorization of system settings (Phase 1).

Covers:
- anonymous users cannot read private settings or mutate settings;
- ordinary members (and org owners/admins) receive 403 for mutations and
  never gain platform privileges;
- platform operators can perform permitted operations;
- protected settings (is_editable=False) cannot be modified, even when the
  request includes is_editable=true;
- sensitive keys are never public and private values never serialized;
- service-level calls enforce the same policy as the API.
"""
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.audit_logs.models import AuditLog
from apps.core.tests.utils import (
    TenantTestCaseMixin,
    create_membership,
    create_user,
)
from apps.settings.models import SystemSetting
from apps.settings.selectors import SettingsSelector
from apps.settings.services import SettingsService

User = get_user_model()

LIST_URL = '/api/v1/settings/system/'
DETAIL_URL = '/api/v1/settings/system/{pk}/'


def make_operator(email='operator@example.com', username='operator'):
    return create_user(
        email=email,
        username=username,
        is_staff=True,
        is_superuser=True,
    )


class SystemSettingAPITest(TenantTestCaseMixin, APITestCase):
    """API boundary authorization for system settings."""

    def setUp(self):
        self.client = APIClient()
        self.public_setting = SystemSetting.objects.create(
            key='site.name', value='FixFlow', is_public=True
        )
        self.private_setting = SystemSetting.objects.create(
            key='internal.flag', value='top-secret-value', is_public=False
        )
        self.protected_setting = SystemSetting.objects.create(
            key='license.policy', value='strict', is_editable=False
        )
        self.member = create_user(email='member@example.com', username='member')
        create_membership(self.member, self.organization, is_admin=False)

    def test_anonymous_get_list_sees_only_public_settings(self):
        response = self.client.get(LIST_URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        keys = [item['key'] for item in response.data]
        self.assertIn('site.name', keys)
        self.assertNotIn('internal.flag', keys)
        self.assertNotIn('license.policy', keys)

    def test_anonymous_cannot_read_private_setting_detail(self):
        response = self.client.get(DETAIL_URL.format(pk=self.private_setting.pk))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_anonymous_can_read_public_setting_detail(self):
        response = self.client.get(DETAIL_URL.format(pk=self.public_setting.pk))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['value'], 'FixFlow')

    def test_anonymous_cannot_mutate(self):
        response = self.client.post(LIST_URL, {'key': 'x.y', 'value': '1'})
        self.assertIn(
            response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        )
        response = self.client.put(
            DETAIL_URL.format(pk=self.public_setting.pk), {'value': 'nope'}
        )
        self.assertIn(
            response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        )
        response = self.client.delete(DETAIL_URL.format(pk=self.public_setting.pk))
        self.assertIn(
            response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        )

    def test_ordinary_member_sees_only_public_and_cannot_mutate(self):
        self.client.force_authenticate(user=self.member)

        response = self.client.get(LIST_URL)
        keys = [item['key'] for item in response.data]
        self.assertIn('site.name', keys)
        self.assertNotIn('internal.flag', keys)

        response = self.client.post(
            LIST_URL, {'key': 'member.key', 'value': 'x'}
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.put(
            DETAIL_URL.format(pk=self.private_setting.pk), {'value': 'x'}
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        response = self.client.delete(DETAIL_URL.format(pk=self.private_setting.pk))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_organization_admin_does_not_gain_platform_privileges(self):
        admin = create_user(email='orgadmin@example.com', username='orgadmin')
        create_membership(admin, self.organization, is_admin=True, is_owner=True)
        self.client.force_authenticate(user=admin)
        response = self.client.post(
            LIST_URL, {'key': 'org.key', 'value': 'x'}
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(SystemSetting.objects.filter(key='org.key').exists())

    def test_platform_operator_can_create_update_delete(self):
        operator = make_operator()
        self.client.force_authenticate(user=operator)

        response = self.client.post(
            LIST_URL,
            {'key': 'feature.x', 'value': 'on', 'value_type': 'string'},
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        setting = SystemSetting.objects.get(key='feature.x')

        response = self.client.put(
            DETAIL_URL.format(pk=setting.pk), {'value': 'off'}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        setting.refresh_from_db()
        self.assertEqual(setting.value, 'off')

        response = self.client.delete(DETAIL_URL.format(pk=setting.pk))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(SystemSetting.objects.filter(key='feature.x').exists())

    def test_protected_setting_rejects_update_even_with_is_editable_true(self):
        operator = make_operator(email='op2@example.com', username='op2')
        self.client.force_authenticate(user=operator)

        response = self.client.put(
            DETAIL_URL.format(pk=self.protected_setting.pk),
            {'value': 'loose', 'is_editable': True},
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.protected_setting.refresh_from_db()
        self.assertEqual(self.protected_setting.value, 'strict')
        self.assertFalse(self.protected_setting.is_editable)

    def test_update_cannot_change_privileged_metadata(self):
        operator = make_operator(email='op3@example.com', username='op3')
        self.client.force_authenticate(user=operator)

        response = self.client.put(
            DETAIL_URL.format(pk=self.public_setting.pk),
            {
                'value': 'FixFlow2',
                'key': 'hijacked.key',
                'is_public': False,
                'is_editable': False,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.public_setting.refresh_from_db()
        self.assertEqual(self.public_setting.key, 'site.name')
        self.assertTrue(self.public_setting.is_public)
        self.assertTrue(self.public_setting.is_editable)
        self.assertEqual(self.public_setting.value, 'FixFlow2')

    def test_sensitive_key_cannot_be_public(self):
        operator = make_operator(email='op4@example.com', username='op4')
        self.client.force_authenticate(user=operator)
        response = self.client.post(
            LIST_URL,
            {'key': 'smtp.api_key', 'value': 's3cret', 'is_public': True},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(SystemSetting.objects.filter(key='smtp.api_key').exists())

    def test_audit_entries_written_without_secret_values(self):
        operator = make_operator(email='op5@example.com', username='op5')
        self.client.force_authenticate(user=operator)

        self.client.post(
            LIST_URL, {'key': 'audit.key', 'value': 'audit-secret-value'}
        )
        setting = SystemSetting.objects.get(key='audit.key')
        self.client.put(DETAIL_URL.format(pk=setting.pk), {'value': 'new-secret'})
        self.client.delete(DETAIL_URL.format(pk=setting.pk))

        logs = AuditLog.objects.filter(
            entity_type='SystemSetting', entity_id=str(setting.pk)
        )
        self.assertGreaterEqual(logs.count(), 3)
        for log in logs:
            self.assertNotIn('audit-secret-value', (log.notes or ''))
            self.assertNotIn('new-secret', str(log.new_values))

    def test_duplicate_key_returns_400(self):
        operator = make_operator(email='op6@example.com', username='op6')
        self.client.force_authenticate(user=operator)
        response = self.client.post(
            LIST_URL, {'key': 'site.name', 'value': 'dup'}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class SystemSettingHTMLViewTest(TenantTestCaseMixin, TestCase):
    """The settings page must not leak private values to ordinary members."""

    def setUp(self):
        self.public_setting = SystemSetting.objects.create(
            key='site.name', value='FixFlow', is_public=True
        )
        self.private_setting = SystemSetting.objects.create(
            key='internal.token', value='html-secret-value', is_public=False
        )

    def test_ordinary_member_sees_only_public_settings(self):
        member = create_user(email='plain@example.com', username='plain')
        create_membership(member, self.organization, is_admin=False)
        self.client.force_login(member)
        response = self.client.get(reverse('general_settings'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'site.name')
        self.assertNotContains(response, 'html-secret-value')
        self.assertNotContains(response, 'internal.token')

    def test_platform_operator_sees_all_settings(self):
        operator = make_operator()
        self.client.force_login(operator)
        response = self.client.get(reverse('general_settings'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'internal.token')


class SystemSettingServiceTest(TestCase):
    """Service boundary enforces the same policy without an API request."""

    def setUp(self):
        self.factory = RequestFactory()

    def _service_for(self, user):
        request = self.factory.get('/')
        request.user = user
        return SettingsService(request)

    def test_service_denies_non_operator_create(self):
        member = create_user(email='svc-member@example.com', username='svc-member')
        service = self._service_for(member)
        with self.assertRaises(Exception):
            service.create_system_setting({'key': 'svc.key', 'value': 'x'})
        self.assertFalse(SystemSetting.objects.filter(key='svc.key').exists())

    def test_service_denies_non_operator_update(self):
        setting = SystemSetting.objects.create(key='svc.edit', value='a')
        member = create_user(email='svc-m2@example.com', username='svc-m2')
        service = self._service_for(member)
        with self.assertRaises(Exception):
            service.update_system_setting(setting.pk, {'value': 'b'})
        setting.refresh_from_db()
        self.assertEqual(setting.value, 'a')

    def test_service_denies_non_operator_delete(self):
        setting = SystemSetting.objects.create(key='svc.del', value='a')
        member = create_user(email='svc-m3@example.com', username='svc-m3')
        service = self._service_for(member)
        with self.assertRaises(Exception):
            service.delete_system_setting(setting.pk)
        self.assertTrue(SystemSetting.objects.filter(pk=setting.pk).exists())

    def test_service_allows_operator_full_lifecycle(self):
        operator = make_operator(email='svc-op@example.com', username='svc-op')
        service = self._service_for(operator)

        created = service.create_system_setting(
            {'key': 'svc.full', 'value': 'a', 'is_editable': False}
        )
        self.assertIsNotNone(created)

        with self.assertRaises(Exception):
            service.update_system_setting(created['id'], {'value': 'b'})

        self.assertTrue(service.delete_system_setting(created['id']))
        self.assertFalse(SystemSetting.objects.filter(key='svc.full').exists())

    def test_selector_hides_private_settings_from_members(self):
        SystemSetting.objects.create(key='priv.one', value='hidden', is_public=False)
        SystemSetting.objects.create(key='pub.one', value='visible', is_public=True)
        member = create_user(email='sel-m@example.com', username='sel-m')
        request = self.factory.get('/')
        request.user = member
        selector = SettingsSelector(request)
        keys = [item['key'] for item in selector.get_system_settings()]
        self.assertEqual(keys, ['pub.one'])
        private = SystemSetting.objects.get(key='priv.one')
        self.assertIsNone(selector.get_system_setting(private.pk))
