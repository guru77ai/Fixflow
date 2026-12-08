"""
Tests for the hardened InvoiceService used by the POS invoicing path.
"""
import uuid as uuid_lib
from decimal import Decimal

from django.test import TestCase
from rest_framework.exceptions import ValidationError

from apps.core.tests.utils import TenantTestCaseMixin
from apps.financial.models import Invoice, InvoiceStatus, InvoiceType
from apps.financial.services import InvoiceService


def make_customer(organization, branch, code=None):
    from apps.crm.models import Customer

    return Customer.objects.create(
        organization=organization,
        branch=branch,
        code=code or f'C-{uuid_lib.uuid4().hex[:8].upper()}',
        first_name='Jane',
        last_name='Smith',
    )


class InvoiceServiceTests(TenantTestCaseMixin, TestCase):

    def setUp(self):
        super().setUp()
        self.customer = make_customer(self.organization, self.branch)
        self.invoice_type = InvoiceType.objects.create(name='Sale', code='SALE')
        self.invoice_status = InvoiceStatus.objects.create(name='Pending', code='PEND')

    def _invoice_data(self, **overrides):
        data = {
            'reference': 'Sale: POS-1',
            'reference_type': 'sale',
            'invoice_type_id': self.invoice_type.pk,
            'status_id': self.invoice_status.pk,
            'subtotal': '100.00',
            'tax_amount': '19.00',
            'total_amount': '119.00',
        }
        data.update(overrides)
        return data

    def test_create_invoice_generates_sequential_numbers(self):
        first = InvoiceService.create_invoice(
            self._invoice_data(), self.organization, self.branch, self.user
        )
        second = InvoiceService.create_invoice(
            self._invoice_data(), self.organization, self.branch, self.user
        )
        prefix = f'{self.organization.code}-{self.branch.code}-'
        self.assertTrue(first.invoice_number.startswith(prefix))
        self.assertEqual(
            int(first.invoice_number.split('-')[-1]) + 1,
            int(second.invoice_number.split('-')[-1]),
        )

    def test_create_invoice_scopes_customer_to_organization(self):
        foreign_customer = make_customer(
            self.other_organization, self.other_branch
        )
        with self.assertRaises(ValidationError):
            InvoiceService.create_invoice(
                self._invoice_data(customer_id=foreign_customer.pk),
                self.organization,
                self.branch,
                self.user,
            )
        self.assertEqual(Invoice.objects.count(), 0)

    def test_create_invoice_scopes_supplier_to_organization(self):
        from apps.suppliers.models import Supplier

        foreign_supplier = Supplier.objects.create(
            organization=self.other_organization,
            branch=self.other_branch,
            code='FOREIGN',
            name='Foreign Supplier',
        )
        with self.assertRaises(ValidationError):
            InvoiceService.create_invoice(
                self._invoice_data(supplier_id=foreign_supplier.pk),
                self.organization,
                self.branch,
                self.user,
            )
        self.assertEqual(Invoice.objects.count(), 0)

    def test_create_invoice_requires_invoice_type(self):
        with self.assertRaises(ValidationError):
            InvoiceService.create_invoice(
                self._invoice_data(invoice_type_id=None),
                self.organization,
                self.branch,
                self.user,
            )

    def test_create_invoice_rejects_unknown_invoice_type(self):
        with self.assertRaises(ValidationError):
            InvoiceService.create_invoice(
                self._invoice_data(invoice_type_id=uuid_lib.uuid4()),
                self.organization,
                self.branch,
                self.user,
            )

    def test_create_invoice_requires_status(self):
        with self.assertRaises(ValidationError):
            InvoiceService.create_invoice(
                self._invoice_data(status_id=None),
                self.organization,
                self.branch,
                self.user,
            )

    def test_create_invoice_rejects_unknown_payment_method(self):
        with self.assertRaises(ValidationError):
            InvoiceService.create_invoice(
                self._invoice_data(payment_method_id=uuid_lib.uuid4()),
                self.organization,
                self.branch,
                self.user,
            )

    def test_pos_sale_with_is_invoice_creates_linked_invoice(self):
        from apps.pos.services import SaleService

        sale = SaleService.create_sale(
            {
                'customer_id': self.customer.pk,
                'status': 'confirmed',
                'is_invoice': True,
                'invoice_type_id': self.invoice_type.pk,
                'invoice_status_id': self.invoice_status.pk,
                'items': [
                    {
                        'product_id': self._product().pk,
                        'quantity': 1,
                        'unit_price': '10.00',
                    }
                ],
            },
            self.organization,
            self.branch,
            self.user,
        )
        self.assertIsNotNone(sale.invoice)
        self.assertEqual(sale.invoice_number, sale.invoice.invoice_number)
        self.assertEqual(sale.invoice.customer, self.customer)
        self.assertEqual(sale.invoice.organization, self.organization)
        self.assertEqual(sale.invoice.total_amount, Decimal('10.00'))

    def _product(self):
        from apps.inventory.models import Product, ProductCategory

        category = ProductCategory.objects.get_or_create(
            name='Electronics', code='ELEC',
            defaults={'organization': self.organization, 'branch': self.branch},
        )[0]
        return Product.objects.create(
            code=f'P-{uuid_lib.uuid4().hex[:10]}',
            name='Widget',
            category=category,
            organization=self.organization,
            branch=self.branch,
            current_stock=Decimal('100'),
            cost_price=Decimal('5.00'),
            selling_price=Decimal('10.00'),
        )
