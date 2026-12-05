"""
Regression tests for server-authoritative sale totals, atomic sale numbering,
and stock movement recording (Phase 4 / F-20, F-21, F-22).
"""
import uuid as uuid_lib
from decimal import Decimal

from django.db import IntegrityError
from django.db.models import Sum as models_sum
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.test import APITestCase

from apps.core.tests.utils import (
    TenantTestCaseMixin,
    create_branch,
    create_membership,
    create_organization,
    create_user,
)
from apps.inventory.models import Product, StockMovement
from apps.pos.models import Sale, SaleItem
from apps.pos.services import SaleService


def make_product(organization, branch, code=None, current_stock=100, cost_price='5.00'):
    from apps.inventory.models import ProductCategory

    category = ProductCategory.objects.get_or_create(
        name='Electronics', code='ELEC',
        defaults={'organization': organization, 'branch': branch},
    )[0]
    return Product.objects.create(
        code=code or f'P-{uuid_lib.uuid4().hex[:10]}',
        name='Widget',
        category=category,
        organization=organization,
        branch=branch,
        current_stock=Decimal(current_stock),
        cost_price=Decimal(cost_price),
        selling_price=Decimal('10.00'),
    )


class SaleTotalsTests(TenantTestCaseMixin, TestCase):
    """F-20: client-submitted totals must never be trusted."""

    def setUp(self):
        super().setUp()
        self.product = make_product(self.organization, self.branch)

    def _sale_payload(self, **overrides):
        payload = {
            'items': [
                {
                    'product_id': str(self.product.pk),
                    'quantity': 2,
                    'unit_price': '10.00',
                    'discount': '2.00',
                    'tax_rate': '10',
                }
            ],
            # Client tries to forge money values
            'subtotal': '1.00',
            'tax_amount': '999.00',
            'total_amount': '0.01',
            'amount_paid': '500.00',
            'balance': '-499.99',
            'payment_status': 'paid',
            'discount': '1.00',
        }
        payload.update(overrides)
        return payload

    def test_totals_are_recalculated_from_line_items(self):
        sale = SaleService.create_sale(
            self._sale_payload(), self.organization, self.branch, self.user
        )
        # line: 2 * 10.00 = 20.00 gross, 2.00 line discount, 10% tax on 20.00 = 2.00
        self.assertEqual(sale.subtotal, Decimal('18.00'))
        self.assertEqual(sale.tax_amount, Decimal('2.00'))
        self.assertEqual(sale.total_amount, Decimal('19.00'))  # 18 - 1 sale discount + 2 tax

    def test_client_cannot_set_payment_status_or_paid_amount(self):
        sale = SaleService.create_sale(
            self._sale_payload(), self.organization, self.branch, self.user
        )
        self.assertEqual(sale.payment_status, 'pending')
        self.assertEqual(sale.amount_paid, Decimal('0'))
        self.assertEqual(sale.balance, sale.total_amount)

    def test_payments_derive_payment_status(self):
        payload = self._sale_payload(payments=[{'amount': '9.50'}])
        sale = SaleService.create_sale(
            payload, self.organization, self.branch, self.user
        )
        self.assertEqual(sale.amount_paid, Decimal('9.50'))
        self.assertEqual(sale.payment_status, 'partial')
        self.assertEqual(sale.balance, Decimal('9.50'))

        payload = self._sale_payload(payments=[{'amount': '19.00'}])
        sale = SaleService.create_sale(
            payload, self.organization, self.branch, self.user
        )
        self.assertEqual(sale.payment_status, 'paid')
        self.assertEqual(sale.balance, Decimal('0'))

    def test_non_positive_payment_amount_is_rejected(self):
        with self.assertRaises(DRFValidationError):
            SaleService.create_sale(
                self._sale_payload(payments=[{'amount': '-5'}]),
                self.organization, self.branch, self.user
            )

    def test_discount_cannot_exceed_subtotal(self):
        with self.assertRaises(DRFValidationError):
            SaleService.create_sale(
                self._sale_payload(discount='100.00'),
                self.organization, self.branch, self.user
            )

    def test_non_positive_quantity_is_rejected(self):
        payload = self._sale_payload()
        payload['items'][0]['quantity'] = 0
        with self.assertRaises(DRFValidationError):
            SaleService.create_sale(
                payload, self.organization, self.branch, self.user
            )

    def test_line_discount_cannot_exceed_line_total(self):
        payload = self._sale_payload()
        payload['items'][0]['discount'] = '999.00'
        with self.assertRaises(DRFValidationError):
            SaleService.create_sale(
                payload, self.organization, self.branch, self.user
            )

    def test_client_cannot_set_sale_number(self):
        with self.assertRaises(DRFValidationError):
            SaleService.create_sale(
                self._sale_payload(sale_number='FORGED-0001'),
                self.organization, self.branch, self.user
            )

    def test_product_must_belong_to_organization(self):
        payload = self._sale_payload()
        payload['items'][0]['product_id'] = str(self.other_branch.pk)
        other_product = make_product(self.other_organization, self.other_branch)
        payload['items'][0]['product_id'] = str(other_product.pk)
        with self.assertRaises(DRFValidationError):
            SaleService.create_sale(
                payload, self.organization, self.branch, self.user
            )


class SaleNumberingTests(TenantTestCaseMixin, TestCase):
    """F-21: unique, server-generated sale numbers under concurrency."""

    def test_numbers_increment_per_day_and_branch(self):
        SaleService.create_sale(
            {'items': []}, self.organization, self.branch, self.user
        )
        SaleService.create_sale(
            {'items': []}, self.organization, self.branch, self.user
        )
        numbers = list(
            Sale.objects.filter(organization=self.organization)
            .values_list('sale_number', flat=True)
        )
        self.assertEqual(len(numbers), 2)
        self.assertEqual(len(set(numbers)), 2)


class SaleNumberConcurrencyTests(TransactionTestCase):
    """Phase 12: sale numbering must hold under real concurrent transactions.

    Uses TransactionTestCase so fixtures are committed and visible to the
    worker threads' separate database connections.
    """

    def setUp(self):
        self.user = create_user(email='admin@example.com', username='admin')
        self.organization = create_organization()
        self.branch = create_branch(self.organization)
        create_membership(self.user, self.organization, is_admin=True)

    def test_concurrent_creation_yields_unique_numbers(self):
        import concurrent.futures

        from django.db import close_old_connections, connection

        if connection.vendor != 'postgresql':
            self.skipTest(
                'Parallel write transactions require PostgreSQL; SQLite locks the test database.'
            )

        def create(_):
            try:
                return SaleService.create_sale(
                    {'items': []}, self.organization, self.branch, self.user
                )
            finally:
                close_old_connections()

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            sales = list(pool.map(create, range(12)))

        numbers = [s.sale_number for s in sales]
        self.assertEqual(len(numbers), 12)
        self.assertEqual(len(set(numbers)), 12)
        self.assertEqual(Sale.objects.count(), 12)


class SaleStockTests(TenantTestCaseMixin, TestCase):
    """F-22: confirming a sale moves stock atomically and idempotently."""

    def setUp(self):
        super().setUp()
        self.product = make_product(
            self.organization, self.branch, current_stock=10
        )

    def _payload(self, quantity=3):
        return {
            'items': [
                {
                    'product_id': str(self.product.pk),
                    'quantity': quantity,
                    'unit_price': '10.00',
                }
            ],
            'status': 'draft',
        }

    def test_draft_sale_does_not_touch_stock(self):
        SaleService.create_sale(
            self._payload(), self.organization, self.branch, self.user
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, Decimal('10'))
        self.assertFalse(
            StockMovement.objects.filter(reference_type='sale').exists()
        )

    def test_confirm_records_stock_out_and_decrements_stock(self):
        sale = SaleService.create_sale(
            self._payload(quantity=3), self.organization, self.branch, self.user
        )
        SaleService.confirm_sale(sale, performed_by=self.user)

        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, Decimal('7'))
        movement = StockMovement.objects.get(
            reference_type='sale', reference_number=sale.sale_number
        )
        self.assertEqual(movement.movement_type, 'out')
        self.assertEqual(movement.quantity, Decimal('3'))
        self.assertEqual(movement.organization, self.organization)

    def test_confirm_is_idempotent(self):
        sale = SaleService.create_sale(
            self._payload(quantity=3), self.organization, self.branch, self.user
        )
        SaleService.confirm_sale(sale, performed_by=self.user)
        SaleService.confirm_sale(sale, performed_by=self.user)

        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, Decimal('7'))
        self.assertEqual(
            StockMovement.objects.filter(
                reference_type='sale', reference_number=sale.sale_number
            ).count(),
            1,
        )

    def test_insufficient_stock_blocks_confirmation(self):
        sale = SaleService.create_sale(
            self._payload(quantity=50), self.organization, self.branch, self.user
        )
        with self.assertRaises(DRFValidationError):
            SaleService.confirm_sale(sale, performed_by=self.user)
        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, Decimal('10'))
        sale.refresh_from_db()
        self.assertEqual(sale.status, 'draft')
        self.assertFalse(StockMovement.objects.filter(reference_type='sale').exists())

    def test_sale_created_in_confirmed_status_moves_stock(self):
        payload = self._payload(quantity=2)
        payload['status'] = 'confirmed'
        SaleService.create_sale(payload, self.organization, self.branch, self.user)
        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, Decimal('8'))


class SaleAPITests(TenantTestCaseMixin, APITestCase):
    """API write boundaries: totals read-only, finalized sales immutable."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)
        self.product = make_product(self.organization, self.branch)
        self.sale = SaleService.create_sale(
            {
                'items': [
                    {
                        'product_id': str(self.product.pk),
                        'quantity': 1,
                        'unit_price': '10.00',
                    }
                ],
            },
            self.organization,
            self.branch,
            self.user,
        )

    def _headers(self):
        return {
            'HTTP_X_ORGANIZATION_ID': str(self.organization.pk),
            'HTTP_X_BRANCH_ID': str(self.branch.pk),
        }

    def test_sale_create_ignores_client_total_and_sets_tenant(self):
        url = reverse('sale-list')
        payload = {
            'total_amount': '0.01',
            'payment_status': 'paid',
            'amount_paid': '1000.00',
            'status': 'draft',
            'items': [],
        }
        response = self.client.post(url, payload, format='json', **self._headers())
        self.assertIn(response.status_code, (200, 201))
        sale = Sale.objects.exclude(pk=self.sale.pk).order_by('-created_at').first()
        self.assertIsNotNone(sale)
        self.assertEqual(sale.organization, self.organization)
        self.assertEqual(sale.branch, self.branch)
        self.assertEqual(sale.total_amount, Decimal('0'))
        self.assertEqual(sale.payment_status, 'pending')
        self.assertEqual(sale.sold_by, self.user)

    def test_sale_create_rejects_non_draft_status(self):
        url = reverse('sale-list')
        response = self.client.post(
            url, {'status': 'confirmed'}, format='json', **self._headers()
        )
        self.assertEqual(response.status_code, 400)

    def test_finalized_sale_cannot_be_updated_or_deleted(self):
        SaleService.confirm_sale(self.sale, performed_by=self.user)
        url = reverse('sale-detail', args=[self.sale.pk])
        response = self.client.patch(url, {'notes': 'tamper'}, format='json', **self._headers())
        self.assertEqual(response.status_code, 403)
        response = self.client.delete(url, **self._headers())
        self.assertEqual(response.status_code, 403)

    def test_confirm_action_moves_stock(self):
        url = reverse('sale-confirm', args=[self.sale.pk])
        response = self.client.post(url, **self._headers())
        self.assertEqual(response.status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, Decimal('99'))

    def test_sale_item_cannot_reference_cross_tenant_sale(self):
        other_sale = SaleService.create_sale(
            {'items': []}, self.other_organization, self.other_branch,
            self.other_user,
        )
        url = reverse('saleitem-list')
        response = self.client.post(
            url,
            {
                'sale_id': str(other_sale.pk),
                'product_name': 'X',
                'quantity': '1',
                'unit_price': '5.00',
            },
            format='json',
            **self._headers(),
        )
        self.assertIn(response.status_code, (400, 403))

    def test_items_cannot_be_added_to_finalized_sale_via_api(self):
        SaleService.confirm_sale(self.sale, performed_by=self.user)
        url = reverse('saleitem-list')
        response = self.client.post(
            url,
            {
                'sale_id': str(self.sale.pk),
                'product_name': 'X',
                'quantity': '1',
                'unit_price': '5.00',
            },
            format='json',
            **self._headers(),
        )
        self.assertEqual(response.status_code, 403)

    def test_sale_item_computed_fields_are_read_only(self):
        url = reverse('saleitem-list')
        response = self.client.post(
            url,
            {
                'sale_id': str(self.sale.pk),
                'product_name': 'Forged',
                'quantity': '2',
                'unit_price': '10.00',
                'total_price': '0.01',
                'tax_amount': '999',
            },
            format='json',
            **self._headers(),
        )
        self.assertIn(response.status_code, (200, 201))
        item = SaleItem.objects.order_by('-created_at').first()
        self.assertEqual(item.total_price, Decimal('20.00'))

    def test_payment_with_non_positive_amount_is_rejected(self):
        url = reverse('salepayment-list')
        response = self.client.post(
            url,
            {
                'sale_id': str(self.sale.pk),
                'amount': '-1.00',
            },
            format='json',
            **self._headers(),
        )
        self.assertEqual(response.status_code, 400)


class DatabaseInvariantTests(TenantTestCaseMixin, TestCase):
    """Phase 12: transaction rollback, oversell prevention, uniqueness."""

    def setUp(self):
        super().setUp()
        self.product = make_product(
            self.organization, self.branch, current_stock=5
        )

    def _create_draft_sale(self, quantity=2):
        return SaleService.create_sale(
            {
                'items': [
                    {
                        'product_id': str(self.product.pk),
                        'quantity': quantity,
                        'unit_price': '10.00',
                    }
                ],
            },
            self.organization,
            self.branch,
            self.user,
        )

    def test_failed_confirmation_rolls_back_completely(self):
        sale = self._create_draft_sale(quantity=10)
        self.product.current_stock = Decimal('5')
        self.product.save(update_fields=['current_stock'])

        with self.assertRaises(DRFValidationError):
            SaleService.confirm_sale(sale, performed_by=self.user)

        sale.refresh_from_db()
        self.assertEqual(sale.status, 'draft')
        self.assertEqual(StockMovement.objects.filter(reference_number=sale.sale_number).count(), 0)
        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, Decimal('5'))

    def test_oversell_is_rejected(self):
        sale = self._create_draft_sale(quantity=6)
        self.product.current_stock = Decimal('5')
        self.product.save(update_fields=['current_stock'])

        with self.assertRaises(DRFValidationError):
            SaleService.record_stock_out(sale, performed_by=self.user)

        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, Decimal('5'))

    def test_sale_number_is_database_unique(self):
        sale = self._create_draft_sale()
        duplicate = Sale(
            organization=self.organization,
            branch=self.branch,
            sale_number=sale.sale_number,
            subtotal=Decimal('1.00'),
            tax_amount=Decimal('0.00'),
            total_amount=Decimal('1.00'),
        )
        with self.assertRaises(IntegrityError):
            duplicate.save()

    def test_concurrent_stock_decrement_never_oversells(self):
        """
        Two parallel confirmations of different sales for the same product
        must not oversell. Requires real row-level locking (PostgreSQL);
        SQLite serializes writers, so the invariant holds trivially there.
        """
        from decimal import Decimal as D
        import threading

        sale_a = self._create_draft_sale(quantity=3)
        sale_b = self._create_draft_sale(quantity=3)
        self.product.current_stock = D('5')
        self.product.save(update_fields=['current_stock'])

        errors = []
        barrier = threading.Barrier(2)

        def confirm(target_sale):
            try:
                barrier.wait(timeout=10)
                SaleService.confirm_sale(target_sale, performed_by=self.user)
            except Exception as exc:
                errors.append(exc)

        thread_a = threading.Thread(target=confirm, args=(sale_a,))
        thread_b = threading.Thread(target=confirm, args=(sale_b,))
        thread_a.start()
        thread_b.start()
        thread_a.join(timeout=30)
        thread_b.join(timeout=30)

        self.product.refresh_from_db()
        total_out = StockMovement.objects.filter(
            product=self.product, movement_type='out'
        ).aggregate(total=models_sum('quantity'))['total'] or D('0')
        self.assertLessEqual(total_out, D('5'))
        self.assertEqual(self.product.current_stock, D('5') - total_out)
        self.assertGreaterEqual(len(errors), 1)
