"""
Regression tests for the logout flow: POST-only enforcement and session
clearing (F-25 in REMEDIATION_LEDGER.md).
"""
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User


class LogoutViewTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email='out@example.com',
            username='out',
            password='S3cure-Pass!',
        )
        self.logout_url = reverse('accounts:logout')
        self.login_url = reverse('accounts:login')

    def test_post_logs_out_and_redirects_to_login(self):
        self.client.login(username='out', password='S3cure-Pass!')
        response = self.client.post(self.logout_url)
        self.assertRedirects(response, self.login_url)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_get_returns_405(self):
        self.client.login(username='out', password='S3cure-Pass!')
        response = self.client.get(self.logout_url)
        self.assertEqual(response.status_code, 405)

    def test_post_when_anonymous_redirects_to_login(self):
        response = self.client.post(self.logout_url)
        self.assertRedirects(response, self.login_url)
