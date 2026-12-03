"""
Services for the licensing application.

Licenses are signed offline with an ECDSA P-256 private key that is NOT part
of the application deployment. Only the public verification key ships with
the application (settings.LICENSE_PUBLIC_KEY_PATH). Signatures cover a
canonical JSON payload of the license claims (license id, customer, edition,
modules, dates, installation limits), so any modification of the claims
invalidates the signature.
"""
import base64
import json
import logging
from datetime import date
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

from .models import License, LicenseVerificationLog, Installation

logger = logging.getLogger('apps.security')

GENERIC_VERIFICATION_ERROR = 'Invalid license'


def _iso(value):
    if value is None:
        return None
    return value.isoformat() if hasattr(value, 'isoformat') else str(value)


def _parse_date(value):
    if value is None or hasattr(value, 'year'):
        return value
    return date.fromisoformat(value)


class LicenseService:
    """
    Service for license verification and management.
    """

    def __init__(self):
        self.public_key_path = settings.LICENSE_PUBLIC_KEY_PATH
        self.private_key_path = getattr(settings, 'LICENSE_PRIVATE_KEY_PATH', None)

    def get_license_payload(self, license_obj):
        """Return the canonical, signable representation of the license claims."""
        payload = {
            'license_id': license_obj.license_id,
            'customer_name': license_obj.customer_name,
            'edition': license_obj.edition,
            'enabled_modules': sorted(license_obj.enabled_modules or []),
            'issue_date': _iso(license_obj.issue_date),
            'expiry_date': _iso(license_obj.expiry_date),
            'max_installations': license_obj.max_installations,
        }
        return json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()

    def _load_public_key(self):
        path = Path(self.public_key_path)
        if not path.exists():
            logger.error(
                'License public key not found at %s; verification fails closed', path
            )
            return None
        try:
            return serialization.load_pem_public_key(path.read_bytes())
        except (ValueError, TypeError):
            logger.exception('Invalid license public key PEM at %s', path)
            return None

    def _load_private_key(self):
        if not self.private_key_path:
            raise ImproperlyConfigured(
                'LICENSE_PRIVATE_KEY_PATH is not configured; licenses cannot be signed.'
            )
        path = Path(self.private_key_path)
        if not path.exists():
            raise ImproperlyConfigured(
                f'License private key not found at {path}; '
                'run "manage.py generate_license_keys" on the signing host.'
            )
        try:
            return serialization.load_pem_private_key(path.read_bytes(), password=None)
        except (ValueError, TypeError) as exc:
            raise ImproperlyConfigured(f'Invalid license private key PEM: {exc}') from exc

    def sign_license(self, license_obj):
        """Sign the canonical license payload with the (offline) private key."""
        payload = self.get_license_payload(license_obj)
        private_key = self._load_private_key()
        signature = private_key.sign(payload, ec.ECDSA(hashes.SHA256()))
        return base64.b64encode(signature).decode()

    def verify_signature(self, payload, signature_b64):
        """Verify a base64 ECDSA signature over the payload with the public key."""
        public_key = self._load_public_key()
        if public_key is None:
            return False
        try:
            signature = base64.b64decode(signature_b64 or '', validate=True)
        except (ValueError, TypeError):
            return False
        try:
            public_key.verify(signature, payload, ec.ECDSA(hashes.SHA256()))
            return True
        except InvalidSignature:
            return False

    def verify_license(self, license_id, signature):
        """
        Verify a license signature and claims. Fails closed: any missing key,
        bad signature, revoked state, or expiry returns an error without
        disclosing internal details.
        """
        try:
            license_obj = License.objects.get(license_id=license_id)
        except License.DoesNotExist:
            logger.info('License verification failed: unknown license id')
            return {'valid': False, 'error': GENERIC_VERIFICATION_ERROR}

        payload = self.get_license_payload(license_obj)

        supplied_valid = self.verify_signature(payload, signature)
        stored_valid = self.verify_signature(payload, license_obj.signature or '')
        if not supplied_valid or not stored_valid:
            self._log_verification(license_obj, license_id, False, 'Invalid signature')
            return {'valid': False, 'error': GENERIC_VERIFICATION_ERROR}

        if license_obj.status != 'active' or not license_obj.is_active:
            reason = f"License is {license_obj.status or 'inactive'}"
            self._log_verification(license_obj, license_id, False, reason)
            return {'valid': False, 'error': GENERIC_VERIFICATION_ERROR}

        if license_obj.is_expired():
            self._log_verification(license_obj, license_id, False, 'License expired')
            return {'valid': False, 'error': GENERIC_VERIFICATION_ERROR}

        license_obj.last_verified = timezone.now()
        license_obj.verification_count = (license_obj.verification_count or 0) + 1
        license_obj.save(update_fields=['last_verified', 'verification_count', 'updated_at'])
        self._log_verification(license_obj, license_id, True)

        return {
            'valid': True,
            'license': self.get_license_data(license_obj),
            'message': 'License is valid',
        }

    def _log_verification(self, license_obj, license_id, is_valid, error_message=''):
        try:
            LicenseVerificationLog.objects.create(
                license=license_obj if license_obj else None,
                license_identifier=license_id,
                is_valid=is_valid,
                error_message=error_message,
                ip_address='',
                user_agent='',
            )
        except Exception:
            logger.exception('Failed to persist license verification log entry')

    def create_license(self, data):
        """
        Create a new license (for internal use only, not exposed to users).

        When the offline signing key is unavailable the license is stored
        unsigned and therefore unverifiable; signing can be completed later
        with "manage.py sign_licenses".
        """
        license_obj = License.objects.create(
            license_id=data.get('license_id'),
            customer_name=data.get('customer_name'),
            customer_email=data.get('customer_email'),
            customer_phone=data.get('customer_phone'),
            edition=data.get('edition', 'professional'),
            enabled_modules=data.get('enabled_modules', []),
            issue_date=_parse_date(data.get('issue_date', timezone.now().date())),
            expiry_date=_parse_date(data.get('expiry_date')),
            installation_binding=data.get('installation_binding', 'none'),
            bound_to=data.get('bound_to'),
            max_installations=data.get('max_installations', 1),
            status=data.get('status', 'active'),
            status_reason=data.get('status_reason'),
            maintenance_expires=_parse_date(data.get('maintenance_expires')),
            can_upgrade=data.get('can_upgrade', True),
            notes=data.get('notes', ''),
            is_active=data.get('is_active', True)
        )

        license_obj.signed_data = self.get_license_payload(license_obj).decode()
        try:
            license_obj.signature = self.sign_license(license_obj)
        except ImproperlyConfigured:
            logger.warning(
                'License private key not configured; license %s stored unsigned',
                license_obj.license_id,
            )
            license_obj.signature = ''
        license_obj.save(update_fields=['signature', 'signed_data', 'updated_at'])

        return self.get_license_data(license_obj)

    def sign_existing_license(self, license_id):
        """Sign (or re-sign) an existing license; used by the sign_licenses command."""
        license_obj = License.objects.get(license_id=license_id)
        license_obj.signed_data = self.get_license_payload(license_obj).decode()
        license_obj.signature = self.sign_license(license_obj)
        license_obj.save(update_fields=['signature', 'signed_data', 'updated_at'])
        return license_obj

    def create_installation(self, data):
        """
        Create a new installation record.
        """
        try:
            license_obj = License.objects.get(license_id=data.get('license_id'))
        except License.DoesNotExist:
            return None

        installation = Installation.objects.create(
            license=license_obj,
            installation_id=data.get('installation_id'),
            machine_name=data.get('machine_name'),
            machine_id=data.get('machine_id'),
            mac_address=data.get('mac_address'),
            hardware_id=data.get('hardware_id'),
            ip_address=data.get('ip_address'),
            is_active=data.get('is_active', True)
        )

        return self.get_installation_data(installation)

    def get_license_data(self, license_obj):
        """
        Get license data for API responses.
        """
        return {
            'id': str(license_obj.id),
            'license_id': license_obj.license_id,
            'customer_name': license_obj.customer_name,
            'customer_email': license_obj.customer_email,
            'customer_phone': license_obj.customer_phone,
            'edition': license_obj.edition,
            'enabled_modules': license_obj.enabled_modules,
            'issue_date': _iso(license_obj.issue_date),
            'expiry_date': _iso(license_obj.expiry_date),
            'installation_binding': license_obj.installation_binding,
            'bound_to': license_obj.bound_to,
            'max_installations': license_obj.max_installations,
            'status': license_obj.status,
            'status_reason': license_obj.status_reason,
            'maintenance_expires': _iso(license_obj.maintenance_expires),
            'can_upgrade': license_obj.can_upgrade,
            'notes': license_obj.notes,
            'is_active': license_obj.is_active,
            'is_perpetual': license_obj.is_perpetual(),
            'is_expired': license_obj.is_expired(),
            'is_valid': license_obj.is_valid(),
            'created_at': _iso(license_obj.created_at),
            'updated_at': _iso(license_obj.updated_at),
        }

    def get_installation_data(self, installation):
        """
        Get installation data for API responses.
        """
        return {
            'id': str(installation.id),
            'license_id': installation.license.license_id,
            'installation_id': installation.installation_id,
            'machine_name': installation.machine_name,
            'machine_id': installation.machine_id,
            'mac_address': installation.mac_address,
            'hardware_id': installation.hardware_id,
            'ip_address': installation.ip_address,
            'is_active': installation.is_active,
            'last_active': _iso(installation.last_active),
            'created_at': _iso(installation.created_at),
        }
