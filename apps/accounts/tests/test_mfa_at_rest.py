"""
Phase 5 regression tests: MFA secrets are encrypted at rest and backup codes
are stored only as salted hashes, regardless of what is assigned to the
model fields.
"""
import json

from django.test import TestCase

from apps.core import crypto
from apps.core.tests.utils import create_user


class UserMFAAtRestTests(TestCase):
    def test_plaintext_mfa_secret_is_encrypted_on_save(self):
        user = create_user(email='mfa1@example.com', username='mfa1')
        user.mfa_secret = 'JBSWY3DPEHPK3PXP'
        user.save()
        user.refresh_from_db()
        self.assertNotEqual(user.mfa_secret, 'JBSWY3DPEHPK3PXP')
        self.assertEqual(crypto.decrypt_secret(user.mfa_secret), 'JBSWY3DPEHPK3PXP')

    def test_already_encrypted_secret_is_not_double_encrypted(self):
        user = create_user(email='mfa2@example.com', username='mfa2')
        encrypted = crypto.encrypt_secret('JBSWY3DPEHPK3PXP')
        user.mfa_secret = encrypted
        user.save()
        user.refresh_from_db()
        self.assertEqual(user.mfa_secret, encrypted)
        self.assertEqual(crypto.decrypt_secret(user.mfa_secret), 'JBSWY3DPEHPK3PXP')

    def test_plaintext_backup_codes_are_hashed_on_save(self):
        user = create_user(email='mfa3@example.com', username='mfa3')
        codes = ['1234-5678', '8765-4321']
        user.mfa_backup_codes = json.dumps(codes)
        user.save()
        user.refresh_from_db()
        stored = json.loads(user.mfa_backup_codes)
        self.assertEqual(len(stored), 2)
        for raw, stored_code in zip(codes, stored):
            self.assertTrue(stored_code.startswith('pbkdf2_sha256$'))
            self.assertNotIn(raw, stored_code)
            self.assertTrue(crypto.verify_backup_code(raw, stored_code))
            self.assertFalse(crypto.verify_backup_code('0000-0000', stored_code))

    def test_already_hashed_backup_codes_are_not_rehashed(self):
        user = create_user(email='mfa4@example.com', username='mfa4')
        hashed = crypto.hash_backup_code('1234-5678')
        user.mfa_backup_codes = json.dumps([hashed])
        user.save()
        user.refresh_from_db()
        self.assertEqual(json.loads(user.mfa_backup_codes), [hashed])

    def test_mfa_secret_never_leaks_via_str(self):
        user = create_user(email='mfa5@example.com', username='mfa5')
        user.mfa_secret = 'JBSWY3DPEHPK3PXP'
        user.save()
        self.assertNotIn('JBSWY3DPEHPK3PXP', str(user))
