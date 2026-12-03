"""
Tests for Repair models (rewritten against the real model definitions).
"""
from django.test import TestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.models import Customer, Device
from apps.repair.models import (
    RepairStatus, RepairPriority, RepairCategory, RepairType,
    RepairOrder, RepairPart, RepairService,
)


class TestReferenceData(TestCase):

    def test_repair_status_creation(self):
        status = RepairStatus.objects.create(
            name='Received', code='RCV', description='Device received',
            sequence=1, is_initial=True, is_final=False,
        )
        self.assertEqual(status.name, 'Received')
        self.assertEqual(status.code, 'RCV')
        self.assertTrue(status.is_initial)

    def test_repair_status_str(self):
        status = RepairStatus.objects.create(name='In Progress', code='INP')
        self.assertEqual(str(status), 'In Progress')

    def test_repair_priority_creation(self):
        priority = RepairPriority.objects.create(
            name='High', code='HIGH', level=1, estimated_hours=4,
        )
        self.assertEqual(priority.name, 'High')
        self.assertEqual(priority.level, 1)

    def test_repair_category_creation(self):
        category = RepairCategory.objects.create(
            name='Hardware', code='HW', description='Hardware repairs',
        )
        self.assertEqual(category.name, 'Hardware')

    def test_repair_type_creation(self):
        category = RepairCategory.objects.create(name='Hardware', code='HW')
        repair_type = RepairType.objects.create(
            name='Screen Replacement', code='SCR', category=category,
            estimated_duration=30, estimated_cost=100,
            description='Replace broken screen',
        )
        self.assertEqual(repair_type.name, 'Screen Replacement')
        self.assertEqual(repair_type.category.name, 'Hardware')


class TestTenantScopedModels(TenantTestCaseMixin, TestCase):

    def _make_repair_order(self, **overrides):
        status = RepairStatus.objects.create(name='Received', code='RCV', is_initial=True)
        priority = RepairPriority.objects.create(name='High', code='HIGH', level=1)
        category = RepairCategory.objects.create(name='Hardware', code='HW')
        repair_type = RepairType.objects.create(
            name='Screen Replacement', code='SCR', category=category
        )
        self.customer = Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='John',
            last_name='Doe',
        )
        self.device = Device.objects.create(
            organization=self.organization,
            branch=self.branch,
            name='My Phone',
            customer=self.customer,
        )
        data = dict(
            organization=self.organization,
            branch=self.branch,
            customer=self.customer,
            device=self.device,
            status=status,
            priority=priority,
            repair_category=category,
            repair_type=repair_type,
            issue_description='Broken screen',
            received_date='2023-01-01',
        )
        data.update(overrides)
        return RepairOrder.objects.create(**data)

    def test_repair_order_creation(self):
        repair_order = self._make_repair_order()
        self.assertEqual(repair_order.issue_description, 'Broken screen')
        self.assertEqual(repair_order.customer.full_name, 'John Doe')

    def test_repair_part_creation(self):
        repair_order = self._make_repair_order()
        part = RepairPart.objects.create(
            repair_order=repair_order,
            part_name='Screen',
            part_code='SCR001',
            quantity=2,
            unit_cost=50,
            total_cost=100,
        )
        self.assertEqual(part.part_name, 'Screen')
        self.assertEqual(part.repair_order, repair_order)

    def test_repair_service_creation(self):
        repair_order = self._make_repair_order()
        service = RepairService.objects.create(
            repair_order=repair_order,
            service_name='Diagnostic',
            service_code='DIAG',
            quantity=1,
            unit_price=25,
            total_price=25,
            duration_minutes=15,
        )
        self.assertEqual(service.service_name, 'Diagnostic')
        self.assertEqual(service.repair_order, repair_order)
