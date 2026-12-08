"""
Tests for Suppliers frontend views.
"""
from django.test import TestCase
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin
from apps.suppliers.models import SupplierCategory, Supplier


class SuppliersViewsTestCase(TenantTestCaseMixin, TestCase):

    def setUp(self):
        self.login()

    def _make_supplier(self, organization, branch, code='TECHPARTS', name='TechParts Ltd'):
        category = SupplierCategory.objects.get_or_create(
            name='Parts Supplier', code='PARTS',
        )[0]
        return Supplier.objects.create(
            name=name,
            code=code,
            email='sales@techparts.com',
            phone='+12025550123',
            city='Tech City',
            state='TC',
            postal_code='12345',
            country='USA',
            organization=organization,
            branch=branch,
            category=category,
        )


class AnonymousAccessTest(SuppliersViewsTestCase):

    def test_supplier_list_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('suppliers:supplier_list'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)


class SupplierViewsTest(SuppliersViewsTestCase):

    def test_supplier_list_view(self):
        self._make_supplier(self.organization, self.branch)
        response = self.client.get(reverse('suppliers:supplier_list'))
        self.assertEqual(response.status_code, 200)

    def test_supplier_detail_view(self):
        supplier = self._make_supplier(self.organization, self.branch)
        response = self.client.get(
            reverse('suppliers:supplier_detail', args=[supplier.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'TechParts Ltd')

    def test_supplier_detail_is_tenant_scoped(self):
        other = self._make_supplier(
            self.other_organization, self.other_branch,
            code='OTHERSUP', name='Other Supplier',
        )
        response = self.client.get(
            reverse('suppliers:supplier_detail', args=[other.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_supplier_create_view_renders(self):
        response = self.client.get(reverse('suppliers:supplier_create'))
        self.assertEqual(response.status_code, 200)


class SupplierCategoryViewsTest(SuppliersViewsTestCase):

    def test_supplier_category_list_view(self):
        response = self.client.get(reverse('suppliers:suppliercategory_list'))
        self.assertEqual(response.status_code, 200)
