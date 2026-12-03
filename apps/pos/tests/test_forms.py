"""
Tests for POS forms.
"""
from django.test import TestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.pos.forms import SaleForm, CashRegisterForm, PaymentMethodForm
from apps.pos.models import CashRegister


class TestPaymentMethodForm(TestCase):

    def test_payment_method_form_valid_data(self):
        data = {
            'name': 'Cash',
            'code': 'CASH',
            'description': 'Cash payment',
            'is_active': True,
        }
        form = PaymentMethodForm(data=data)
        self.assertTrue(form.is_valid())


class TestCashRegisterForm(TenantTestCaseMixin, TestCase):

    def test_cash_register_form_valid_data(self):
        data = {
            'name': 'Register 1',
            'code': 'REG001',
            'is_active': True,
        }
        form = CashRegisterForm(data=data, organization=self.organization, branch=self.branch)
        self.assertTrue(form.is_valid())

    def test_cash_register_form_saves_with_tenant_context(self):
        data = {
            'name': 'Register 1',
            'code': 'REG001',
        }
        form = CashRegisterForm(data=data, organization=self.organization, branch=self.branch)
        self.assertTrue(form.is_valid())
        register = form.save()
        self.assertEqual(register.organization, self.organization)
        self.assertEqual(register.branch, self.branch)


class TestSaleForm(TenantTestCaseMixin, TestCase):

    def test_sale_form_valid_data(self):
        register = CashRegister.objects.create(
            name='Register 1', code='REG001',
            organization=self.organization, branch=self.branch,
        )
        data = {
            'sale_number': 'SALE001',
            'cash_register': register.pk,
            'subtotal': 100.00,
            'tax_amount': 10.00,
            'discount': 0.00,
            'total_amount': 110.00,
        }
        form = SaleForm(data=data, organization=self.organization, branch=self.branch)
        self.assertTrue(form.is_valid())

    def test_sale_form_excludes_server_controlled_fields(self):
        form = SaleForm()
        self.assertNotIn('sold_by', form.fields)
