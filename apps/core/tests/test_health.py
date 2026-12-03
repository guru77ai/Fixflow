"""
Tests for the /health/ readiness probe.

Verifies anonymous access, minimal response body, correct status on
database failure, and that no infrastructure details leak.
"""
from unittest import mock

from django.db import connection
from django.test import TestCase
from django.urls import reverse


class HealthViewTests(TestCase):
    def test_health_returns_ok_with_database(self):
        response = self.client.get(reverse('health'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})

    def test_health_is_anonymous_and_unauthenticated(self):
        response = self.client.get(reverse('health'))
        self.assertEqual(response.status_code, 200)

    def test_health_returns_503_when_database_unreachable(self):
        with mock.patch.object(
            connection, 'cursor', side_effect=RuntimeError('boom')
        ):
            response = self.client.get(reverse('health'))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'status': 'unavailable'})

    def test_health_failure_does_not_leak_error_details(self):
        with mock.patch.object(
            connection, 'cursor', side_effect=RuntimeError('boom')
        ):
            response = self.client.get(reverse('health'))
        body = response.content.decode()
        self.assertNotIn('boom', body)
        self.assertNotIn('Traceback', body)

    def test_health_ignores_invalid_tenant_headers(self):
        response = self.client.get(
            reverse('health'),
            HTTP_X_ORGANIZATION_ID='00000000-0000-0000-0000-000000000000',
            HTTP_X_BRANCH_ID='not-a-uuid',
        )
        self.assertEqual(response.status_code, 200)
