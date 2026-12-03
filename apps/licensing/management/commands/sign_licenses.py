"""
Sign or re-sign licenses with the offline signing key.

Run on the signing host after LICENSE_PRIVATE_KEY_PATH is configured, e.g.:

    manage.py sign_licenses                 # sign every license
    manage.py sign_licenses --license-id FIXFLOW-2024-0001
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.licensing.models import License
from apps.licensing.services import LicenseService


class Command(BaseCommand):
    help = 'Sign (or re-sign) licenses using the offline private signing key.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--license-id',
            help='Sign only the license with this license_id.',
        )

    def handle(self, *args, **options):
        service = LicenseService()
        if not settings.LICENSE_PRIVATE_KEY_PATH:
            raise CommandError('LICENSE_PRIVATE_KEY_PATH is not configured.')

        queryset = License.objects.all()
        if options['license_id']:
            queryset = queryset.filter(license_id=options['license_id'])
            if not queryset.exists():
                raise CommandError(f"No license found with license_id={options['license_id']}.")

        signed = 0
        for license_obj in queryset.iterator():
            service.sign_existing_license(license_obj.license_id)
            signed += 1
            self.stdout.write(f'Signed {license_obj.license_id}')

        self.stdout.write(self.style.SUCCESS(f'{signed} license(s) signed.'))
