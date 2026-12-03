"""
Tests for POS models.
"""
from django.test import TestCase

from apps.core.tests.utils import (
    TenantTestCaseMixin, create_user,
)
from apps.crm.models import Customer
from apps.pos.models import (
    PaymentMethod, CashRegister, Sale, POSSession, POSSettings,
)


class TestPaymentMethod(TestCase):

    def test_payment_method_creation(self):
        payment_method = PaymentMethod.objects.create(
            name='Cash',
            code='CASH',
            description='Cash payment',
            is_cash=True,
            is_active=True,
        )
        self.assertEqual(payment_method.name, 'Cash')
        self.assertEqual(payment_method.code, 'CASH')


class TestCashRegister(TenantTestCaseMixin, TestCase):

    def test_cash_register_creation(self):
        cash_register = CashRegister.objects.create(
            name='Register 1',
            code='REG001',
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(cash_register.name, 'Register 1')
        self.assertFalse(cash_register.is_open)


class TestSale(TenantTestCaseMixin, TestCase):

    def test_sale_creation(self):
        customer = Customer.objects.create(
            first_name='John',
            last_name='Doe',
            email='john@example.com',
            organization=self.organization,
            branch=self.branch,
        )
        cash_register = CashRegister.objects.create(
            name='Register 1',
            code='REG001',
            organization=self.organization,
            branch=self.branch,
        )
        sale = Sale.objects.create(
            sale_number='SALE001',
            customer=customer,
            cash_register=cash_register,
            subtotal=100.00,
            tax_amount=10.00,
            discount=0.00,
            total_amount=110.00,
            amount_paid=110.00,
            balance=0.00,
            payment_status='paid',
            status='completed',
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(sale.sale_number, 'SALE001')
        self.assertEqual(sale.total_amount, 110.00)
        self.assertTrue(sale.is_paid)


class TestPOSSession(TenantTestCaseMixin, TestCase):

    def test_pos_session_creation(self):
        user = create_user(email='cashier@example.com', username='cashier')
        cash_register = CashRegister.objects.create(
            name='Register 1',
            code='REG001',
            organization=self.organization,
            branch=self.branch,
        )
        session = POSSession.objects.create(
            session_key='SESSION001',
            cash_register=cash_register,
            user=user,
            initial_amount=100.00,
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(session.session_key, 'SESSION001')
        self.assertIsNone(session.ended_at)
        self.assertTrue(session.is_active)


class TestPOSSettings(TenantTestCaseMixin, TestCase):

    def test_pos_settings_creation(self):
        settings = POSSettings.objects.create(
            auto_print_receipt=True,
            show_customer_display=True,
            default_tax_rate=10.00,
            organization=self.organization,
            branch=self.branch,
        )
        self.assertTrue(settings.auto_print_receipt)
        self.assertTrue(settings.show_customer_display)
