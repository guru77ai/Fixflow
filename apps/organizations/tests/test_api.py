"""
Tests for organization access control (IDOR and privilege escalation).
"""
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import TenantTestCaseMixin, create_membership
from apps.organizations.models import Organization
from apps.organizations.selectors import OrganizationSelector
from apps.organizations.services import OrganizationService

User = get_user_model()


class OrganizationAPIIDORTest(TenantTestCaseMixin, APITestCase):
    """Cross-tenant access to organization settings must be denied."""

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_non_member_cannot_read_organization(self):
        response = self.client.get(
            reverse('organizations-api:api_detail', args=[self.other_organization.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_non_member_cannot_update_organization(self):
        response = self.client.patch(
            reverse('organizations-api:api_detail', args=[self.other_organization.pk]),
            {'name': 'Hacked'},
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.other_organization.refresh_from_db()
        self.assertNotEqual(self.other_organization.name, 'Hacked')

    def test_non_member_cannot_delete_organization(self):
        response = self.client.delete(
            reverse('organizations-api:api_detail', args=[self.other_organization.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.other_organization.refresh_from_db()
        self.assertTrue(self.other_organization.is_active)

    def test_list_is_scoped_to_active_memberships(self):
        response = self.client.get(reverse('organizations-api:api_list'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        items = data['results'] if isinstance(data, dict) else data
        ids = [str(item.get('id')) for item in items]
        self.assertIn(str(self.organization.pk), ids)
        self.assertNotIn(str(self.other_organization.pk), ids)


class OrganizationMemberPrivilegeTest(TenantTestCaseMixin, APITestCase):
    """Ordinary members must not modify organization settings."""

    def _ordinary_member_client(self):
        member = User.objects.create_user(
            email='member@example.com', username='member',
            password='testpass123!',
        )
        create_membership(member, self.organization, is_admin=False)
        client = APIClient()
        client.force_authenticate(user=member)
        return client

    def test_ordinary_member_cannot_update_own_organization(self):
        client = self._ordinary_member_client()
        response = client.patch(
            reverse('organizations-api:api_detail', args=[self.organization.pk]),
            {'invoice_prefix': 'HACK'},
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.organization.refresh_from_db()
        self.assertNotEqual(self.organization.invoice_prefix, 'HACK')

    def test_ordinary_member_cannot_deactivate_own_organization(self):
        client = self._ordinary_member_client()
        response = client.patch(
            reverse('organizations-api:api_detail', args=[self.organization.pk]),
            {'is_active': False},
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.organization.refresh_from_db()
        self.assertTrue(self.organization.is_active)

    def test_admin_member_can_update_own_organization(self):
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.patch(
            reverse('organizations-api:api_detail', args=[self.organization.pk]),
            {'name': 'Renamed Org'},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.organization.refresh_from_db()
        self.assertEqual(self.organization.name, 'Renamed Org')


class InactiveMembershipTest(TenantTestCaseMixin, APITestCase):
    """Inactive memberships must not grant organization access."""

    def _request(self, user):
        request = RequestFactory().get('/test/')
        request.user = user
        return request

    def test_inactive_member_loses_read_access(self):
        self.membership.is_active = False
        self.membership.save()
        selector = OrganizationSelector(self._request(self.user))
        self.assertFalse(
            selector.has_organization_access(self.organization)
        )

    def test_inactive_member_cannot_update(self):
        self.membership.is_active = False
        self.membership.save()
        service = OrganizationService(self._request(self.user))
        result = service.update_organization(
            self.organization.pk, {'name': 'Nope'}
        )
        self.assertIsNone(result)
        self.organization.refresh_from_db()
        self.assertNotEqual(self.organization.name, 'Nope')


class OrganizationHTMLAccessTest(TenantTestCaseMixin, TestCase):

    def _view_request(self, user, method='get'):
        factory = RequestFactory()
        request = getattr(factory, method)('/test/')
        request.user = user
        request._dont_enforce_csrf_checks = True
        request.session = {}
        from django.contrib.messages.storage.fallback import FallbackStorage
        setattr(request, 'session', 'session')
        messages_storage = FallbackStorage(request)
        setattr(request, '_messages', messages_storage)
        return request

    def test_non_member_cannot_view_organization_detail(self):
        from django.core.exceptions import PermissionDenied
        from apps.organizations import views
        request = self._view_request(self.user)
        with self.assertRaises(PermissionDenied):
            views.organization_detail_view(request, pk=self.other_organization.pk)

    def test_non_member_cannot_edit_organization(self):
        from django.core.exceptions import PermissionDenied
        from apps.organizations import views
        request = self._view_request(self.user)
        with self.assertRaises(PermissionDenied):
            views.organization_edit_view(request, pk=self.other_organization.pk)

    def test_ordinary_member_cannot_edit_organization(self):
        from django.core.exceptions import PermissionDenied
        from apps.organizations import views
        member = User.objects.create_user(
            email='member2@example.com', username='member2',
            password='testpass123!',
        )
        create_membership(member, self.organization, is_admin=False)
        request = self._view_request(member)
        with self.assertRaises(PermissionDenied):
            views.organization_edit_view(request, pk=self.organization.pk)

    def test_admin_member_can_view_organization_detail(self):
        from apps.organizations import views
        request = self._view_request(self.user)
        response = views.organization_detail_view(request, pk=self.organization.pk)
        self.assertEqual(response.status_code, 200)
