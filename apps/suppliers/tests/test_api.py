"""
Tests for suppliers API endpoints.
"""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.suppliers.models import SupplierCategory, Supplier


PHONE = '+12025550123'


class SuppliersAPITestCase(TenantTestCaseMixin, APITestCase):

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_ORGANIZATION_ID=str(self.organization.pk))

    def _make_supplier(self, organization, branch, code='SUP001', name='Test Supplier'):
        category = SupplierCategory.objects.get_or_create(
            name='Electronics', code='ELEC',
        )[0]
        return Supplier.objects.create(
            code=code, name=name, category=category,
            organization=organization, branch=branch,
        )


class SupplierAPITest(SuppliersAPITestCase):

    def test_supplier_list(self):
        self._make_supplier(self.organization, self.branch)
        url = reverse('supplier-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertGreaterEqual(len(results), 1)

    def test_supplier_list_is_tenant_scoped(self):
        other = self._make_supplier(
            self.other_organization, self.other_branch,
            code='SUPX', name='Other Supplier',
        )
        url = reverse('supplier-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        ids = [str(item.get('id') or item.get('pk')) for item in results]
        self.assertNotIn(str(other.pk), ids)

    def test_supplier_detail(self):
        supplier = self._make_supplier(self.organization, self.branch)
        url = reverse('supplier-detail', args=[supplier.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_supplier_detail_is_tenant_scoped(self):
        other = self._make_supplier(
            self.other_organization, self.other_branch,
            code='SUPY', name='Other Supplier',
        )
        url = reverse('supplier-detail', args=[other.pk])
        response = self.client.get(url)
        self.assertIn(response.status_code, (
            status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND
        ))

    def test_supplier_category_list_is_read_only(self):
        url = reverse('suppliercategory-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.post(url, {'name': 'Parts', 'code': 'PARTS'})
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
