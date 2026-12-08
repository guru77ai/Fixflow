"""
Tests for CRM views (rewritten against the real views and auth semantics).
"""
from django.urls import reverse
from django.test import TestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.forms import CustomerForm, DeviceForm
from apps.crm.models import Customer, CustomerType


class CustomerViewTestCase(TenantTestCaseMixin, TestCase):

    def setUp(self):
        super().setUp()
        self.customer_type = CustomerType.objects.create(
            organization=self.organization, name='Retail', code='RTL'
        )
        self.customer = Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='John',
            last_name='Doe',
            email='john@example.com',
            phone='1234567890',
            customer_type=self.customer_type,
            status='active',
        )

    def test_customer_list_view_requires_login(self):
        response = self.client.get(reverse('crm:customer_list'))
        self.assertEqual(response.status_code, 302)

    def test_customer_list_view_with_authentication(self):
        self.login()
        response = self.client.get(reverse('crm:customer_list'))
        self.assertEqual(response.status_code, 200)

    def test_customer_detail_view_requires_login(self):
        response = self.client.get(
            reverse('crm:customer_detail', args=[self.customer.pk])
        )
        self.assertEqual(response.status_code, 302)

    def test_customer_detail_view_with_authentication(self):
        self.login()
        response = self.client.get(
            reverse('crm:customer_detail', args=[self.customer.pk])
        )
        self.assertEqual(response.status_code, 200)

    def test_customer_create_view_with_authentication(self):
        self.login()
        response = self.client.get(reverse('crm:customer_create'))
        self.assertEqual(response.status_code, 200)

    def test_customer_update_view_with_authentication(self):
        self.login()
        response = self.client.get(
            reverse('crm:customer_edit', args=[self.customer.pk])
        )
        self.assertEqual(response.status_code, 200)

    def test_customer_delete_view_requires_login(self):
        response = self.client.get(
            reverse('crm:customer_delete', args=[self.customer.pk])
        )
        self.assertEqual(response.status_code, 302)

    def test_customer_delete_view_with_authentication(self):
        self.login()
        response = self.client.get(
            reverse('crm:customer_delete', args=[self.customer.pk])
        )
        self.assertEqual(response.status_code, 200)


class CustomerFormTestCase(TenantTestCaseMixin, TestCase):

    def test_customer_form_valid_data(self):
        form = CustomerForm(
            data={
                'code': 'CUST-001',
                'first_name': 'John',
                'last_name': 'Doe',
                'email': 'john@example.com',
                'phone': '+213555123456',
                'status': 'active',
                'country': 'Algeria',
                'gender': 'unknown',
                'credit_balance': '0',
                'loyalty_points': '0',
            },
            organization=self.organization,
            branch=self.branch,
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_customer_form_required_fields(self):
        form = CustomerForm(
            data={'first_name': '', 'last_name': ''},
            organization=self.organization,
            branch=self.branch,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('first_name', form.errors)

    def test_device_form_valid_data(self):
        customer = Customer.objects.create(
            organization=self.organization,
            branch=self.branch,
            first_name='John',
            last_name='Doe',
        )
        form = DeviceForm(
            data={
                'customer': str(customer.pk),
                'name': 'My Phone',
                'serial_number': 'SN123',
                'status': 'new',
            },
            organization=self.organization,
            branch=self.branch,
        )
        self.assertTrue(form.is_valid(), form.errors)
