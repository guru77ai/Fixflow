"""
Tests for POS API endpoints.
"""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.pos.models import CashRegister, Sale


class POSAPITestCase(TenantTestCaseMixin, APITestCase):

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_ORGANIZATION_ID=str(self.organization.pk))

    def _make_sale(self, organization, branch, sale_number='SALE001'):
        register = CashRegister.objects.create(
            name='Register 1', code='REG001',
            organization=organization, branch=branch,
        )
        return Sale.objects.create(
            sale_number=sale_number,
            cash_register=register,
            organization=organization,
            branch=branch,
        )


class SaleAPITest(POSAPITestCase):

    def test_sale_list(self):
        self._make_sale(self.organization, self.branch)
        url = reverse('sale-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertGreaterEqual(len(results), 1)

    def test_sale_list_is_tenant_scoped(self):
        other = self._make_sale(
            self.other_organization, self.other_branch,
            sale_number='SALE-OTHER',
        )
        url = reverse('sale-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        ids = [str(item.get('id') or item.get('pk')) for item in results]
        self.assertNotIn(str(other.pk), ids)

    def test_sale_detail(self):
        sale = self._make_sale(self.organization, self.branch)
        url = reverse('sale-detail', args=[sale.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class CashRegisterAPITest(POSAPITestCase):

    def test_cash_register_list(self):
        CashRegister.objects.create(
            name='Register 1', code='REG001',
            organization=self.organization, branch=self.branch,
        )
        url = reverse('cashregister-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertGreaterEqual(len(results), 1)

    def test_cash_register_list_is_tenant_scoped(self):
        CashRegister.objects.create(
            name='Other Register', code='REG-OTHER',
            organization=self.other_organization, branch=self.other_branch,
        )
        url = reverse('cashregister-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertEqual(len(results), 0)


class PaymentMethodAPITest(POSAPITestCase):

    def test_payment_method_list_is_read_only(self):
        url = reverse('paymentmethod-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.post(url, {'name': 'Cash', 'code': 'CASH'})
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
