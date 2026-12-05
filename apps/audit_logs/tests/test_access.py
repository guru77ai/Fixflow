"""
Access-control regression tests for audit logs (Phase 4).

- list/detail are bound to the resolved, validated organization;
- inactive memberships and revoked branch grants cannot read audit events;
- cross-tenant IDs resolve to 404 without leaking existence;
- sensitive metadata is redacted from callers without org-wide visibility;
- platform-wide access requires the platform operator permission and lives
  on separate endpoints.
"""
import uuid

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.audit_logs.models import AuditLog, FinancialAuditLog
from apps.core.tests.utils import (
    TenantTestCaseMixin,
    create_branch_access,
    create_membership,
    create_user,
)

User = get_user_model()

LIST_URL = '/api/v1/audit-logs/'
FINANCIAL_LIST_URL = '/api/v1/audit-logs/financial/'
PLATFORM_LIST_URL = '/api/v1/audit-logs/platform/'


def make_audit_log(organization, branch=None, **kwargs):
    kwargs.setdefault('action', 'update')
    kwargs.setdefault('ip_address', '203.0.113.9')
    kwargs.setdefault('user_agent', 'SecretAgent/1.0')
    kwargs.setdefault('request_path', '/api/v1/secret/path/')
    kwargs.setdefault('old_values', {'value': 'before'})
    kwargs.setdefault('new_values', {'value': 'after'})
    kwargs.setdefault('notes', 'test event')
    return AuditLog.objects.create(
        organization=organization, branch=branch, **kwargs
    )


class AuditLogTenantScopingTest(TenantTestCaseMixin, APITestCase):
    """Tenant audit APIs must only expose the resolved organization."""

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.other_log = make_audit_log(self.other_organization)
        self.own_log = make_audit_log(self.organization, self.branch)

    def test_list_scoped_to_resolved_organization(self):
        response = self.client.get(LIST_URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item['id'] for item in response.data]
        self.assertIn(str(self.own_log.id), ids)
        self.assertNotIn(str(self.other_log.id), ids)

    def test_cross_tenant_detail_is_404(self):
        response = self.client.get(f'{LIST_URL}{self.other_log.id}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_own_detail_is_200(self):
        response = self.client.get(f'{LIST_URL}{self.own_log.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_random_id_is_404(self):
        response = self.client.get(f'{LIST_URL}{uuid.uuid4()}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_multi_tenant_user_sees_only_selected_tenant(self):
        create_membership(self.user, self.other_organization, is_admin=True)

        session = self.client.session
        session['organization_id'] = str(self.organization.pk)
        session.save()
        response = self.client.get(LIST_URL)
        ids = [item['id'] for item in response.data]
        self.assertIn(str(self.own_log.id), ids)
        self.assertNotIn(str(self.other_log.id), ids)

        session = self.client.session
        session['organization_id'] = str(self.other_organization.pk)
        session.save()
        response = self.client.get(LIST_URL)
        ids = [item['id'] for item in response.data]
        self.assertIn(str(self.other_log.id), ids)
        self.assertNotIn(str(self.own_log.id), ids)

    def test_inactive_membership_cannot_access(self):
        # Remove active membership: the resolver must deny the request.
        membership = self.user.memberships.first()
        membership.is_active = False
        membership.save()
        response = self.client.get(LIST_URL)
        self.assertIn(
            response.status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )

    def test_inactive_organization_cannot_access(self):
        self.organization.is_active = False
        self.organization.save()
        response = self.client.get(LIST_URL)
        self.assertIn(
            response.status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )


class AuditLogBranchRestrictionTest(TenantTestCaseMixin, APITestCase):
    """Non-admin members only see their branch's (and org-level) events."""

    def setUp(self):
        self.member = create_user(email='member@example.com', username='member')
        create_membership(self.member, self.organization, is_admin=False)
        create_branch_access(self.member, self.branch)
        self.client = APIClient()
        self.client.force_authenticate(user=self.member)

        self.other_branch_log = make_audit_log(
            self.organization, self.other_branch
        )
        self.own_branch_log = make_audit_log(self.organization, self.branch)
        self.org_level_log = make_audit_log(self.organization, branch=None)

    def test_member_cannot_see_other_branch_events(self):
        response = self.client.get(LIST_URL)
        ids = [item['id'] for item in response.data]
        self.assertNotIn(str(self.other_branch_log.id), ids)
        self.assertIn(str(self.own_branch_log.id), ids)
        self.assertIn(str(self.org_level_log.id), ids)

    def test_revoked_branch_grant_denies_branch_events(self):
        access = self.member.branch_access.first()
        access.is_active = False
        access.save()
        response = self.client.get(LIST_URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item['id'] for item in response.data]
        # Branch-scoped events are no longer accessible with a revoked grant;
        # only organization-level events (branch=None) remain visible.
        self.assertNotIn(str(self.own_branch_log.id), ids)
        self.assertNotIn(str(self.other_branch_log.id), ids)


class AuditLogSensitiveFieldTest(TenantTestCaseMixin, APITestCase):
    """IP/user-agent/path and value snapshots are admin/operator-only."""

    def setUp(self):
        self.log = make_audit_log(self.organization, self.branch)
        self.member = create_user(email='member@example.com', username='member')
        create_membership(self.member, self.organization, is_admin=False)
        create_branch_access(self.member, self.branch)

    def test_ordinary_member_gets_redacted_data(self):
        client = APIClient()
        client.force_authenticate(user=self.member)
        response = client.get(f'{LIST_URL}{self.log.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertNotIn('ip_address', data)
        self.assertNotIn('user_agent', data)
        self.assertNotIn('request_path', data)
        self.assertNotIn('old_values', data)
        self.assertNotIn('new_values', data)

    def test_admin_gets_full_data(self):
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.get(f'{LIST_URL}{self.log.id}/')
        data = response.data
        self.assertEqual(data['ip_address'], '203.0.113.9')
        self.assertEqual(data['old_values'], {'value': 'before'})


class PlatformAuditAccessTest(TenantTestCaseMixin, APITestCase):
    """Platform-wide audit access is a distinct capability."""

    def setUp(self):
        self.client = APIClient()
        make_audit_log(self.organization)
        make_audit_log(self.other_organization)

    def test_member_cannot_use_platform_endpoint(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(PLATFORM_LIST_URL)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_org_admin_is_not_implicitly_platform_operator(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(PLATFORM_LIST_URL)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_platform_operator_sees_all_organizations(self):
        operator = create_user(
            email='operator@example.com', username='operator',
            is_staff=True, is_superuser=True,
        )
        self.client.force_authenticate(user=operator)
        response = self.client.get(PLATFORM_LIST_URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        orgs = {item['organization']['id'] for item in response.data if item['organization']}
        self.assertIn(str(self.organization.id), orgs)
        self.assertIn(str(self.other_organization.id), orgs)


class FinancialAuditScopingTest(TenantTestCaseMixin, APITestCase):
    """Financial audit endpoints apply the same tenant policy."""

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.own = FinancialAuditLog.objects.create(
            organization=self.organization,
            branch=self.branch,
            operation='sale',
            amount=100,
            currency='DZD',
            user=self.user,
        )
        self.other = FinancialAuditLog.objects.create(
            organization=self.other_organization,
            operation='refund',
            amount=50,
            currency='DZD',
        )

    def test_list_scoped_to_resolved_organization(self):
        response = self.client.get(FINANCIAL_LIST_URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item['id'] for item in response.data]
        self.assertIn(str(self.own.id), ids)
        self.assertNotIn(str(self.other.id), ids)

    def test_cross_tenant_detail_is_404(self):
        response = self.client.get(f'{FINANCIAL_LIST_URL}{self.other.id}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
