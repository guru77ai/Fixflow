"""
UI-migration pilot tests: Fomantic-UI dashboard shell.
"""

from django.test import TestCase
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin


class DashboardPilotTest(TenantTestCaseMixin, TestCase):

    def setUp(self):
        self.login()

    def test_pilot_dashboard_renders_fomantic_shell(self):
        response = self.client.get(reverse("dashboard") + "?ui=fomantic")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "css/fixflow/tokens.css")
        self.assertContains(response, "fomantic/semantic.min.css")
        self.assertContains(response, "ff-sidebar")
        self.assertContains(response, "data-theme")

    def test_pilot_dashboard_omits_bootstrap(self):
        response = self.client.get(reverse("dashboard") + "?ui=fomantic")
        self.assertNotContains(response, "bootstrap@5")
        self.assertNotContains(response, "data-bs-theme")

    def test_pilot_dashboard_transfers_chart_data_safely(self):
        response = self.client.get(reverse("dashboard") + "?ui=fomantic")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ff-sales-data")
        self.assertContains(response, "ff-repairs-data")

    def test_default_dashboard_still_uses_bootstrap_template(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "fomantic/semantic.min.css")

    def test_dashboard_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("dashboard") + "?ui=fomantic")
        self.assertEqual(response.status_code, 302)
