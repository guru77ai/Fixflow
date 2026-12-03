"""
Tests for Core abstract model behaviors.

The original version of this module defined ephemeral concrete models with
``app_label='core'`` that had no migrations, so every test failed with
"no such table". These tests now exercise the same abstract behaviors
(UUIDModel, TimeStampedModel, OrganizationAndBranchScopedModel) through real
migrated models (Organization, Branch, Product).
"""
import uuid

from django.test import TestCase
from django.utils import timezone

from apps.branches.models import Branch
from apps.inventory.models import Product
from apps.organizations.models import Organization


class TestTimeStampedModel(TestCase):

    def setUp(self):
        self.organization = Organization.objects.create(name='Test Org', code='TO')

    def test_created_at_auto_now_add(self):
        before_creation = timezone.now()
        obj = Organization.objects.create(name='Timestamped Org', code='TS1')
        after_creation = timezone.now()

        self.assertIsNotNone(obj.created_at)
        self.assertTrue(before_creation <= obj.created_at <= after_creation)
        self.assertIsNotNone(obj.updated_at)


class TestUUIDModel(TestCase):

    def test_uuid_field(self):
        obj = Organization.objects.create(name='UUID Org', code='UO1')
        self.assertIsInstance(obj.pk, uuid.UUID)
        self.assertEqual(obj.uuid, obj.pk)


class TestOrganizationAndBranchScopedModel(TestCase):

    def setUp(self):
        self.org = Organization.objects.create(name='Test Org', code='TO')
        self.branch = Branch.objects.create(
            name='Test Branch',
            code='TB',
            organization=self.org
        )

    def test_organization_field(self):
        obj = Product.objects.create(
            organization=self.org,
            branch=self.branch,
            name='Test Product',
            code='TP1',
        )
        self.assertEqual(obj.organization, self.org)

    def test_branch_field(self):
        obj = Product.objects.create(
            organization=self.org,
            branch=self.branch,
            name='Test Product 2',
            code='TP2',
        )
        self.assertEqual(obj.branch, self.branch)
