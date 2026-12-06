"""
Tests for Inventory frontend views.
"""
from django.test import TestCase
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin
from apps.inventory.models import Product, ProductCategory, Warehouse


class InventoryViewsTestCase(TenantTestCaseMixin, TestCase):

    def setUp(self):
        self.login()


class AnonymousAccessTest(InventoryViewsTestCase):

    def test_product_list_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('inventory:product_list'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)


class WarehouseViewsTest(InventoryViewsTestCase):

    def test_warehouse_list_view(self):
        Warehouse.objects.create(
            name='Main Warehouse', code='MAIN_WH',
            organization=self.organization, branch=self.branch,
        )
        response = self.client.get(reverse('inventory:warehouse_list'))
        self.assertEqual(response.status_code, 200)

    def test_warehouse_detail_view(self):
        warehouse = Warehouse.objects.create(
            name='Main Warehouse', code='MAIN_WH',
            organization=self.organization, branch=self.branch,
        )
        response = self.client.get(
            reverse('inventory:warehouse_detail', args=[warehouse.pk])
        )
        self.assertEqual(response.status_code, 200)

    def test_warehouse_detail_is_tenant_scoped(self):
        warehouse = Warehouse.objects.create(
            name='Other Warehouse', code='OTHER_WH',
            organization=self.other_organization, branch=self.other_branch,
        )
        response = self.client.get(
            reverse('inventory:warehouse_detail', args=[warehouse.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_warehouse_create_view_renders(self):
        response = self.client.get(reverse('inventory:warehouse_create'))
        self.assertEqual(response.status_code, 200)

    def test_warehouse_delete_confirm_renders(self):
        warehouse = Warehouse.objects.create(
            name='Main Warehouse', code='MAIN_WH',
            organization=self.organization, branch=self.branch,
        )
        response = self.client.get(
            reverse('inventory:warehouse_delete', args=[warehouse.pk])
        )
        self.assertEqual(response.status_code, 200)


class ProductViewsTest(InventoryViewsTestCase):

    def _make_product(self, organization, branch, code='P1', name='Test Product'):
        category = ProductCategory.objects.get_or_create(
            name='Electronics', code='ELEC',
            defaults={'organization': organization, 'branch': branch},
        )[0]
        return Product.objects.create(
            code=code, name=name, category=category,
            organization=organization, branch=branch,
        )

    def test_product_list_view(self):
        self._make_product(self.organization, self.branch)
        response = self.client.get(reverse('inventory:product_list'))
        self.assertEqual(response.status_code, 200)

    def test_product_detail_view(self):
        product = self._make_product(self.organization, self.branch)
        response = self.client.get(
            reverse('inventory:product_detail', args=[product.pk])
        )
        self.assertEqual(response.status_code, 200)

    def test_product_detail_is_tenant_scoped(self):
        product = self._make_product(
            self.other_organization, self.other_branch, code='PX', name='Other'
        )
        response = self.client.get(
            reverse('inventory:product_detail', args=[product.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_product_create_view_renders(self):
        response = self.client.get(reverse('inventory:product_create'))
        self.assertEqual(response.status_code, 200)
