"""
Tests for CRM API endpoints.
"""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.models import Customer


class CustomerAPITestCase(TenantTestCaseMixin, APITestCase):

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_ORGANIZATION_ID=str(self.organization.pk))

    def test_customer_list_requires_authentication(self):
        client = APIClient()
        url = reverse('customer-list')
        response = client.get(url)
        self.assertIn(response.status_code, (
            status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN
        ))

    def test_customer_list(self):
        Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='Jane',
            last_name='Smith',
        )
        url = reverse('customer-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertGreaterEqual(len(results), 1)

    def test_customer_list_is_tenant_scoped(self):
        other_customer = Customer.objects.create(
            organization=self.other_organization,
            branch=self.other_branch,
            first_name='Other',
            last_name='Tenant',
        )
        url = reverse('customer-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertNotIn(
            str(other_customer.pk),
            [str(item.get('id') or item.get('pk')) for item in results],
        )
