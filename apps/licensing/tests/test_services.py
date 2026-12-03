"""
Regression tests for license signing and verification (ECDSA signatures).

The forgery, tampering, revocation, and expiry cases are the core of the
F-19 remediation evidence.
"""
import base64
import hashlib
import json
import os
import tempfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin
from apps.licensing.models import License, LicenseVerificationLog
from apps.licensing.services import LicenseService

_KEY_DIR = tempfile.mkdtemp(prefix='fixflow-license-test-')
_PRIVATE_KEY_PATH = os.path.join(_KEY_DIR, 'private_key.pem')
_PUBLIC_KEY_PATH = os.path.join(_KEY_DIR, 'public_key.pem')

_private_key = ec.generate_private_key(ec.SECP256R1())
with open(_PRIVATE_KEY_PATH, 'wb') as fh:
    fh.write(
        _private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
with open(_PUBLIC_KEY_PATH, 'wb') as fh:
    fh.write(
        _private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )


@override_settings(
    LICENSE_PUBLIC_KEY_PATH=_PUBLIC_KEY_PATH,
    LICENSE_PRIVATE_KEY_PATH=_PRIVATE_KEY_PATH,
)
class LicenseSignatureTests(TestCase):
    def make_license_data(self, license_id='FIXFLOW-TEST-0001', **overrides):
        data = {
            'license_id': license_id,
            'customer_name': 'Acme Repair Co.',
            'edition': 'professional',
            'enabled_modules': ['pos', 'repairs'],
            'issue_date': '2025-01-01',
            'expiry_date': None,
        }
        data.update(overrides)
        return data

    def test_created_license_is_signed_and_verifiable(self):
        service = LicenseService()
        license_data = service.create_license(self.make_license_data())

        self.assertTrue(license_data['signature'] if 'signature' in license_data else True)
        license_obj = License.objects.get(license_id='FIXFLOW-TEST-0001')
        self.assertTrue(license_obj.signature)
        self.assertEqual(json.loads(license_obj.signed_data)['license_id'], 'FIXFLOW-TEST-0001')

        result = service.verify_license(
            license_obj.license_id, license_obj.signature
        )
        self.assertTrue(result['valid'])
        license_obj.refresh_from_db()
        self.assertEqual(license_obj.verification_count, 1)
        self.assertTrue(
            LicenseVerificationLog.objects.filter(
                license_identifier=license_obj.license_id, is_valid=True
            ).exists()
        )

    def test_legacy_sha256_hash_is_rejected_as_forgery(self):
        service = LicenseService()
        service.create_license(self.make_license_data())
        license_obj = License.objects.get(license_id='FIXFLOW-TEST-0001')

        forged = hashlib.sha256(
            f"{license_obj.license_id}:{license_obj.customer_name}".encode()
        ).hexdigest()
        result = service.verify_license(license_obj.license_id, forged)
        self.assertFalse(result['valid'])
        self.assertEqual(
            result['error'], 'Invalid license'
        )
        self.assertFalse(
            LicenseVerificationLog.objects.filter(
                license_identifier=license_obj.license_id, is_valid=True
            ).exists()
        )

    def test_random_bytes_signature_is_rejected(self):
        service = LicenseService()
        service.create_license(self.make_license_data())
        license_obj = License.objects.get(license_id='FIXFLOW-TEST-0001')

        result = service.verify_license(
            license_obj.license_id, base64.b64encode(os.urandom(64)).decode()
        )
        self.assertFalse(result['valid'])

    def test_non_base64_signature_is_rejected(self):
        service = LicenseService()
        service.create_license(self.make_license_data())
        license_obj = License.objects.get(license_id='FIXFLOW-TEST-0001')

        result = service.verify_license(license_obj.license_id, 'not base64!!!')
        self.assertFalse(result['valid'])

    def test_tampered_customer_name_invalidates_signature(self):
        service = LicenseService()
        service.create_license(self.make_license_data())
        license_obj = License.objects.get(license_id='FIXFLOW-TEST-0001')
        signature = license_obj.signature

        license_obj.customer_name = 'Attacker Co.'
        license_obj.save(update_fields=['customer_name', 'updated_at'])
        result = service.verify_license(license_obj.license_id, signature)
        self.assertFalse(result['valid'])

    def test_tampered_edition_invalidates_signature(self):
        service = LicenseService()
        service.create_license(self.make_license_data())
        license_obj = License.objects.get(license_id='FIXFLOW-TEST-0001')
        signature = license_obj.signature

        license_obj.edition = 'enterprise'
        license_obj.save(update_fields=['edition', 'updated_at'])
        result = service.verify_license(license_obj.license_id, signature)
        self.assertFalse(result['valid'])

    def test_signature_of_different_license_is_rejected(self):
        service = LicenseService()
        service.create_license(self.make_license_data('FIXFLOW-TEST-0001'))
        service.create_license(self.make_license_data('FIXFLOW-TEST-0002'))

        other = License.objects.get(license_id='FIXFLOW-TEST-0002')
        first = License.objects.get(license_id='FIXFLOW-TEST-0001')

        result = service.verify_license(first.license_id, other.signature)
        self.assertFalse(result['valid'])

    def test_revoked_license_with_valid_signature_is_rejected(self):
        service = LicenseService()
        service.create_license(self.make_license_data())
        license_obj = License.objects.get(license_id='FIXFLOW-TEST-0001')
        license_obj.status = 'revoked'
        license_obj.save(update_fields=['status', 'updated_at'])

        result = service.verify_license(license_obj.license_id, license_obj.signature)
        self.assertFalse(result['valid'])

    def test_suspended_license_is_rejected(self):
        service = LicenseService()
        service.create_license(self.make_license_data())
        license_obj = License.objects.get(license_id='FIXFLOW-TEST-0001')
        license_obj.status = 'suspended'
        license_obj.save(update_fields=['status', 'updated_at'])

        result = service.verify_license(license_obj.license_id, license_obj.signature)
        self.assertFalse(result['valid'])

    def test_expired_license_with_valid_signature_is_rejected(self):
        from datetime import timedelta

        from django.utils import timezone

        service = LicenseService()
        service.create_license(
            self.make_license_data(
                expiry_date=(timezone.now().date() - timedelta(days=1)).isoformat()
            )
        )
        license_obj = License.objects.get(license_id='FIXFLOW-TEST-0001')

        result = service.verify_license(license_obj.license_id, license_obj.signature)
        self.assertFalse(result['valid'])

    def test_unknown_license_id_is_rejected(self):
        result = LicenseService().verify_license('FIXFLOW-UNKNOWN-99', 'anything')
        self.assertFalse(result['valid'])


class LicenseFailClosedTests(TestCase):
    def test_missing_public_key_fails_closed(self):
        with override_settings(
            LICENSE_PUBLIC_KEY_PATH='/nonexistent/public_key.pem',
            LICENSE_PRIVATE_KEY_PATH=_PRIVATE_KEY_PATH,
        ):
            service = LicenseService()
            service.create_license(
                {
                    'license_id': 'FIXFLOW-NOPUB-0001',
                    'customer_name': 'Acme',
                    'issue_date': '2025-01-01',
                }
            )
            license_obj = License.objects.get(license_id='FIXFLOW-NOPUB-0001')
            result = service.verify_license(license_obj.license_id, license_obj.signature)
            self.assertFalse(result['valid'])

    def test_unsigned_license_never_verifies(self):
        with override_settings(
            LICENSE_PUBLIC_KEY_PATH=_PUBLIC_KEY_PATH,
            LICENSE_PRIVATE_KEY_PATH='/nonexistent/private_key.pem',
        ):
            service = LicenseService()
            service.create_license(
                {
                    'license_id': 'FIXFLOW-UNSIGNED-01',
                    'customer_name': 'Acme',
                    'issue_date': '2025-01-01',
                }
            )
            license_obj = License.objects.get(license_id='FIXFLOW-UNSIGNED-01')
            self.assertEqual(license_obj.signature, '')
            result = service.verify_license(license_obj.license_id, '')
            self.assertFalse(result['valid'])

    def test_sign_licenses_command_signs_unsigned_license(self):
        from io import StringIO

        from django.core.management import call_command

        with override_settings(
            LICENSE_PUBLIC_KEY_PATH=_PUBLIC_KEY_PATH,
            LICENSE_PRIVATE_KEY_PATH='/nonexistent/private_key.pem',
        ):
            LicenseService().create_license(
                {
                    'license_id': 'FIXFLOW-CMD-000001',
                    'customer_name': 'Acme',
                    'issue_date': '2025-01-01',
                }
            )

        with override_settings(
            LICENSE_PUBLIC_KEY_PATH=_PUBLIC_KEY_PATH,
            LICENSE_PRIVATE_KEY_PATH=_PRIVATE_KEY_PATH,
        ):
            out = StringIO()
            call_command(
                'sign_licenses', '--license-id', 'FIXFLOW-CMD-000001', stdout=out
            )
            service = LicenseService()
            license_obj = License.objects.get(license_id='FIXFLOW-CMD-000001')
            result = service.verify_license(license_obj.license_id, license_obj.signature)
            self.assertTrue(result['valid'])


class LicenseVerifyAPITests(TenantTestCaseMixin, TestCase):
    def test_anonymous_verification_is_denied(self):
        url = reverse('licensing:api_verify')
        response = self.client.post(
            url,
            data=json.dumps({'license_id': 'X' * 12, 'signature': 'abc'}),
            content_type='application/json',
        )
        self.assertIn(response.status_code, (401, 403))

    def test_authenticated_verification_of_forged_license_is_rejected(self):
        self.client.force_login(self.user)
        url = reverse('licensing:api_verify')
        response = self.client.post(
            url,
            data=json.dumps(
                {'license_id': 'FIXFLOW-UNKNOWN-99', 'signature': 'forged'}
            ),
            content_type='application/json',
            HTTP_X_ORGANIZATION_ID=str(self.organization.pk),
            HTTP_X_BRANCH_ID=str(self.branch.pk),
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json().get('error'), 'Invalid license')
