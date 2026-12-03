"""
Generate the ECDSA P-256 keypair used to sign licenses.

Run this ONLY on the offline signing host. The private key must never be
deployed with the application; copy the generated public key to
settings.LICENSE_PUBLIC_KEY_PATH on app servers.
"""
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Generate the license signing keypair (ECDSA P-256) for the offline signing host.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Overwrite existing key files.',
        )

    def handle(self, *args, **options):
        private_path = Path(settings.LICENSE_PRIVATE_KEY_PATH)
        public_path = Path(settings.LICENSE_PUBLIC_KEY_PATH)

        for path in (private_path, public_path):
            if path.exists() and not options['force']:
                raise CommandError(f'{path} already exists (use --force to overwrite).')

        private_key = ec.generate_private_key(ec.SECP256R1())

        private_path.parent.mkdir(parents=True, exist_ok=True)
        public_path.parent.mkdir(parents=True, exist_ok=True)

        private_path.write_bytes(
            private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )
        private_path.chmod(0o600)
        public_path.write_bytes(
            private_key.public_key().public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )

        self.stdout.write(self.style.SUCCESS(f'Private key written to {private_path} (mode 0600).'))
        self.stdout.write(self.style.SUCCESS(f'Public key written to {public_path}.'))
        self.stdout.write(
            'Distribute ONLY the public key to application servers; keep the '
            'private key on the offline signing host.'
        )
