"""
Tests for Repair API endpoints.
"""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.models import Customer, Device
from apps.repair.models import (
    RepairStatus, RepairPriority, RepairCategory, RepairType, RepairOrder,
)


class RepairAPITestCase(TenantTestCaseMixin, APITestCase):

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_ORGANIZATION_ID=str(self.organization.pk))

    def test_repair_status_list(self):
        RepairStatus.objects.create(name='Received', code='RCV')
        url = reverse('repairstatus-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_repair_status_is_read_only(self):
        url = reverse('repairstatus-list')
        response = self.client.post(url, {'name': 'Diagnosed', 'code': 'DGN'})
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_repair_status_update_is_read_only(self):
        repair_status = RepairStatus.objects.create(name='Received', code='RCV')
        url = reverse('repairstatus-detail', args=[repair_status.pk])
        response = self.client.patch(url, {'name': 'Received Updated'})
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_repair_status_delete_is_read_only(self):
        repair_status = RepairStatus.objects.create(name='Received', code='RCV')
        url = reverse('repairstatus-detail', args=[repair_status.pk])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_repair_priority_list(self):
        RepairPriority.objects.create(name='High', code='HIGH', level=1)
        url = reverse('repairpriority-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_repair_category_list(self):
        RepairCategory.objects.create(name='Hardware', code='HW')
        url = reverse('repaircategory-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_repair_type_list(self):
        category = RepairCategory.objects.create(name='Hardware', code='HW')
        RepairType.objects.create(name='Screen', code='SCR', category=category)
        url = reverse('repairtype-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def _make_repair_order(self, organization, branch):
        status_obj = RepairStatus.objects.create(name='Received', code='RCV')
        priority = RepairPriority.objects.create(name='High', code='HIGH', level=1)
        category = RepairCategory.objects.create(name='Hardware', code='HW')
        repair_type = RepairType.objects.create(
            name='Screen Replacement', code='SCR', category=category
        )
        customer = Customer.objects.create(
            organization=organization, branch=branch,
            first_name='John', last_name='Doe',
        )
        device = Device.objects.create(
            organization=organization, branch=branch,
            name='My Phone', customer=customer,
        )
        return RepairOrder.objects.create(
            organization=organization, branch=branch,
            customer=customer, device=device,
            status=status_obj, priority=priority,
            repair_category=category, repair_type=repair_type,
            issue_description='Broken screen', received_date='2023-01-01',
        )

    def test_repair_order_list(self):
        self._make_repair_order(self.organization, self.branch)
        url = reverse('repairorder-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertGreaterEqual(len(results), 1)

    def test_repair_order_retrieve(self):
        repair_order = self._make_repair_order(self.organization, self.branch)
        url = reverse('repairorder-detail', args=[repair_order.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_repair_order_list_is_tenant_scoped(self):
        other_order = self._make_repair_order(self.other_organization, self.other_branch)
        url = reverse('repairorder-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertNotIn(
            str(other_order.pk),
            [str(item.get('id') or item.get('pk')) for item in results],
        )
