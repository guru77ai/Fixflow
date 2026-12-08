"""
Tests for CRM models (rewritten against the real model definitions).
"""
from django.test import TestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.models import (
    Customer, Device, CustomerType, CustomerSource, CustomerGroup,
    DeviceBrand, DeviceModel, DeviceCategory, CustomerCommunication,
    CustomerDocument
)


class TestReferenceData(TenantTestCaseMixin, TestCase):

    def test_customer_type_creation(self):
        customer_type = CustomerType.objects.create(
            organization=self.organization,
            name='Wholesale', code='WSL', description='Wholesale customer', is_active=True
        )
        self.assertEqual(customer_type.name, 'Wholesale')
        self.assertEqual(customer_type.code, 'WSL')
        self.assertTrue(customer_type.is_active)

    def test_customer_type_str(self):
        customer_type = CustomerType.objects.create(
            organization=self.organization, name='Retail', code='RTL'
        )
        self.assertEqual(str(customer_type), 'Retail')

    def test_customer_source_creation(self):
        source = CustomerSource.objects.create(
            name='Online', code='ONL', description='Online customer', is_active=True
        )
        self.assertEqual(source.name, 'Online')
        self.assertEqual(source.code, 'ONL')

    def test_device_category_creation(self):
        category = DeviceCategory.objects.create(
            name='Laptops', code='LAP', description='Laptop devices'
        )
        self.assertEqual(category.name, 'Laptops')

    def test_device_brand_creation(self):
        brand = DeviceBrand.objects.create(
            organization=self.organization,
            name='Apple', code='APP', website='https://www.apple.com'
        )
        self.assertEqual(brand.name, 'Apple')

    def test_device_model_creation(self):
        brand = DeviceBrand.objects.create(
            organization=self.organization, name='Apple', code='APP'
        )
        model = DeviceModel.objects.create(
            organization=self.organization,
            name='iPhone 15', code='IP15', brand=brand
        )
        self.assertEqual(model.name, 'iPhone 15')
        self.assertEqual(model.brand.name, 'Apple')


class TestTenantScopedModels(TenantTestCaseMixin, TestCase):

    def test_customer_group_creation(self):
        group = CustomerGroup.objects.create(
            organization=self.organization,
            branch=self.branch,
            name='Premium',
            code='PREM',
            description='Premium group',
        )
        self.assertEqual(group.name, 'Premium')
        self.assertEqual(group.organization, self.organization)

    def test_customer_creation(self):
        customer_type = CustomerType.objects.create(
            organization=self.organization, name='Retail', code='RTL'
        )
        customer = Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='Jane',
            last_name='Smith',
            email='jane.smith@example.com',
            phone='9876543210',
            customer_type=customer_type,
            status='active',
        )
        self.assertEqual(customer.full_name, 'Jane Smith')
        self.assertEqual(customer.email, 'jane.smith@example.com')
        self.assertEqual(customer.status, 'active')

    def test_customer_str(self):
        customer = Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='Jane',
            last_name='Smith',
        )
        self.assertIn('Jane', str(customer))

    def test_device_creation(self):
        customer = Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='John',
            last_name='Doe',
        )
        device = Device.objects.create(
            organization=self.organization,
            branch=self.branch,
            name='My Phone',
            customer=customer,
            serial_number='SN123',
            status='active',
        )
        self.assertEqual(device.name, 'My Phone')
        self.assertEqual(device.customer.full_name, 'John Doe')

    def test_device_str(self):
        customer = Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='John',
            last_name='Doe',
        )
        device = Device.objects.create(
            organization=self.organization,
            branch=self.branch,
            name='My Phone',
            customer=customer,
            serial_number='SN123',
        )
        self.assertIn('My Phone', str(device))

    def test_communication_creation(self):
        customer = Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='John',
            last_name='Doe',
        )
        communication = CustomerCommunication.objects.create(
            organization=self.organization,
            branch=self.branch,
            customer=customer,
            communication_type='email',
            subject='Test Email',
            message='This is a test message',
        )
        self.assertEqual(communication.subject, 'Test Email')

    def test_document_creation(self):
        customer = Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='John',
            last_name='Doe',
        )
        document = CustomerDocument.objects.create(
            organization=self.organization,
            branch=self.branch,
            customer=customer,
            document_type='id_proof',
            title='ID Proof',
        )
        self.assertEqual(document.title, 'ID Proof')
        self.assertEqual(document.customer, customer)
