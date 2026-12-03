"""
Tests for financial API endpoints.
"""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.models import Customer
from apps.financial.models import Invoice, InvoiceStatus, InvoiceType


class FinancialAPITestCase(TenantTestCaseMixin, APITestCase):

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_ORGANIZATION_ID=str(self.organization.pk))

    def _make_invoice(self, organization, branch, number='INV-0001'):
        invoice_status = InvoiceStatus.objects.get_or_create(
            name='Draft', code='DRAFT',
        )[0]
        invoice_type = InvoiceType.objects.get_or_create(
            name='Standard', code='STD',
        )[0]
        customer = Customer.objects.create(
            first_name='John', last_name='Doe',
            organization=organization, branch=branch,
        )
        return Invoice.objects.create(
            invoice_number=number,
            invoice_type=invoice_type,
            status=invoice_status,
            customer=customer,
            organization=organization,
            branch=branch,
        )


class InvoiceAPITest(FinancialAPITestCase):

    def test_invoice_list(self):
        self._make_invoice(self.organization, self.branch)
        url = reverse('invoice-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertGreaterEqual(len(results), 1)

    def test_invoice_list_is_tenant_scoped(self):
        other = self._make_invoice(
            self.other_organization, self.other_branch,
            number='INV-OTHER',
        )
        url = reverse('invoice-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        ids = [str(item.get('id') or item.get('pk')) for item in results]
        self.assertNotIn(str(other.pk), ids)

    def test_invoice_detail(self):
        invoice = self._make_invoice(self.organization, self.branch)
        url = reverse('invoice-detail', args=[invoice.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class InvoiceStatusAPITest(FinancialAPITestCase):

    def test_invoice_status_list_is_read_only(self):
        url = reverse('invoicestatus-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.post(url, {'name': 'Draft', 'code': 'DRAFT'})
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
