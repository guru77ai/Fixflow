"""Services for Financial module"""
import logging
from decimal import Decimal

from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from .models import Invoice, InvoiceStatus, InvoiceType

logger = logging.getLogger('apps.financial')


class InvoiceService:
    """Invoice creation with org-scoped lookups and race-safe numbering."""

    @staticmethod
    def create_invoice(data, organization, branch, created_by=None):
        last_error = None
        for _attempt in range(5):
            try:
                with transaction.atomic():
                    return InvoiceService._create_invoice_locked(
                        data, organization, branch, created_by
                    )
            except IntegrityError as exc:
                last_error = exc
        logger.error('Invoice number generation failed after retries: %s', last_error)
        raise ValidationError(
            'Could not allocate a unique invoice number; please retry.'
        )

    @staticmethod
    def _create_invoice_locked(data, organization, branch, created_by=None):
        from apps.crm.models import Customer
        from apps.pos.models import PaymentMethod
        from apps.suppliers.models import Supplier

        customer = None
        if data.get('customer_id'):
            try:
                customer = Customer.objects.get(
                    id=data['customer_id'], organization=organization
                )
            except Customer.DoesNotExist:
                raise ValidationError('Unknown customer for this organization.')

        supplier = None
        if data.get('supplier_id'):
            try:
                supplier = Supplier.objects.get(
                    id=data['supplier_id'], organization=organization
                )
            except Supplier.DoesNotExist:
                raise ValidationError('Unknown supplier for this organization.')

        if not data.get('invoice_type_id'):
            raise ValidationError('Invoice type is required.')
        if not InvoiceType.objects.filter(pk=data['invoice_type_id']).exists():
            raise ValidationError('Unknown invoice type.')

        if not data.get('status_id'):
            raise ValidationError('Invoice status is required.')
        if not InvoiceStatus.objects.filter(pk=data['status_id']).exists():
            raise ValidationError('Unknown invoice status.')

        if data.get('payment_method_id') and not PaymentMethod.objects.filter(
            pk=data['payment_method_id']
        ).exists():
            raise ValidationError('Unknown payment method.')

        return Invoice.objects.create(
            organization=organization,
            branch=branch,
            invoice_number=InvoiceService.generate_invoice_number(organization, branch),
            invoice_type_id=data.get('invoice_type_id'),
            status_id=data.get('status_id'),
            customer=customer,
            supplier=supplier,
            reference=data.get('reference'),
            reference_type=data.get('reference_type'),
            subtotal=Decimal(data.get('subtotal', 0) or 0),
            discount=Decimal(data.get('discount', 0) or 0),
            tax_amount=Decimal(data.get('tax_amount', 0) or 0),
            total_amount=Decimal(data.get('total_amount', 0) or 0),
            amount_paid=Decimal(data.get('amount_paid', 0) or 0),
            balance=Decimal(data.get('balance', 0) or 0),
            payment_status=data.get('payment_status', 'pending'),
            due_date=data.get('due_date'),
            paid_date=data.get('paid_date'),
            payment_method_id=data.get('payment_method_id'),
            payment_reference=data.get('payment_reference'),
            is_recurring=data.get('is_recurring', False),
            recurring_frequency=data.get('recurring_frequency'),
            recurring_end_date=data.get('recurring_end_date'),
            terms=data.get('terms'),
            created_by=created_by,
            approved_by_id=data.get('approved_by_id'),
            notes=data.get('notes'),
        )

    @staticmethod
    def generate_invoice_number(organization, branch):
        from django.utils import timezone

        org_code = organization.code if organization else 'ORG'
        branch_code = branch.code if branch else 'BR'
        date_str = timezone.now().strftime('%Y%m%d')
        prefix = f'{org_code}-{branch_code}-{date_str}'
        last_inv = Invoice.objects.filter(
            invoice_number__startswith=prefix
        ).order_by('-invoice_number').first()
        seq = 1
        if last_inv:
            try:
                seq = int(last_inv.invoice_number.split('-')[-1]) + 1
            except ValueError:
                seq = 1
        return f'{prefix}-{seq:04d}'
