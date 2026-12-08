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
            'cash_register': register.pk,
            'sale_type': 'retail',
        }
        form = SaleForm(data=data, organization=self.organization, branch=self.branch)
        self.assertTrue(form.is_valid())

    def test_sale_form_ignores_posted_money_fields(self):
        register = CashRegister.objects.create(
            name='Register 1', code='REG001',
            organization=self.organization, branch=self.branch,
        )
        data = {
            'cash_register': register.pk,
            'sale_type': 'retail',
            'subtotal': 100.00,
            'total_amount': 110.00,
            'amount_paid': 999.00,
            'payment_status': 'paid',
        }
        form = SaleForm(data=data, organization=self.organization, branch=self.branch)
        self.assertTrue(form.is_valid())
        self.assertNotIn('subtotal', form.cleaned_data)
        self.assertNotIn('total_amount', form.cleaned_data)
        self.assertNotIn('payment_status', form.cleaned_data)

    def test_sale_form_excludes_server_controlled_fields(self):
        form = SaleForm()
        self.assertNotIn('sold_by', form.fields)
        self.assertNotIn('sale_number', form.fields)
        self.assertNotIn('status', form.fields)
        self.assertNotIn('subtotal', form.fields)
        self.assertNotIn('discount', form.fields)
        self.assertNotIn('tax_amount', form.fields)
        self.assertNotIn('total_amount', form.fields)
        self.assertNotIn('amount_paid', form.fields)
        self.assertNotIn('balance', form.fields)
        self.assertNotIn('payment_status', form.fields)

    def test_sale_form_scopes_cash_register_to_branch(self):
        other_branch_register = CashRegister.objects.create(
            name='Other branch register', code='REG002',
            organization=self.organization, branch=self.other_branch,
        )
        form = SaleForm(organization=self.organization, branch=self.branch)
        self.assertNotIn(other_branch_register.pk, form.fields['cash_register'].queryset)
