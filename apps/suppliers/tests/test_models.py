"""
Tests for Suppliers models.
"""
from django.test import TestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.suppliers.models import (
    SupplierCategory, Supplier, SupplierContact,
)

PHONE = '+12025550123'


class TestSupplierCategory(TestCase):

    def test_supplier_category_creation(self):
        category = SupplierCategory.objects.create(
            name='Electronics',
            code='ELEC',
            description='Electronic suppliers',
            is_active=True,
        )
        self.assertEqual(category.name, 'Electronics')
        self.assertEqual(category.code, 'ELEC')


class TestSupplier(TenantTestCaseMixin, TestCase):

    def _make_supplier(self, organization, branch, code='SUP001', **kwargs):
        category = SupplierCategory.objects.get_or_create(
            name='Electronics', code='ELEC',
        )[0]
        return Supplier.objects.create(
            code=code,
            name='Tech Supplier Inc.',
            category=category,
            email='contact@techsupplier.com',
            phone=PHONE,
            city='Tech City',
            state='TC',
            postal_code='12345',
            country='USA',
            tax_id='TAX123',
            website='https://www.techsupplier.com',
            payment_terms='Net 30',
            credit_limit=10000.00,
            organization=organization,
            branch=branch,
            status='active',
            **kwargs,
        )

    def test_supplier_creation(self):
        supplier = self._make_supplier(self.organization, self.branch)
        self.assertEqual(supplier.name, 'Tech Supplier Inc.')
        self.assertEqual(supplier.email, 'contact@techsupplier.com')
        self.assertEqual(supplier.organization, self.organization)

    def test_supplier_address_is_derived(self):
        supplier = self._make_supplier(self.organization, self.branch)
        self.assertIn('Tech City', supplier.address)


class TestSupplierContact(TenantTestCaseMixin, TestCase):

    def test_supplier_contact_creation(self):
        category = SupplierCategory.objects.get_or_create(
            name='Electronics', code='ELEC',
        )[0]
        supplier = Supplier.objects.create(
            code='SUP001',
            name='Tech Supplier Inc.',
            category=category,
            organization=self.organization,
            branch=self.branch,
        )
        contact = SupplierContact.objects.create(
            supplier=supplier,
            first_name='John',
            last_name='Smith',
            email='john@techsupplier.com',
            phone='+12025550199',
            position='Sales Manager',
            is_primary=True,
        )
        self.assertEqual(contact.first_name, 'John')
        self.assertEqual(contact.last_name, 'Smith')
        self.assertEqual(contact.position, 'Sales Manager')
