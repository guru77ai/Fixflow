"""
Membership and branch-grant lifecycle regression tests (Phase 10).

Every module must use the shared tenant policy: a deactivated membership,
revoked branch grant, or suspended organization denies access immediately;
reactivation restores exactly the granted access.
"""
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.backups.selectors import BackupSelector
from apps.barcode.selectors import BarcodeSelector
from apps.branches.selectors import BranchSelector
from apps.core.tests.utils import (
    TenantTestCaseMixin,
    create_branch,
    create_branch_access,
    create_membership,
    create_user,
    create_organization,
)


def _request_for(user, organization=None, branch=None):
    from django.test import RequestFactory
    request = RequestFactory().get('/')
    request.user = user
    request.organization = organization
    request.branch = branch
    return request


class MembershipLifecycleTest(TenantTestCaseMixin, APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.member = create_user(email='member2@example.com', username='member2')
        create_membership(self.member, self.organization, is_admin=False)
        create_branch_access(self.member, self.branch)

    def _deactivate_membership(self):
        membership = self.member.memberships.get(organization=self.organization)
        membership.is_active = False
        membership.save()

    def test_deactivated_membership_denied_everywhere(self):
        request = _request_for(self.member, self.organization, self.branch)
        self.assertTrue(
            BarcodeSelector(request).has_organization_access(self.organization)
        )

        self._deactivate_membership()
        self.assertFalse(
            BarcodeSelector(request).has_organization_access(self.organization)
        )
        self.assertEqual(BackupSelector(request).get_backups(), [])
        self.assertEqual(
            BranchSelector(request).get_branches(organization=self.organization),
            [],
        )

    def test_suspended_organization_denies_access(self):
        request = _request_for(self.member, self.organization, self.branch)
        self.assertTrue(
            BarcodeSelector(request).has_organization_access(self.organization)
        )
        self.organization.is_active = False
        self.organization.save()
        self.assertFalse(
            BarcodeSelector(request).has_organization_access(self.organization)
        )

    def test_reactivation_restores_only_granted_access(self):
        self._deactivate_membership()
        self._reactivate_membership()
        request = _request_for(self.member, self.organization, self.branch)
        self.assertTrue(
            BarcodeSelector(request).has_organization_access(self.organization)
        )
        # Only branches with an active grant are visible again.
        other_branch = create_branch(self.organization, name='Other B', code='OBR2')
        visible = BranchSelector(request).get_branches(organization=self.organization)
        visible_ids = {b['id'] for b in visible}
        self.assertIn(str(self.branch.pk), visible_ids)
        self.assertNotIn(str(other_branch.pk), visible_ids)

    def _reactivate_membership(self):
        membership = self.member.memberships.get(organization=self.organization)
        membership.is_active = True
        membership.save()

    def test_revoked_branch_grant_hides_branch(self):
        request = _request_for(self.member, self.organization, self.branch)
        visible = BranchSelector(request).get_branches(organization=self.organization)
        self.assertEqual(len(visible), 1)

        grant = self.member.branch_access.get(branch=self.branch)
        grant.can_access = False
        grant.save()
        self.assertEqual(
            BranchSelector(request).get_branches(organization=self.organization),
            [],
        )

    def test_inactive_membership_cannot_use_tenant_api(self):
        self.client.force_authenticate(user=self.member)
        self.assertEqual(
            self.client.get('/api/v1/branches/').status_code,
            status.HTTP_200_OK,
        )
        self._deactivate_membership()
        self.assertEqual(
            self.client.get('/api/v1/branches/').status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_owner_deletion_requires_active_membership(self):
        owner = create_user(email='owner2@example.com', username='owner2')
        create_membership(owner, self.organization, is_owner=True)
        from apps.organizations.services import OrganizationService
        service = OrganizationService(_request_for(owner, self.organization))
        self.assertTrue(service.delete_organization(self.organization.pk))

        suspended_org = create_organization(name='Suspended Org', code='SUSP')
        owner2 = create_user(email='owner3@example.com', username='owner3')
        create_membership(owner2, suspended_org, is_owner=True)
        membership = owner2.memberships.get(organization=suspended_org)
        membership.is_active = False
        membership.save()
        service2 = OrganizationService(_request_for(owner2, suspended_org))
        self.assertFalse(service2.delete_organization(suspended_org.pk))
