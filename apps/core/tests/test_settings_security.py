"""
Regression tests for security-sensitive settings: secret handling, JWT
signing key separation, and security headers.
"""
import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

INSECURE_FALLBACK_SECRET = (
    'django-insecure-change-this-in-production-to-a-strong-secret-key'
)


class SecretKeySettingsTests(TestCase):
    def test_secret_key_is_not_the_hardcoded_fallback(self):
        self.assertNotEqual(settings.SECRET_KEY, INSECURE_FALLBACK_SECRET)
        source = (
            Path(settings.BASE_DIR) / 'config' / 'settings' / 'base.py'
        ).read_text()
        self.assertNotIn(INSECURE_FALLBACK_SECRET, source)

    def test_production_fails_closed_without_secret_key(self):
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in ('DJANGO_SECRET_KEY', 'DJANGO_JWT_SIGNING_KEY')
        }
        result = subprocess.run(
            [sys.executable, '-c', 'import config.settings.production'],
            capture_output=True,
            text=True,
            cwd=str(settings.BASE_DIR),
            env=env,
            timeout=60,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('DJANGO_SECRET_KEY', result.stderr)

    def test_production_fails_closed_without_jwt_signing_key(self):
        env = {
            key: value
            for key, value in os.environ.items()
            if key != 'DJANGO_JWT_SIGNING_KEY'
        }
        env['DJANGO_SECRET_KEY'] = 'a' * 50
        result = subprocess.run(
            [sys.executable, '-c', 'import config.settings.production'],
            capture_output=True,
            text=True,
            cwd=str(settings.BASE_DIR),
            env=env,
            timeout=60,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('DJANGO_JWT_SIGNING_KEY', result.stderr)

    def test_production_fails_closed_without_redis_url(self):
        env = {
            key: value
            for key, value in os.environ.items()
            if key != 'REDIS_URL'
        }
        env.update({
            'DJANGO_SECRET_KEY': 'a' * 50,
            'DJANGO_JWT_SIGNING_KEY': 'b' * 50,
            'DATABASE_PASSWORD': 'stub',
            'DJANGO_ALLOWED_HOSTS': 'example.com',
            'CORS_ALLOWED_ORIGINS': 'https://app.example.com',
        })
        result = subprocess.run(
            [sys.executable, '-c', 'import config.settings.production'],
            capture_output=True,
            text=True,
            cwd=str(settings.BASE_DIR),
            env=env,
            timeout=60,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('REDIS_URL', result.stderr)

    def test_production_cache_backend_is_shared_not_local_memory(self):
        env = dict(os.environ)
        env.update({
            'DJANGO_SECRET_KEY': 'a' * 50,
            'DJANGO_JWT_SIGNING_KEY': 'b' * 50,
            'DATABASE_PASSWORD': 'stub',
            'DJANGO_ALLOWED_HOSTS': 'example.com',
            'CORS_ALLOWED_ORIGINS': 'https://app.example.com',
            'REDIS_URL': 'redis://localhost:6379/0',
        })
        result = subprocess.run(
            [
                sys.executable, '-c',
                'import config.settings.production as s; '
                'print(s.CACHES["default"]["BACKEND"])',
            ],
            capture_output=True,
            text=True,
            cwd=str(settings.BASE_DIR),
            env=env,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(
            result.stdout.strip(),
            'django.core.cache.backends.locmem.LocMemCache',
        )
        self.assertEqual(result.stdout.strip(), 'django_redis.cache.RedisCache')


class JwtSigningKeySettingsTests(TestCase):
    def test_jwt_signing_key_is_dedicated_setting(self):
        self.assertEqual(settings.SIMPLE_JWT['SIGNING_KEY'], settings.JWT_SIGNING_KEY)


class SecurityHeaderSettingsTests(TestCase):
    def test_referrer_policy_setting_is_valid(self):
        self.assertEqual(settings.SECURE_REFERRER_POLICY, 'same-origin')
        self.assertFalse(hasattr(settings, 'REFERRER_POLICY'))

    def test_obsolete_xss_filter_setting_removed(self):
        self.assertFalse(hasattr(settings, 'SECURE_BROWSER_XSS_FILTER'))

    def test_referrer_policy_header_emitted(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertIn(response.status_code, (200, 302))
        self.assertEqual(response.headers.get('Referrer-Policy'), 'same-origin')

    def test_nosniff_header_emitted(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertIn(response.status_code, (200, 302))
        self.assertEqual(response.headers.get('X-Content-Type-Options'), 'nosniff')
