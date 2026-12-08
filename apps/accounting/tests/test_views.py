"""
Tests for Accounting frontend views.
"""
from django.test import TestCase
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin


class AccountingViewsTestCase(TenantTestCaseMixin, TestCase):

    def setUp(self):
        self.login()


class AnonymousAccessTest(AccountingViewsTestCase):

    def test_dashboard_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('accounting:dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)


class AccountingDashboardTest(AccountingViewsTestCase):

    def test_dashboard_renders(self):
        response = self.client.get(reverse('accounting:dashboard'))
        self.assertEqual(response.status_code, 200)
