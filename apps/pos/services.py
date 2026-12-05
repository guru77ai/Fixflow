"""
Services for POS module.

Money, payment state, and stock are server-authoritative:
- Sale totals are recalculated from line items; client-submitted totals are
  ignored (sale-level discount is accepted but validated).
- Payment status is derived only from SalePayment records created through
  add_payment(); clients cannot set paid/partial/pending directly.
- Sale numbers are generated server-side; the database unique constraint on
  sale_number plus a retry loop makes concurrent creation safe.
- Confirming a sale records a StockMovement ('out', reference_type='sale')
  per product line and decrements product stock atomically and idempotently.
"""
import logging
import uuid

from django.core.exceptions import ObjectDoesNotExist
from django.db import connection, transaction, IntegrityError
from django.utils import timezone
from decimal import Decimal
from rest_framework.exceptions import ValidationError

from .models import (
    Sale,
    SaleItem,
    SalePayment,
    Receipt,
    CashRegister,
    POSSession,
)

logger = logging.getLogger('apps.pos')

# Sales in these states can still be modified (items added/changed).
EDITABLE_SALE_STATUSES = frozenset({'draft', 'quotation'})
# Sales in these states have left the draft stage and their stock is moved.
STOCK_OUT_SALE_STATUSES = frozenset({'confirmed', 'completed'})


class SaleService:
    """Service class for sale operations."""

    @staticmethod
    def create_sale(data, organization, branch, created_by=None):
        """Create a new sale with server-authoritative totals and payments."""
        last_error = None
        for _attempt in range(5):
            try:
                with transaction.atomic():
                    return SaleService._create_sale_locked(
                        data, organization, branch, created_by
                    )
            except IntegrityError as exc:
                last_error = exc
        logger.error(
            'Sale number generation failed after retries: %s', last_error
        )
        raise ValidationError(
            'Could not allocate a unique sale number; please retry.'
        )

    @staticmethod
    def _create_sale_locked(data, organization, branch, created_by=None):
        from apps.crm.models import Customer

        sale_number = data.get('sale_number')
        if sale_number:
            raise ValidationError(
                'sale_number is generated server-side and cannot be set by clients.'
            )
        sale_number = SaleService.generate_sale_number(organization, branch)

        customer = None
        if data.get('customer_id'):
            try:
                customer = Customer.objects.get(
                    id=data['customer_id'], organization=organization
                )
            except Customer.DoesNotExist:
                raise ValidationError('Unknown customer for this organization.')

        cash_register = None
        if data.get('cash_register_id'):
            try:
                cash_register = CashRegister.objects.get(
                    id=data['cash_register_id'], organization=organization
                )
            except CashRegister.DoesNotExist:
                raise ValidationError('Unknown cash register for this organization.')
            if cash_register.branch_id and cash_register.branch_id != branch.pk:
                raise ValidationError(
                    'Cash register does not belong to the current branch.'
                )

        status = data.get('status', 'draft')
        if status not in {choice[0] for choice in Sale.SALE_STATUS_CHOICES}:
            raise ValidationError('Invalid sale status.')

        sale_data = {
            'organization': organization,
            'branch': branch,
            'sale_number': sale_number,
            'sale_type': data.get('sale_type', 'retail'),
            'status': status,
            'customer': customer,
            'cash_register': cash_register,
            'subtotal': Decimal('0'),
            'discount': Decimal('0'),
            'tax_amount': Decimal('0'),
            'total_amount': Decimal('0'),
            'amount_paid': Decimal('0'),
            'balance': Decimal('0'),
            'payment_method_id': data.get('payment_method_id'),
            'payment_reference': data.get('payment_reference'),
            'payment_status': 'pending',
            'is_credit': data.get('is_credit', False),
            'credit_days': data.get('credit_days', 0),
            'due_date': data.get('due_date'),
            'is_invoice': data.get('is_invoice', False),
            'invoice_number': data.get('invoice_number'),
            'sold_by': created_by,
            'notes': data.get('notes'),
        }

        sale = Sale.objects.create(**sale_data)

        items_data = data.get('items') or []
        for item_data in items_data:
            SaleService._create_item(sale, item_data, created_by=created_by)

        SaleService._apply_sale_level_discount(sale, data.get('discount'))
        SaleService.calculate_totals(sale)

        payments_data = data.get('payments') or []
        for payment_data in payments_data:
            SaleService.add_payment(sale, payment_data, created_by=created_by)
        SaleService.update_payment_status(sale)

        # Create receipt
        Receipt.objects.create(
            organization=organization,
            branch=branch,
            sale=sale,
            receipt_number=SaleService.generate_receipt_number(organization, branch, sale_number),
            receipt_type=data.get('receipt_type', 'thermal')
        )

        # Create invoice if requested
        if data.get('is_invoice', False):
            from apps.financial.services import InvoiceService
            invoice_data = {
                'invoice_type_id': data.get('invoice_type_id'),
                'status_id': data.get('invoice_status_id'),
                'customer_id': data.get('customer_id'),
                'reference': f'Sale: {sale_number}',
                'reference_type': 'sale',
                'subtotal': sale.subtotal,
                'discount': sale.discount,
                'tax_amount': sale.tax_amount,
                'total_amount': sale.total_amount,
                'amount_paid': sale.amount_paid,
                'balance': sale.balance,
                'payment_status': sale.payment_status,
                'due_date': data.get('due_date'),
                'payment_method_id': data.get('payment_method_id'),
                'payment_reference': data.get('payment_reference'),
                'notes': data.get('notes'),
            }
            invoice = InvoiceService.create_invoice(
                data=invoice_data,
                organization=organization,
                branch=branch,
                created_by=created_by
            )

            # Link invoice to sale
            sale.invoice = invoice
            sale.invoice_number = invoice.invoice_number
            sale.save(update_fields=['invoice', 'invoice_number', 'updated_at'])

        # Sales created directly in a stock-moving state take stock immediately.
        if sale.status in STOCK_OUT_SALE_STATUSES:
            SaleService.record_stock_out(sale, performed_by=created_by)

        return sale

    @staticmethod
    def _apply_sale_level_discount(sale, discount_value):
        """Accept a client-provided sale-level discount, validated server-side."""
        from django.db.models import Sum

        try:
            discount = Decimal(str(discount_value if discount_value is not None else 0))
        except (ValueError, TypeError):
            raise ValidationError('Invalid discount value.')
        if discount < 0:
            raise ValidationError('Discount cannot be negative.')
        gross = sale.items.aggregate(total=Sum('total_price'))['total'] or Decimal('0')
        if discount > gross:
            raise ValidationError('Discount cannot exceed the sale subtotal.')
        sale.discount = discount
        sale.save(update_fields=['discount', 'updated_at'])

    @staticmethod
    def generate_sale_number(organization, branch):
        """Generate the next sale number for the organization/branch/day."""
        org_code = organization.code if organization else 'ORG'
        branch_code = branch.code if branch else 'BR'
        date_str = timezone.now().strftime('%Y%m%d')
        prefix = f"{org_code}-{branch_code}-{date_str}"

        if connection.vendor == 'postgresql':
            with connection.cursor() as cursor:
                cursor.execute(
                    'SELECT pg_advisory_xact_lock(hashtext(%s))', [prefix]
                )

        sequence_numbers = []
        for sale_number in Sale.objects.filter(
            sale_number__startswith=prefix
        ).values_list('sale_number', flat=True):
            tail = sale_number.rsplit('-', 1)[-1]
            if tail.isdigit():
                sequence_numbers.append(int(tail))

        seq = max(sequence_numbers) + 1 if sequence_numbers else 1
        return f"{prefix}-{seq:04d}"

    @staticmethod
    def generate_receipt_number(organization, branch, sale_number):
        """Generate a unique receipt number."""
        return f"R-{sale_number}"

    @staticmethod
    def _get_item_product(sale, data):
        from apps.inventory.models import Product, Service

        product = None
        service = None
        if data.get('product_id'):
            try:
                product = Product.objects.get(
                    id=data['product_id'], organization=sale.organization
                )
            except Product.DoesNotExist:
                raise ValidationError(
                    'Unknown product for this organization.'
                )
        elif data.get('service_id'):
            try:
                service = Service.objects.get(
                    id=data['service_id'], organization=sale.organization
                )
            except ObjectDoesNotExist:
                raise ValidationError('Unknown service for this organization.')
        return product, service

    @staticmethod
    def add_item(sale, data, created_by=None):
        """Add an item to an editable sale with server-computed line totals."""
        if sale.status not in EDITABLE_SALE_STATUSES:
            raise ValidationError(
                'Items can only be added to draft or quotation sales.'
            )
        return SaleService._create_item(sale, data, created_by=created_by)

    @staticmethod
    def _create_item(sale, data, created_by=None):
        product, service = SaleService._get_item_product(sale, data)

        def _decimal(value, default):
            if value is None or value == '':
                return Decimal(default)
            try:
                return Decimal(str(value))
            except (ValueError, TypeError):
                raise ValidationError('Invalid quantity, price, discount, or tax rate.')

        quantity = _decimal(data.get('quantity', 1), '1')
        unit_price = _decimal(data.get('unit_price', 0), '0')
        discount = _decimal(data.get('discount', 0), '0')
        tax_rate = _decimal(data.get('tax_rate', 0), '0')

        if quantity <= 0:
            raise ValidationError('Quantity must be positive.')
        if unit_price < 0 or discount < 0 or tax_rate < 0:
            raise ValidationError('Price, discount, and tax rate cannot be negative.')
        if discount > quantity * unit_price:
            raise ValidationError('Discount cannot exceed the line total.')

        product_name = data.get('product_name')
        product_code = data.get('product_code')
        if product is not None:
            product_name = product.name
            product_code = product.code
        elif service is not None:
            product_name = service.name
            product_code = getattr(service, 'code', None)

        sale_item = SaleItem.objects.create(
            sale=sale,
            product=product,
            service=service,
            product_name=product_name,
            product_code=product_code,
            quantity=quantity,
            unit_price=unit_price,
            discount=discount,
            tax_rate=tax_rate,
            serial_number=data.get('serial_number'),
            notes=data.get('notes')
        )

        # Recalculate sale totals
        SaleService.calculate_totals(sale)

        return sale_item

    @staticmethod
    def calculate_totals(sale):
        """Recalculate and persist sale totals from line items (authoritative)."""
        from django.db.models import Sum

        aggregates = sale.items.aggregate(
            gross=Sum('total_price'),
            discounts=Sum('discount'),
            tax=Sum('tax_amount'),
        )
        gross = aggregates['gross'] or Decimal('0')
        item_discounts = aggregates['discounts'] or Decimal('0')
        items_tax = aggregates['tax'] or Decimal('0')

        sale.subtotal = gross - item_discounts
        sale.tax_amount = items_tax
        sale.total_amount = sale.subtotal - sale.discount + items_tax
        sale.balance = sale.total_amount - sale.amount_paid
        sale.save()
        return sale

    @staticmethod
    def add_payment(sale, data, created_by=None):
        """Record a payment against a sale and recompute payment status."""
        try:
            amount = Decimal(str(data.get('amount', 0) or 0))
        except (ValueError, TypeError):
            raise ValidationError('Invalid payment amount.')
        if amount <= 0:
            raise ValidationError('Payment amount must be positive.')

        payment = SalePayment.objects.create(
            sale=sale,
            payment_method_id=data.get('payment_method_id'),
            amount=amount,
            reference=data.get('reference'),
            transaction_id=data.get('transaction_id'),
            status='completed',
            processed_by=created_by,
            notes=data.get('notes')
        )

        # Update sale payment status
        SaleService.update_payment_status(sale)

        return payment

    @staticmethod
    def update_payment_status(sale):
        """Derive amount_paid/balance/payment_status from payment records."""
        from django.db.models import Sum

        total_paid = sale.payments.aggregate(total=Sum('amount'))['total'] or Decimal('0')
        sale.amount_paid = total_paid
        sale.balance = sale.total_amount - total_paid

        if sale.balance <= 0:
            sale.payment_status = 'paid'
        elif sale.amount_paid > 0:
            sale.payment_status = 'partial'
        else:
            sale.payment_status = 'pending'

        sale.save()
        return sale

    @staticmethod
    def confirm_sale(sale, performed_by=None):
        """
        Move an editable sale to 'confirmed' and record stock movements.

        Idempotent: confirming an already-stocked sale (confirmed/completed)
        is a no-op, and stock movements are recorded only once per sale.
        """
        if sale.status in STOCK_OUT_SALE_STATUSES:
            return sale
        with transaction.atomic():
            if sale.status not in EDITABLE_SALE_STATUSES:
                raise ValidationError(
                    'Only draft or quotation sales can be confirmed.'
                )
            SaleService.record_stock_out(sale, performed_by=performed_by)
            sale.status = 'confirmed'
            sale.save(update_fields=['status', 'updated_at'])

        SaleService._record_financial_audit(
            sale,
            performed_by,
            operation='sale',
            notes='Sale confirmed; stock movements recorded',
        )
        return sale

    @staticmethod
    def record_stock_out(sale, performed_by=None):
        """
        Record StockMovement rows ('out', reference_type='sale') for every
        product line and decrement product stock atomically.

        Idempotent: skips processing when movements already exist for the
        sale number, so retries never double-decrement stock.
        """
        from apps.inventory.models import Product, StockMovement

        with transaction.atomic():
            already_recorded = StockMovement.objects.filter(
                organization=sale.organization,
                movement_type='out',
                reference_type='sale',
                reference_number=sale.sale_number,
            ).exists()
            if already_recorded:
                return sale

            for item in sale.items.select_related('product'):
                product = item.product
                if product is None:
                    continue
                product = Product.objects.select_for_update().get(pk=product.pk)
                if product.current_stock < item.quantity:
                    raise ValidationError(
                        f'Insufficient stock for {product.name}.'
                    )
                # The StockMovement post_save signal (apps/inventory/signals.py)
                # applies the stock change; keeping a single source of truth
                # inside this transaction keeps movement and stock atomic.
                StockMovement.objects.create(
                    organization=sale.organization,
                    branch=sale.branch,
                    product=product,
                    movement_type='out',
                    reference_type='sale',
                    reference_number=sale.sale_number,
                    quantity=item.quantity,
                    unit_cost=product.cost_price,
                    total_cost=product.cost_price * item.quantity,
                    performed_by=performed_by,
                )
                SaleService._record_audit(
                    'stock_movement',
                    performed_by,
                    entity=None,
                    entity_type='StockMovement',
                    organization=sale.organization,
                    branch=sale.branch,
                    new_values={
                        'product': str(product.pk),
                        'quantity': str(item.quantity),
                        'reference_number': sale.sale_number,
                    },
                    notes=f'Stock out for sale {sale.sale_number}',
                )
        return sale

    @staticmethod
    def _record_audit(action, user, **kwargs):
        try:
            from apps.audit_logs.services import AuditLogService
            AuditLogService.record(action, user, **kwargs)
        except Exception:
            logger.exception('POS audit logging failed (action=%s)', action)

    @staticmethod
    def _record_financial_audit(sale, user, *, operation, notes):
        try:
            from apps.audit_logs.services import AuditLogService
            AuditLogService.record_financial(
                operation,
                user,
                amount=sale.total_amount,
                currency=getattr(sale, 'currency', 'DZD'),
                reference=sale.sale_number,
                related_entity_type='Sale',
                related_entity_id=sale.pk,
                organization=sale.organization,
                branch=sale.branch,
                notes=notes,
            )
        except Exception:
            logger.exception('POS financial audit logging failed (%s)', operation)

    @staticmethod
    def get_sales_by_date(organization, branch=None, start_date=None, end_date=None):
        """Get sales by date range."""
        queryset = Sale.objects.filter(organization=organization)

        if branch:
            queryset = queryset.filter(branch=branch)

        if start_date:
            queryset = queryset.filter(created_at__gte=start_date)

        if end_date:
            queryset = queryset.filter(created_at__lte=end_date)

        return queryset.order_by('-created_at')

    @staticmethod
    def get_sales_by_customer(customer):
        """Get all sales for a customer."""
        return Sale.objects.filter(customer=customer).order_by('-created_at')

    @staticmethod
    def get_sales_by_status(status, organization, branch=None):
        """Get sales by status."""
        queryset = Sale.objects.filter(
            organization=organization,
            status=status
        )
        if branch:
            queryset = queryset.filter(branch=branch)
        return queryset.order_by('-created_at')


class CashRegisterService:
    """Service class for cash register operations."""

    @staticmethod
    def open_register(cash_register, initial_amount, opened_by):
        """Open a cash register."""
        cash_register.is_open = True
        cash_register.opened_at = timezone.now()
        cash_register.opened_by = opened_by
        cash_register.initial_amount = initial_amount
        cash_register.current_amount = initial_amount
        cash_register.save()

        return cash_register

    @staticmethod
    def close_register(cash_register, closed_by):
        """Close a cash register."""
        cash_register.is_open = False
        cash_register.closed_at = timezone.now()
        cash_register.closed_by = closed_by
        cash_register.save()

        return cash_register

    @staticmethod
    def get_open_registers(organization, branch=None):
        """Get all open cash registers."""
        queryset = CashRegister.objects.filter(
            organization=organization,
            is_open=True
        )
        if branch:
            queryset = queryset.filter(branch=branch)
        return queryset


class POSSessionService:
    """Service class for POS session operations."""

    @staticmethod
    def create_session(user, cash_register, initial_amount):
        """Create a new POS session."""
        session = POSSession.objects.create(
            organization=cash_register.organization,
            branch=cash_register.branch,
            user=user,
            cash_register=cash_register,
            session_key=str(uuid.uuid4()),
            initial_amount=initial_amount,
            final_amount=initial_amount
        )

        return session

    @staticmethod
    def end_session(session, final_amount):
        """End a POS session."""
        session.ended_at = timezone.now()
        session.final_amount = final_amount
        session.is_active = False
        session.save()

        return session
