"""
Application-secret cryptography helpers (MFA secrets at rest).

TOTP secrets are encrypted with Fernet (AES-128-CBC + HMAC) using a key
derived from the application secret key. Backup codes are stored only as
salted hashes. Nothing here is used for license signing (see
apps.licensing.services for the offline ECDSA scheme).
"""
import base64
import hashlib
import secrets

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _fernet():
    digest = hashlib.sha256(
        f'fixflow:mfa-secret:{settings.SECRET_KEY}'.encode()
    ).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext):
    if not plaintext:
        return ''
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext):
    if not ciphertext:
        return ''
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except (InvalidToken, ValueError):
        # Wrong key (e.g. after SECRET_KEY rotation) — fail closed.
        return ''


def hash_backup_code(code):
    if not code:
        return ''
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', code.encode(), salt.encode(), 60_000)
    return f'pbkdf2_sha256${salt}${digest.hex()}'


def verify_backup_code(code, stored):
    if not code or not stored or '$' not in stored:
        return False
    parts = stored.split('$')
    if len(parts) != 3:
        return False
    _scheme, salt, expected = parts
    digest = hashlib.pbkdf2_hmac('sha256', code.encode(), salt.encode(), 60_000)
    return secrets.compare_digest(digest.hex(), expected)
