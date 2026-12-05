"""
Regression tests for the login flow: identity resolution by email or
username, and the temporary failed-login lockout window.
"""
from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.core.tests.utils import create_organization

UNTHROTTLED_RATES = {
    'login_user': '10000/min',
    'login_ip': '10000/min',
    'password_reset': '10/hour',
    'password_reset_confirm': '30/hour',
    'registration': '10/hour',
    'token': '30/min',
    'token_refresh': '60/min',
}


@override_settings(RATELIMIT_RATES=UNTHROTTLED_RATES)
class LoginAuthenticationTests(TestCase):
    """F: valid credentials must authenticate by email or by username."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='Admin@Example.com',
            username='Admin',
            password='S3cure-Pass!',
        )
        self.organization = create_organization()
        self.login_url = reverse('accounts:login')

    def test_login_with_email_succeeds(self):
        response = self.client.post(
            self.login_url,
            {'username': 'admin@example.com', 'password': 'S3cure-Pass!'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.client.session.get('_auth_user_id'))

    def test_login_with_email_is_case_insensitive(self):
        response = self.client.post(
            self.login_url,
            {'username': 'ADMIN@EXAMPLE.COM', 'password': 'S3cure-Pass!'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.client.session.get('_auth_user_id'))

    def test_login_with_username_succeeds(self):
        response = self.client.post(
            self.login_url,
            {'username': 'admin', 'password': 'S3cure-Pass!'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.client.session.get('_auth_user_id'))

    def test_login_with_username_is_case_insensitive(self):
        response = self.client.post(
            self.login_url,
            {'username': 'ADMIN', 'password': 'S3cure-Pass!'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.client.session.get('_auth_user_id'))

    def test_backend_authenticates_username_directly(self):
        self.assertTrue(
            self.client.login(username='admin', password='S3cure-Pass!')
        )

    def test_backend_authenticates_email_directly(self):
        self.assertTrue(
            self.client.login(username='admin@example.com', password='S3cure-Pass!')
        )

    def test_wrong_password_is_rejected(self):
        response = self.client.post(
            self.login_url,
            {'username': 'admin@example.com', 'password': 'wrong'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.client.session.get('_auth_user_id'))

    def test_unknown_identity_is_rejected(self):
        response = self.client.post(
            self.login_url,
            {'username': 'nobody@example.com', 'password': 'S3cure-Pass!'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.client.session.get('_auth_user_id'))


@override_settings(RATELIMIT_RATES=UNTHROTTLED_RATES)
class LoginLockoutTests(TestCase):
    """Failed attempts lock the account temporarily, not permanently."""

    def setUp(self):
        self.user = User.objects.create_user(
            email='locked@example.com',
            username='locked',
            password='S3cure-Pass!',
        )
        self.login_url = reverse('accounts:login')

    def _fail_five_times(self):
        for _ in range(5):
            self.client.post(
                self.login_url,
                {'username': 'locked@example.com', 'password': 'wrong'},
            )

    def test_five_failures_lock_correct_password(self):
        self._fail_five_times()
        response = self.client.post(
            self.login_url,
            {'username': 'locked@example.com', 'password': 'S3cure-Pass!'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.client.session.get('_auth_user_id'))

    def test_lockout_expires_after_window(self):
        self._fail_five_times()
        self.user.last_failed_login = (
            timezone.now() - User.LOCKOUT_DURATION - timedelta(minutes=1)
        )
        self.user.save(update_fields=['last_failed_login'])
        self.assertFalse(self.user.is_locked())

        response = self.client.post(
            self.login_url,
            {'username': 'locked@example.com', 'password': 'S3cure-Pass!'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.client.session.get('_auth_user_id'))

    def test_failed_attempts_reset_after_successful_login(self):
        self.user.increment_failed_login()
        self.client.post(
            self.login_url,
            {'username': 'locked@example.com', 'password': 'S3cure-Pass!'},
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.failed_login_attempts, 0)
