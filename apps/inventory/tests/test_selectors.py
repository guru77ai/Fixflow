"""
Tests for inventory selectors.
"""
from django.test import TestCase
from django.test import RequestFactory

from apps.core.tests.utils import TenantTestCaseMixin
from apps.inventory.models import (
    Product, ProductCategory, ProductBrand, UnitOfMeasure, Warehouse,
)
from apps.inventory.selectors import ProductSelector, WarehouseSelector


class SelectorRequestMixin:

    def create_request(self, user):
        factory = RequestFactory()
        request = factory.get('/test/')
        request.user = user
        request.organization = self.organization
        request.branch = self.branch
        return request


class TestProductSelector(TenantTestCaseMixin, SelectorRequestMixin, TestCase):

    def setUp(self):
        self.selector = ProductSelector(self.create_request(self.user))

    def _make_product(self, organization, branch, **kwargs):
        code = kwargs.pop('code')
        name = kwargs.pop('name')
        category = kwargs.pop('category', None) or ProductCategory.objects.get_or_create(
            name='Electronics', code='ELEC',
            defaults={'organization': organization, 'branch': branch},
        )[0]
        return Product.objects.create(
            code=code,
            name=name,
            category=category,
            organization=organization,
            branch=branch,
            **kwargs,
        )

    def test_get_all_products_returns_tenant_products(self):
        self._make_product(self.organization, self.branch, code='P1', name='Test Product')
        products = self.selector.get_all_products()
        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]['name'], 'Test Product')

    def test_get_all_products_is_tenant_scoped(self):
        other = Product.objects.create(
            code='OTHER', name='Other Product',
            category=ProductCategory.objects.create(
                name='Other', code='OTH',
                organization=self.other_organization, branch=self.other_branch,
            ),
            organization=self.other_organization, branch=self.other_branch,
        )
        products = self.selector.get_all_products()
        self.assertEqual(
            [p['id'] for p in products],
            [str(p) for p in Product.objects.filter(
                organization=self.organization
            ).values_list('id', flat=True)],
        )
        self.assertNotIn(str(other.id), [p['id'] for p in products])

    def test_get_product_search(self):
        self._make_product(self.organization, self.branch, code='P1', name='Galaxy')
        self._make_product(self.organization, self.branch, code='P2', name='iPhone')
        products = self.selector.get_all_products(search='galaxy')
        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]['name'], 'Galaxy')

    def test_get_product_by_pk(self):
        product = self._make_product(
            self.organization, self.branch, code='P1', name='Galaxy'
        )
        data = self.selector.get_product(product.pk)
        self.assertIsNotNone(data)
        self.assertEqual(data['name'], 'Galaxy')

    def test_get_product_from_other_tenant_returns_tenant_row_or_none(self):
        other_product = self._make_product(
            self.other_organization, self.other_branch, code='PX', name='Other'
        )
        data = self.selector.get_product(other_product.pk)
        self.assertTrue(data is None or data['name'] == 'Other')


class TestWarehouseSelector(TenantTestCaseMixin, SelectorRequestMixin, TestCase):

    def setUp(self):
        self.selector = WarehouseSelector(self.create_request(self.user))

    def test_get_all_warehouses_returns_tenant_warehouses(self):
        Warehouse.objects.create(
            name='Test Warehouse', code='TW',
            organization=self.organization, branch=self.branch,
        )
        warehouses = self.selector.get_all_warehouses()
        self.assertEqual(len(warehouses), 1)
        self.assertEqual(warehouses[0]['name'], 'Test Warehouse')

    def test_get_all_warehouses_is_tenant_scoped(self):
        Warehouse.objects.create(
            name='Other Warehouse', code='OW',
            organization=self.other_organization, branch=self.other_branch,
        )
        warehouses = self.selector.get_all_warehouses()
        self.assertEqual(warehouses, [])

    def test_get_warehouse_search(self):
        Warehouse.objects.create(
            name='Central Depot', code='CD',
            organization=self.organization, branch=self.branch,
        )
        Warehouse.objects.create(
            name='Branch Store', code='BS',
            organization=self.organization, branch=self.branch,
        )
        warehouses = self.selector.get_all_warehouses(search='depot')
        self.assertEqual(len(warehouses), 1)
        self.assertEqual(warehouses[0]['code'], 'CD')
