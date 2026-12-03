"""
Phase 5 regression tests: audit logging wrapper resilience and backup
operation audit coverage.
"""
from django.test import TestCase

from apps.audit_logs.models import AuditLog
from apps.audit_logs.services import AuditLogService
from apps.backups.services import BackupService
from apps.core.tests.utils import TenantTestCaseMixin, create_user


class AuditLogServiceRecordTests(TenantTestCaseMixin, TestCase):
    def test_record_writes_entry_with_context(self):
        entry = AuditLogService.record(
            'other',
            self.user,
            entity=None,
            entity_type='Test',
            organization=self.organization,
            branch=self.branch,
            notes='unit test',
        )
        self.assertIsNotNone(entry)
        self.assertEqual(entry.action, 'other')
        self.assertEqual(entry.organization, self.organization)
        self.assertEqual(entry.user_email, self.user.email)

    def test_record_never_raises_when_sink_fails(self):
        self.assertIsNone(
            AuditLogService.record(
                'other',
                self.user,
                organization='not-a-organization-pk',
            )
        )

    def test_record_financial_writes_entry(self):
        entry = AuditLogService.record_financial(
            'sale',
            self.user,
            amount=100,
            reference='S-0001',
            organization=self.organization,
        )
        self.assertIsNotNone(entry)
        self.assertEqual(entry.operation, 'sale')


class BackupAuditTests(TenantTestCaseMixin, TestCase):
    def test_failed_backup_creation_is_audited(self):
        request = type('Request', (), {})()
        request.user = create_user(email='backup@example.com', username='backup')
        request.META = {'REMOTE_ADDR': '127.0.0.1', 'HTTP_USER_AGENT': 'test'}
        request.path = '/backups/'
        request.organization = self.organization

        service = BackupService(request)
        result = service.create_backup(description='drill', backup_type='manual')
        # In-memory test database is not a real file, so creation fails
        # closed — but the failure must still be audited.
        self.assertIsNone(result)
        self.assertTrue(
            AuditLog.objects.filter(
                action='backup',
                is_successful=False,
                organization=self.organization,
            ).exists()
        )
