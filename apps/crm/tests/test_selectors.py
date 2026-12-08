"""
Tests for selector statistics aggregation (LOW-1: bounded query counts).
"""
from decimal import Decimal

from django.test import TestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.models import Customer, Device, DeviceBrand, DeviceModel
from apps.crm.selectors import CustomerSelector, DeviceSelector


class StatisticsQueryCountTests(TenantTestCaseMixin, TestCase):

    def setUp(self):
        super().setUp()
        brand = DeviceBrand.objects.create(
            organization=self.organization, name='Apple', code='APP'
        )
        model = DeviceModel.objects.create(
            organization=self.organization,
            name='iPhone', code='IP', brand=brand
        )
        for i in range(5):
            customer = Customer.objects.create(
                organization=self.organization,
                branch=self.branch,
                code=f'C{i:03d}',
                first_name=f'Jane{i}',
                last_name='Smith',
                status='active' if i % 2 else 'inactive',
                credit_balance=Decimal('50.00') if i % 3 == 0 else Decimal('0'),
                total_purchases=Decimal('100.00'),
            )
            Device.objects.create(
                organization=self.organization,
                branch=self.branch,
                customer=customer,
                name=f'Device {i}',
                brand=brand,
                model=model,
            )

    def test_customer_statistics_use_a_bounded_number_of_queries(self):
        with self.assertNumQueries(3):
            stats = CustomerSelector.get_customer_statistics(self.organization)
        self.assertEqual(stats['total'], 5)
        self.assertEqual(stats['active'], 2)
        self.assertEqual(stats['inactive'], 3)
        self.assertEqual(stats['with_credit'], 2)
        self.assertEqual(stats['total_credit'], Decimal('100.00'))
        self.assertEqual(stats['total_purchases'], Decimal('500.00'))

    def test_device_statistics_use_a_bounded_number_of_queries(self):
        with self.assertNumQueries(3):
            stats = DeviceSelector.get_device_statistics(self.organization)
        self.assertEqual(stats['total'], 5)
        self.assertEqual(stats['by_status'], {'used': 5})
        self.assertEqual(stats['by_category'][0]['count'], 5)
        self.assertEqual(stats['by_brand'][0]['count'], 5)
