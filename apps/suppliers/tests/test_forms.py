"""
Tests for Suppliers forms.
"""
from django.test import TestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.suppliers.forms import (
    SupplierForm, SupplierCategoryForm, SupplierContactForm,
)
from apps.suppliers.models import Supplier, SupplierContact

PHONE = '+12025550123'


class TestSupplierCategoryForm(TestCase):

    def test_supplier_category_form_valid_data(self):
        data = {
            'name': 'Parts Supplier',
            'code': 'PARTS',
        }
        form = SupplierCategoryForm(data=data)
        self.assertTrue(form.is_valid())


class TestSupplierForm(TenantTestCaseMixin, TestCase):

    def test_supplier_form_valid_data(self):
        data = {
            'name': 'TechParts Ltd',
            'code': 'TECHPARTS',
            'email': 'sales@techparts.com',
            'phone': PHONE,
            'city': 'Tech City',
            'state': 'TC',
            'postal_code': '12345',
            'country': 'USA',
        }
        form = SupplierForm(data=data)
        self.assertTrue(form.is_valid())

    def test_supplier_form_saves_without_tenant_fields(self):
        data = {
            'name': 'TechParts Ltd',
            'code': 'TECHPARTS2',
            'email': 'sales@techparts.com',
            'phone': PHONE,
        }
        form = SupplierForm(data=data)
        self.assertTrue(form.is_valid())
        supplier = form.save(commit=False)
        supplier.organization = self.organization
        supplier.branch = self.branch
        supplier.save()
        self.assertEqual(supplier.organization, self.organization)


class TestSupplierContactForm(TenantTestCaseMixin, TestCase):

    def _make_supplier(self, code='SUP001'):
        return Supplier.objects.create(
            code=code,
            name='Tech Supplier Inc.',
            organization=self.organization,
            branch=self.branch,
        )

    def test_supplier_contact_form_valid_data(self):
        data = {
            'supplier': self._make_supplier().pk,
            'first_name': 'John',
            'last_name': 'Smith',
            'email': 'john@techparts.com',
            'phone': PHONE,
        }
        form = SupplierContactForm(data=data)
        self.assertTrue(form.is_valid())

    def test_supplier_contact_form_saves(self):
        supplier = self._make_supplier('SUP002')
        data = {
            'supplier': supplier.pk,
            'first_name': 'Jane',
            'last_name': 'Doe',
            'phone': PHONE,
        }
        form = SupplierContactForm(data=data)
        self.assertTrue(form.is_valid())
        contact = form.save()
        self.assertEqual(contact.supplier, supplier)
        self.assertEqual(SupplierContact.objects.count(), 1)
