"""
Tests for POS frontend views.
"""
from django.test import TestCase
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.models import Customer
from apps.pos.models import CashRegister, Sale


class POSViewsTestCase(TenantTestCaseMixin, TestCase):

    def setUp(self):
        self.login()

    def _make_sale(self, organization, branch, **kwargs):
        register = kwargs.pop('cash_register', None) or CashRegister.objects.create(
            name='Register 1', code='REG001',
            organization=organization, branch=branch,
        )
        customer = kwargs.pop('customer', None) or Customer.objects.create(
            first_name='John', last_name='Doe',
            organization=organization, branch=branch,
        )
        kwargs.setdefault('sale_number', 'SALE001')
        kwargs.setdefault('payment_status', 'paid')
        kwargs.setdefault('status', 'completed')
        return Sale.objects.create(
            customer=customer,
            cash_register=register,
            organization=organization,
            branch=branch,
            **kwargs,
        )


class AnonymousAccessTest(POSViewsTestCase):

    def test_sale_list_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('pos:sale_list'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)


class POSDashboardViewTest(POSViewsTestCase):

    def test_dashboard_renders(self):
        response = self.client.get(reverse('pos:dashboard'))
        self.assertEqual(response.status_code, 200)


class SaleViewsTest(POSViewsTestCase):

    def test_sale_list_view(self):
        self._make_sale(self.organization, self.branch)
        response = self.client.get(reverse('pos:sale_list'))
        self.assertEqual(response.status_code, 200)

    def test_sale_detail_view(self):
        sale = self._make_sale(self.organization, self.branch)
        response = self.client.get(reverse('pos:sale_detail', args=[sale.pk]))
        self.assertEqual(response.status_code, 200)

    def test_sale_detail_is_tenant_scoped(self):
        other_sale = self._make_sale(
            self.other_organization, self.other_branch,
            sale_number='SALE-OTHER',
        )
        response = self.client.get(reverse('pos:sale_detail', args=[other_sale.pk]))
        self.assertEqual(response.status_code, 404)

    def test_sale_create_view_renders(self):
        response = self.client.get(reverse('pos:sale_create'))
        self.assertEqual(response.status_code, 200)

    def test_sale_create_ignores_client_status_and_totals(self):
        register = CashRegister.objects.create(
            name='Register 1', code='REG001',
            organization=self.organization, branch=self.branch,
        )
        customer = Customer.objects.create(
            first_name='John', last_name='Doe',
            organization=self.organization, branch=self.branch,
        )
        response = self.client.post(
            reverse('pos:sale_create'),
            {
                'customer': customer.pk,
                'cash_register': register.pk,
                'sale_type': 'retail',
                'status': 'confirmed',
                'subtotal': '100.00',
                'total_amount': '999.99',
                'amount_paid': '999.99',
                'payment_status': 'refunded',
            },
        )
        self.assertEqual(response.status_code, 302)
        sale = Sale.objects.get(pk=response.url.rstrip('/').rsplit('/', 1)[-1])
        self.assertEqual(sale.status, 'draft')
        self.assertNotEqual(sale.payment_status, 'refunded')
        self.assertEqual(sale.total_amount, 0)
        self.assertEqual(sale.amount_paid, 0)
        self.assertTrue(sale.sale_number)
        self.assertNotEqual(sale.sale_number, '')

    def test_sale_create_updates_customer_purchases_atomically(self):
        register = CashRegister.objects.create(
            name='Register 1', code='REG001',
            organization=self.organization, branch=self.branch,
        )
        customer = Customer.objects.create(
            first_name='Jane', last_name='Roe',
            organization=self.organization, branch=self.branch,
            total_purchases=50,
        )
        self.client.post(
            reverse('pos:sale_create'),
            {
                'customer': customer.pk,
                'cash_register': register.pk,
                'sale_type': 'retail',
            },
        )
        customer.refresh_from_db()
        self.assertEqual(customer.total_purchases, 50)
