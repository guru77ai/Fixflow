"""
Authorization regression tests for branch administration (Phase 5).

Branch management (create/update/deactivate, manager assignment) requires
the strict organization-admin capability. Ordinary members, inactive
members, and members with only ``can_access_all_branches`` must never be
able to administer branches.
"""
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.audit_logs.models import AuditLog
from apps.branches.models import Branch
from apps.branches.services import BranchService
from apps.core.tests.utils import (
    TenantTestCaseMixin,
    create_branch_access,
    create_membership,
    create_user,
)

User = get_user_model()

API_LIST_URL = '/api/v1/branches/'


def make_branch_payload(organization, **overrides):
    payload = {
        'code': 'NB',
        'name': 'New Branch',
    }
    payload.update(overrides)
    return payload


class BranchAdminAPITest(TenantTestCaseMixin, APITestCase):
    """API boundary: only organization administrators may manage branches."""

    def setUp(self):
        self.client = APIClient()

    def _login(self, user):
        self.client.force_authenticate(user=user)

    def test_admin_can_create_branch(self):
        self._login(self.user)
        response = self.client.post(API_LIST_URL, make_branch_payload(self.organization))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Branch.objects.filter(
            organization=self.organization, code='NB'
        ).exists())

    def test_ordinary_member_cannot_create_branch(self):
        member = create_user(email='member@example.com', username='member')
        create_membership(member, self.organization, is_admin=False)
        create_branch_access(member, self.branch)
        self._login(member)
        response = self.client.post(API_LIST_URL, make_branch_payload(self.organization))
        self.assertIn(
            response.status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )
        self.assertFalse(Branch.objects.filter(code='NB').exists())

    def test_inactive_member_cannot_create_branch(self):
        member = create_user(email='inact@example.com', username='inact')
        create_membership(member, self.organization, is_admin=True, is_active=False)
        self._login(member)
        response = self.client.post(API_LIST_URL, make_branch_payload(self.organization))
        self.assertIn(
            response.status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )
        self.assertFalse(Branch.objects.filter(code='NB').exists())

    def test_can_access_all_branches_alone_is_not_administration(self):
        member = create_user(email='allb@example.com', username='allb')
        create_membership(
            member, self.organization, is_admin=False, can_access_all_branches=True
        )
        self._login(member)
        response = self.client.post(API_LIST_URL, make_branch_payload(self.organization))
        self.assertIn(
            response.status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )
        self.assertFalse(Branch.objects.filter(code='NB').exists())

    def test_non_member_cannot_create_branch(self):
        outsider = create_user(email='out@example.com', username='out')
        self._login(outsider)
        response = self.client.post(API_LIST_URL, make_branch_payload(self.organization))
        self.assertIn(
            response.status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )

    def test_cross_tenant_manager_assignment_rejected(self):
        self._login(self.user)
        outsider = create_user(email='boss@example.com', username='boss')
        response = self.client.post(
            API_LIST_URL,
            make_branch_payload(self.organization, manager_id=str(outsider.pk)),
        )
        self.assertIn(
            response.status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )
        branch = Branch.objects.filter(code='NB').first()
        self.assertTrue(branch is None or branch.manager is None)

    def test_same_tenant_manager_assignment_accepted(self):
        self._login(self.user)
        manager = create_user(
            email='mgr@example.com', username='mgr',
            organization=self.organization,
        )
        response = self.client.post(
            API_LIST_URL,
            make_branch_payload(self.organization, manager_id=str(manager.pk)),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        branch = Branch.objects.get(code='NB')
        self.assertEqual(branch.manager, manager)

    def test_update_cannot_move_branch_between_organizations(self):
        self._login(self.user)
        response = self.client.put(
            f'{API_LIST_URL}{self.branch.pk}/',
            {
                'name': 'Renamed',
                'organization_id': str(self.other_organization.pk),
            },
        )
        self.branch.refresh_from_db()
        self.assertEqual(self.branch.organization, self.organization)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.branch.name, 'Renamed')

    def test_branch_scoped_member_cannot_update_or_delete(self):
        member = create_user(email='bscoped@example.com', username='bscoped')
        create_membership(member, self.organization, is_admin=False)
        create_branch_access(member, self.branch)
        self._login(member)

        response = self.client.put(
            f'{API_LIST_URL}{self.branch.pk}/', {'name': 'Hijacked'}
        )
        self.assertIn(
            response.status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )
        self.branch.refresh_from_db()
        self.assertNotEqual(self.branch.name, 'Hijacked')

        response = self.client.delete(f'{API_LIST_URL}{self.branch.pk}/')
        self.assertIn(
            response.status_code,
            (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND),
        )
        self.branch.refresh_from_db()
        self.assertTrue(self.branch.is_active)

    def test_admin_can_update_and_delete(self):
        self._login(self.user)
        response = self.client.put(
            f'{API_LIST_URL}{self.branch.pk}/', {'name': 'Updated'}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.delete(f'{API_LIST_URL}{self.branch.pk}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.branch.refresh_from_db()
        self.assertFalse(self.branch.is_active)

    def test_branch_administration_is_audited(self):
        self._login(self.user)
        self.client.post(API_LIST_URL, make_branch_payload(self.organization))
        branch = Branch.objects.get(code='NB')
        logs = AuditLog.objects.filter(
            entity_type='Branch', entity_id=str(branch.pk)
        )
        self.assertTrue(logs.exists())


class BranchAdminHTMLTest(TenantTestCaseMixin, TestCase):
    """HTML views enforce the same branch-administration capability."""

    def setUp(self):
        self.member = create_user(email='member@example.com', username='member')
        create_membership(self.member, self.organization, is_admin=False)
        create_branch_access(self.member, self.branch)

    def test_ordinary_member_cannot_open_create_form(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse('branch_create'))
        self.assertIn(response.status_code, (302, 403))

    def test_ordinary_member_cannot_post_create_form(self):
        self.client.force_login(self.member)
        response = self.client.post(
            reverse('branch_create'),
            {'organization': str(self.organization.pk), 'code': 'HNJ', 'name': 'Hijack'},
        )
        self.assertIn(response.status_code, (302, 403))
        self.assertFalse(Branch.objects.filter(code='HNJ').exists())

    def test_admin_can_open_create_form(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('branch_create'))
        self.assertEqual(response.status_code, 200)

    def test_ordinary_member_cannot_delete_branch(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse('branch_delete', args=[self.branch.pk]))
        self.assertIn(response.status_code, (302, 403))
        self.branch.refresh_from_db()
        self.assertTrue(self.branch.is_active)


class BranchServicePolicyTest(TestCase):
    """The service enforces the policy without a view or API in front."""

    def setUp(self):
        self.factory = RequestFactory()
        self.admin = create_user(email='admin@example.com', username='admin')
        self.organization = create_org()
        self.membership = create_membership(self.admin, self.organization, is_admin=True)

    def test_service_denies_ordinary_member(self):
        from apps.core.tests.utils import create_organization
        member = create_user(email='svc-m@example.com', username='svc-m')
        create_membership(member, self.organization, is_admin=False)
        request = self.factory.post('/')
        request.user = member
        request.organization = self.organization
        service = BranchService(request)
        with self.assertRaises(Exception):
            service.create_branch({'code': 'SV', 'name': 'Svc Branch'})
        self.assertFalse(Branch.objects.filter(code='SV').exists())

    def test_service_allows_admin(self):
        request = self.factory.post('/')
        request.user = self.admin
        request.organization = self.organization
        service = BranchService(request)
        result = service.create_branch({'code': 'SV', 'name': 'Svc Branch'})
        self.assertIsNotNone(result)
        self.assertTrue(Branch.objects.filter(code='SV').exists())


def create_org():
    from apps.core.tests.utils import create_organization
    return create_organization()
