"""
Regression tests for tenant-context resolution: platform operators must be
able to select and operate in any active organization, matching what the
organization/branch selection UIs already offer them, while non-members
remain rejected.
"""
from django.test import RequestFactory, TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.core import tenant
from apps.core.tests.utils import (
    create_branch,
    create_membership,
    create_organization,
)


class PlatformOperatorOrganizationSelectionTests(TestCase):

    def setUp(self):
        self.organization = create_organization(name='Acme', code='AC')
        self.operator = User.objects.create_user(
            email='root@example.com',
            username='root',
            password='S3cure-Pass!',
            is_staff=True,
            is_superuser=True,
        )
        self.select_url = reverse('organization_select')

    def test_operator_selects_organization_and_reaches_dashboard(self):
        self.client.login(username='root', password='S3cure-Pass!')
        response = self.client.post(
            self.select_url,
            {'organization_id': str(self.organization.id)},
            follow=True,
        )
        self.assertEqual(response.request['PATH_INFO'], reverse('dashboard'))
        self.assertEqual(
            response.context['current_organization'], self.organization,
        )

    def test_operator_resolution_accepts_selected_organization(self):
        self.client.force_login(self.operator)
        session = self.client.session
        session['organization_id'] = str(self.organization.id)
        session.save()
        request = RequestFactory().get('/')
        request.user = self.operator
        request.session = self.client.session
        organization, state = tenant.resolve_organization_detailed(request)
        self.assertEqual(organization, self.organization)
        self.assertEqual(state, 'ok')

    def test_operator_has_organization_access_without_membership(self):
        self.assertTrue(
            tenant.has_organization_access(self.operator, self.organization),
        )

    def test_operator_sees_all_accessible_branches(self):
        branch = create_branch(self.organization, name='HQ', code='HQ')
        self.assertIn(
            branch,
            tenant.get_accessible_branches(self.operator, self.organization),
        )


class NonMemberSelectionStillRejectedTests(TestCase):

    def setUp(self):
        self.organization = create_organization(name='Acme', code='AC')
        self.outsider = User.objects.create_user(
            email='out@example.com',
            username='out',
            password='S3cure-Pass!',
        )
        self.select_url = reverse('organization_select')

    def test_non_member_session_value_is_not_resolved(self):
        self.client.force_login(self.outsider)
        session = self.client.session
        session['organization_id'] = str(self.organization.id)
        session.save()
        request = RequestFactory().get('/')
        request.user = self.outsider
        request.session = self.client.session
        organization, state = tenant.resolve_organization_detailed(request)
        self.assertIsNone(organization)
        self.assertEqual(state, 'invalid')

    def test_non_member_has_no_organization_access(self):
        self.assertFalse(
            tenant.has_organization_access(self.outsider, self.organization),
        )


class MemberOrganizationSelectionTests(TestCase):

    def test_org_admin_selects_organization(self):
        organization = create_organization(name='Globex', code='GX')
        user = User.objects.create_user(
            email='admin@example.com',
            username='admin',
            password='S3cure-Pass!',
        )
        create_membership(user, organization, is_admin=True)
        self.client.login(username='admin', password='S3cure-Pass!')
        response = self.client.post(
            reverse('organization_select'),
            {'organization_id': str(organization.id)},
            follow=True,
        )
        self.assertEqual(response.request['PATH_INFO'], reverse('dashboard'))
        self.assertEqual(response.context['current_organization'], organization)
