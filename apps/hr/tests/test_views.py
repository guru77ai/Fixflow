"""
Tests for HR frontend views.
"""
from django.test import TestCase
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin


class HRViewsTestCase(TenantTestCaseMixin, TestCase):

    def setUp(self):
        self.login()


class AnonymousAccessTest(HRViewsTestCase):

    def test_dashboard_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('hr:dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)


class HRDashboardTest(HRViewsTestCase):

    def test_dashboard_renders(self):
        response = self.client.get(reverse('hr:dashboard'))
        self.assertEqual(response.status_code, 200)
