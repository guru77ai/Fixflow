"""
Regression tests for rate limiting of authentication-sensitive endpoints.
"""
import time
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.core.tests.utils import create_user


class RateLimiterTests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_get_rate_parses_supported_periods(self):
        from apps.core.throttling import get_rate

        with override_settings(RATELIMIT_RATES={'a': '5/min', 'b': '10/hour', 'bad': 'x/min'}):
            self.assertEqual(get_rate('a'), (5, 60))
            self.assertEqual(get_rate('b'), (10, 3600))
            self.assertIsNone(get_rate('bad'))
            self.assertIsNone(get_rate('missing'))


class LoginRateLimitTests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def login_post(self, username='attacker'):
        return self.client.post(
            reverse('accounts:login'),
            {'username': username, 'password': 'wrong-password'},
        )

    def test_login_blocked_after_user_scope_limit(self):
        from apps.core import throttling

        with override_settings(RATELIMIT_RATES={'login_user': '2/min', 'login_ip': '100/min'}):
            with mock.patch.object(throttling.time, 'time', return_value=1_000_000):
                self.assertEqual(self.login_post().status_code, 200)
                self.assertEqual(self.login_post().status_code, 200)
                response = self.login_post()
                self.assertEqual(response.status_code, 429)

    def test_rotating_usernames_not_blocked_by_user_scope(self):
        with override_settings(RATELIMIT_RATES={'login_user': '1/min', 'login_ip': '100/min'}):
            for i in range(3):
                self.assertEqual(self.login_post(username=f'user{i}').status_code, 200)

    def test_per_ip_scope_blocks_username_rotation(self):
        from apps.core import throttling

        with override_settings(RATELIMIT_RATES={'login_user': '100/min', 'login_ip': '2/min'}):
            with mock.patch.object(throttling.time, 'time', return_value=1_000_000):
                self.assertEqual(self.login_post('u1').status_code, 200)
                self.assertEqual(self.login_post('u2').status_code, 200)
                self.assertEqual(self.login_post('u3').status_code, 429)

    def test_counter_resets_in_next_window(self):
        from apps.core import throttling

        with override_settings(RATELIMIT_RATES={'login_user': '1/min', 'login_ip': '100/min'}):
            self.assertEqual(self.login_post().status_code, 200)
            self.assertEqual(self.login_post().status_code, 429)
            future = int(time.time()) + 61
            with mock.patch.object(throttling.time, 'time', return_value=future):
                self.assertEqual(self.login_post().status_code, 200)


class TokenRateLimitTests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_token_obtain_throttled_after_limit(self):
        from apps.core import throttling

        with override_settings(RATELIMIT_RATES={'token': '2/min'}):
            with mock.patch.object(throttling.time, 'time', return_value=2_000_000):
                url = reverse('token_obtain_pair')
                for _ in range(2):
                    response = self.client.post(
                        url, {'email': 'nobody@example.com', 'password': 'wrong'})
                    self.assertEqual(response.status_code, 401)
                response = self.client.post(
                    url, {'email': 'nobody@example.com', 'password': 'wrong'})
                self.assertEqual(response.status_code, 429)
                self.assertIn('Retry-After', response.headers)

    def test_valid_token_obtain_within_limit(self):
        create_user(email='admin@example.com', username='admin', password='testpass123!')
        with override_settings(RATELIMIT_RATES={'token': '5/min'}):
            response = self.client.post(
                reverse('token_obtain_pair'),
                {'email': 'admin@example.com', 'password': 'testpass123!'},
            )
            self.assertEqual(response.status_code, 200)
            self.assertIn('access', response.json())

    def test_token_refresh_throttled(self):
        from apps.core import throttling

        with override_settings(RATELIMIT_RATES={'token_refresh': '1/min'}):
            with mock.patch.object(throttling.time, 'time', return_value=3_000_000):
                url = reverse('token_refresh')
                post_invalid = {'refresh': 'invalid'}
                self.assertEqual(self.client.post(
                    url, post_invalid, content_type='application/json').status_code, 401)
                self.assertEqual(self.client.post(
                    url, post_invalid, content_type='application/json').status_code, 429)
