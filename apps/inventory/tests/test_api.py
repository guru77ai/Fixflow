"""
Tests for inventory API endpoints.
"""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.inventory.models import Product, ProductCategory, Warehouse


class InventoryAPITestCase(TenantTestCaseMixin, APITestCase):

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_ORGANIZATION_ID=str(self.organization.pk))

    def _make_product(self, organization, branch, code='P1', name='Test Product'):
        category = ProductCategory.objects.get_or_create(
            name='Electronics', code='ELEC',
            defaults={'organization': organization, 'branch': branch},
        )[0]
        return Product.objects.create(
            code=code, name=name, category=category,
            organization=organization, branch=branch,
        )


class ProductAPITest(InventoryAPITestCase):

    def test_product_list(self):
        self._make_product(self.organization, self.branch)
        url = reverse('product-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertGreaterEqual(len(results), 1)

    def test_product_list_is_tenant_scoped(self):
        other = self._make_product(
            self.other_organization, self.other_branch, code='PX', name='Other Product'
        )
        url = reverse('product-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        ids = [str(item.get('id') or item.get('pk')) for item in results]
        self.assertNotIn(str(other.pk), ids)

    def test_product_detail(self):
        product = self._make_product(self.organization, self.branch)
        url = reverse('product-detail', args=[product.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class WarehouseAPITest(InventoryAPITestCase):

    def test_warehouse_list(self):
        Warehouse.objects.create(
            name='Main Warehouse', code='MW',
            organization=self.organization, branch=self.branch,
        )
        url = reverse('warehouse-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertGreaterEqual(len(results), 1)

    def test_warehouse_list_is_tenant_scoped(self):
        Warehouse.objects.create(
            name='Other Warehouse', code='OW',
            organization=self.other_organization, branch=self.other_branch,
        )
        url = reverse('warehouse-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertEqual(len(results), 0)
