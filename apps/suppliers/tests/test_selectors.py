"""
Tests for suppliers selectors.
"""
from django.test import TestCase
from django.test import RequestFactory

from apps.core.tests.utils import TenantTestCaseMixin
from apps.suppliers.models import SupplierCategory, Supplier
from apps.suppliers.selectors import SupplierSelector


class SelectorRequestMixin:

    def create_request(self, user):
        factory = RequestFactory()
        request = factory.get('/test/')
        request.user = user
        request.organization = self.organization
        request.branch = self.branch
        return request


class TestSupplierSelector(TenantTestCaseMixin, SelectorRequestMixin, TestCase):

    def setUp(self):
        self.selector = SupplierSelector(self.create_request(self.user))

    def _make_supplier(self, organization, branch, code='SUP001', name='Test Supplier'):
        category = SupplierCategory.objects.get_or_create(
            name='Electronics', code='ELEC',
        )[0]
        return Supplier.objects.create(
            code=code, name=name, category=category,
            organization=organization, branch=branch,
        )

    def test_get_all_suppliers_returns_tenant_suppliers(self):
        self._make_supplier(self.organization, self.branch)
        suppliers = self.selector.get_all_suppliers()
        self.assertEqual(len(suppliers), 1)
        self.assertEqual(suppliers[0]['name'], 'Test Supplier')

    def test_get_all_suppliers_is_tenant_scoped(self):
        self._make_supplier(
            self.other_organization, self.other_branch,
            code='SUPX', name='Other Supplier',
        )
        suppliers = self.selector.get_all_suppliers()
        self.assertEqual(suppliers, [])

    def test_get_suppliers_search(self):
        self._make_supplier(self.organization, self.branch, code='S1', name='Galaxy Parts')
        self._make_supplier(self.organization, self.branch, code='S2', name='Other Parts')
        suppliers = self.selector.get_all_suppliers(search='galaxy')
        self.assertEqual(len(suppliers), 1)
        self.assertEqual(suppliers[0]['name'], 'Galaxy Parts')

    def test_get_supplier_by_pk(self):
        supplier = self._make_supplier(self.organization, self.branch)
        data = self.selector.get_supplier(supplier.pk)
        self.assertIsNotNone(data)
        self.assertEqual(data['name'], 'Test Supplier')

    def test_get_supplier_categories_returns_all(self):
        SupplierCategory.objects.get_or_create(name='Electronics', code='ELEC')
        categories = self.selector.get_supplier_categories()
        self.assertEqual(len(categories), 1)
        self.assertEqual(categories[0]['name'], 'Electronics')
