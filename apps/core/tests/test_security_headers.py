"""
Tests for security headers (CSP) applied by SecurityHeadersMiddleware.
"""
from django.test import TestCase
from django.urls import reverse


class SecurityHeadersTests(TestCase):
    def test_csp_header_on_response(self):
        response = self.client.get(reverse('health'))
        csp = response.headers.get('Content-Security-Policy')
        self.assertIsNotNone(csp)
        self.assertIn("default-src 'self'", csp)
        self.assertIn("frame-ancestors 'self'", csp)
        self.assertIn("base-uri 'self'", csp)
        self.assertIn("form-action 'self'", csp)

    def test_csp_restricts_script_sources_to_pinned_cdns(self):
        response = self.client.get(reverse('health'))
        csp = response.headers.get('Content-Security-Policy')
        self.assertIn("script-src 'self' 'unsafe-inline'", csp)
        for host in (
            'https://cdn.jsdelivr.net',
            'https://code.jquery.com',
            'https://unpkg.com',
            'https://cdn.datatables.net',
        ):
            self.assertIn(host, csp)

    def test_csp_script_sources_are_an_allowlist(self):
        response = self.client.get(reverse('health'))
        csp = response.headers.get('Content-Security-Policy')
        script_src = next(
            part for part in csp.split(';') if part.strip().startswith('script-src')
        ).strip()
        self.assertEqual(
            script_src,
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net "
            "https://code.jquery.com https://unpkg.com https://cdn.datatables.net",
        )
