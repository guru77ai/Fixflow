"""
Tests for backup API authorization.

Backups contain the whole database and must only be reachable by platform
operators (active staff superusers): regular organization members and
anonymous users must be denied on every operation.
"""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.backups.models import Backup


class BackupAuthorizationTest(TenantTestCaseMixin, APITestCase):
    """A regular organization admin (not a platform operator) must be denied."""

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _make_backup(self):
        return Backup.objects.create(
            file_name='backup-2023.sql',
            file_path='/tmp/backup-2023.sql',
        )

    def test_anonymous_is_denied(self):
        client = APIClient()
        response = client.get(reverse('backups:api_list'))
        self.assertIn(response.status_code, (
            status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN
        ))

    def test_organization_member_cannot_list_backups(self):
        response = self.client.get(reverse('backups:api_list'))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_organization_member_cannot_create_backup(self):
        response = self.client.post(
            reverse('backups:api_list'), {'description': 'evil'}
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_organization_member_cannot_read_backup(self):
        backup = self._make_backup()
        response = self.client.get(reverse('backups:api_detail', args=[backup.pk]))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_organization_member_cannot_delete_backup(self):
        backup = self._make_backup()
        response = self.client.delete(reverse('backups:api_detail', args=[backup.pk]))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Backup.objects.filter(pk=backup.pk).exists())


class PlatformOperatorBackupTest(TenantTestCaseMixin, APITestCase):

    def test_platform_operator_can_list_backups(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        operator = User.objects.create_user(
            email='operator@example.com', username='operator',
            password='testpass123!', is_staff=True, is_superuser=True,
        )
        client = APIClient()
        client.force_authenticate(user=operator)
        response = client.get(reverse('backups:api_list'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
