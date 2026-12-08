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
