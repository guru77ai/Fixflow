"""
Tests for Repair frontend views.
"""
from django.test import TestCase
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.models import Customer, Device
from apps.repair.models import (
    RepairStatus, RepairPriority, RepairCategory, RepairType, RepairOrder,
)


class RepairViewsTestCase(TenantTestCaseMixin, TestCase):
    """Base: authenticated admin user with a resolved tenant context."""

    def setUp(self):
        self.login()

    def _make_repair_order(self, organization, branch, **kwargs):
        status_obj = kwargs.pop('status', None) or RepairStatus.objects.create(
            name='Received', code='RCV'
        )
        priority = kwargs.pop('priority', None) or RepairPriority.objects.create(
            name='High', code='HIGH', level=1
        )
        category = kwargs.pop('category', None) or RepairCategory.objects.create(
            name='Hardware', code='HW'
        )
        repair_type = kwargs.pop('repair_type', None) or RepairType.objects.create(
            name='Screen Replacement', code='SCR', category=category
        )
        customer = kwargs.pop('customer', None) or Customer.objects.create(
            organization=organization, branch=branch,
            first_name='John', last_name='Doe',
        )
        device = kwargs.pop('device', None) or Device.objects.create(
            organization=organization, branch=branch,
            name='My Phone', customer=customer,
        )
        kwargs.setdefault('issue_description', 'Broken screen')
        kwargs.setdefault('received_date', '2023-01-01T00:00:00Z')
        return RepairOrder.objects.create(
            organization=organization, branch=branch,
            customer=customer, device=device,
            status=status_obj, priority=priority,
            repair_category=category, repair_type=repair_type,
            **kwargs,
        )


class AnonymousAccessTest(RepairViewsTestCase):

    def test_repairorder_list_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('repair:repairorder_list'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

    def test_dashboard_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('repair:dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

    def test_repair_status_list_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('repair:repair_status_list'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)


class RepairDashboardViewTest(RepairViewsTestCase):

    def test_dashboard_renders(self):
        response = self.client.get(reverse('repair:dashboard'))
        self.assertEqual(response.status_code, 200)


class RepairOrderViewsTest(RepairViewsTestCase):

    def test_repairorder_list_renders(self):
        self._make_repair_order(self.organization, self.branch)
        response = self.client.get(reverse('repair:repairorder_list'))
        self.assertEqual(response.status_code, 200)

    def test_repairorder_detail_renders(self):
        repair_order = self._make_repair_order(self.organization, self.branch)
        response = self.client.get(
            reverse('repair:repairorder_detail', args=[repair_order.pk])
        )
        self.assertEqual(response.status_code, 200)

    def test_repairorder_detail_is_tenant_scoped(self):
        other_order = self._make_repair_order(
            self.other_organization, self.other_branch
        )
        response = self.client.get(
            reverse('repair:repairorder_detail', args=[other_order.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_repairorder_create_renders(self):
        response = self.client.get(reverse('repair:repairorder_create'))
        self.assertEqual(response.status_code, 200)


class RepairConfigurationViewsTest(RepairViewsTestCase):

    def test_repair_status_list_renders(self):
        RepairStatus.objects.create(name='Received', code='RCV')
        response = self.client.get(reverse('repair:repair_status_list'))
        self.assertEqual(response.status_code, 200)

    def test_repair_status_create_creates_record(self):
        data = {
            'name': 'Diagnosed',
            'code': 'DGN',
            'sequence': 2,
        }
        response = self.client.post(reverse('repair:repair_status_create'), data)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(RepairStatus.objects.filter(code='DGN').exists())

    def test_repair_status_update(self):
        repair_status = RepairStatus.objects.create(name='Received', code='RCV')
        response = self.client.post(
            reverse('repair:repair_status_update', args=[repair_status.pk]),
            {
                'name': 'Received Updated',
                'code': 'RCV',
                'sequence': 1,
            },
        )
        self.assertEqual(response.status_code, 302)
        repair_status.refresh_from_db()
        self.assertEqual(repair_status.name, 'Received Updated')

    def test_repair_priority_list_renders(self):
        RepairPriority.objects.create(name='High', code='HIGH', level=1)
        response = self.client.get(reverse('repair:repair_priority_list'))
        self.assertEqual(response.status_code, 200)

    def test_repair_category_list_renders(self):
        RepairCategory.objects.create(name='Hardware', code='HW')
        response = self.client.get(reverse('repair:repair_category_list'))
        self.assertEqual(response.status_code, 200)

    def test_repair_type_list_renders(self):
        category = RepairCategory.objects.create(name='Hardware', code='HW')
        RepairType.objects.create(name='Screen', code='SCR', category=category)
        response = self.client.get(reverse('repair:repair_type_list'))
        self.assertEqual(response.status_code, 200)
