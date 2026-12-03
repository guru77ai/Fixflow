"""
API Views for POS module
"""
import uuid as uuid_lib
from decimal import Decimal

from rest_framework import viewsets, filters, status as drf_status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from .models import (
    PaymentMethod, CashRegister, Sale, SaleItem, SalePayment,
    Receipt, Refund, RefundItem, POSSession, POSSettings
)
from .serializers import (
    PaymentMethodSerializer, CashRegisterSerializer, SaleSerializer,
    SaleItemSerializer, SalePaymentSerializer, ReceiptSerializer,
    RefundSerializer, RefundItemSerializer, POSSessionSerializer,
    POSSettingsSerializer
)
from .services import SaleService, EDITABLE_SALE_STATUSES
from apps.core.pagination import StandardResultsSetPagination
from apps.core.api_mixins import TenantScopedMixin


class PaymentMethodViewSet(viewsets.ReadOnlyModelViewSet):
    """Global reference data - read-only"""
    queryset = PaymentMethod.objects.all()
    serializer_class = PaymentMethodSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['is_active']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['name', 'code', 'sequence']
    pagination_class = StandardResultsSetPagination


class CashRegisterViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""
    queryset = CashRegister.objects.all()
    serializer_class = CashRegisterSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['is_active', 'is_open']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['name', 'code', 'current_balance']
    pagination_class = StandardResultsSetPagination
    
    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())


def _validate_parent_sale(view, sale):
    """Ensure the parent sale belongs to the request tenant."""
    if sale.organization_id != view.get_organization().pk:
        raise PermissionDenied('Object does not belong to current organization')
    if sale.branch_id != view.get_branch().pk:
        raise PermissionDenied('Object does not belong to current branch')
    return sale


class SaleViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""
    queryset = Sale.objects.all()
    serializer_class = SaleSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'payment_status', 'sale_type', 'customer', 'cash_register']
    search_fields = ['sale_number', 'customer__first_name', 'customer__last_name', 'notes']
    ordering_fields = ['sale_number', 'sale_date', 'total_amount']
    pagination_class = StandardResultsSetPagination
    
    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

    def perform_create(self, serializer):
        status = serializer.validated_data.get('status', 'draft')
        if status not in EDITABLE_SALE_STATUSES:
            raise ValidationError(
                'Sales must be created as draft or quotation; confirm them via the confirm action.'
            )
        serializer.save(
            organization=self.get_organization(),
            branch=self.get_branch(),
            sold_by=self.request.user if self.request.user.is_authenticated else None,
            payment_status='pending',
        )

    def perform_update(self, serializer):
        if serializer.instance.status not in EDITABLE_SALE_STATUSES:
            raise PermissionDenied('Finalized sales cannot be modified.')
        serializer.save()

    def perform_destroy(self, instance):
        if instance.status not in EDITABLE_SALE_STATUSES:
            raise PermissionDenied('Finalized sales cannot be deleted.')
        instance.delete()

    @action(detail=True, methods=['post'])
    def confirm(self, request, pk=None):
        """Confirm a draft/quotation sale and record stock movements."""
        sale = self.get_object()
        try:
            sale = SaleService.confirm_sale(
                sale, performed_by=request.user if request.user.is_authenticated else None
            )
        except ValidationError as exc:
            return Response({'error': exc.detail}, status=drf_status.HTTP_400_BAD_REQUEST)
        serializer = SaleSerializer(sale, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def items(self, request, pk=None):
        sale = self.get_object()
        items = sale.items.all()
        serializer = SaleItemSerializer(items, many=True, context={'request': request})
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def payments(self, request, pk=None):
        sale = self.get_object()
        payments = sale.payments.all()
        serializer = SalePaymentSerializer(payments, many=True, context={'request': request})
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def receipt(self, request, pk=None):
        sale = self.get_object()
        try:
            receipt = sale.receipt
            serializer = ReceiptSerializer(receipt, context={'request': request})
            return Response(serializer.data)
        except Receipt.DoesNotExist:
            return Response({'error': 'No receipt found for this sale'}, status=404)


class SaleItemViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped through sale parent"""

    queryset = SaleItem.objects.all()
    parent_field = 'sale'

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

    def perform_create(self, serializer):
        sale = _validate_parent_sale(self, serializer.validated_data['sale'])
        if sale.status not in EDITABLE_SALE_STATUSES:
            raise PermissionDenied('Items can only be added to draft or quotation sales.')
        serializer.save()

    def perform_update(self, serializer):
        _validate_parent_sale(self, serializer.instance.sale)
        if serializer.instance.sale.status not in EDITABLE_SALE_STATUSES:
            raise PermissionDenied('Items of finalized sales cannot be modified.')
        serializer.save()

    def perform_destroy(self, instance):
        if instance.sale.status not in EDITABLE_SALE_STATUSES:
            raise PermissionDenied('Items of finalized sales cannot be removed.')
        instance.delete()

    serializer_class = SaleItemSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['sale', 'product', 'service']
    ordering_fields = ['quantity', 'unit_price', 'total_price']
    pagination_class = StandardResultsSetPagination


class SalePaymentViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped through sale parent"""

    queryset = SalePayment.objects.all()
    parent_field = 'sale'

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

    serializer_class = SalePaymentSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['sale', 'payment_method', 'payment_date']
    ordering_fields = ['amount', 'payment_date', 'created_at']
    pagination_class = StandardResultsSetPagination

    def perform_create(self, serializer):
        _validate_parent_sale(self, serializer.validated_data['sale'])
        serializer.save(
            status='completed',
            processed_by=self.request.user if self.request.user.is_authenticated else None,
        )

    def perform_update(self, serializer):
        _validate_parent_sale(self, serializer.instance.sale)
        serializer.save(status='completed')


class ReceiptViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""
    queryset = Receipt.objects.all()
    serializer_class = ReceiptSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['sale', 'receipt_type', 'email_sent']
    search_fields = ['receipt_number', 'sale__sale_number']
    ordering_fields = ['receipt_number', 'uploaded_at', 'created_at']
    pagination_class = StandardResultsSetPagination
    
    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())


class RefundViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""
    queryset = Refund.objects.all()
    serializer_class = RefundSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'refund_type', 'sale', 'customer', 'refund_date']
    search_fields = ['refund_number', 'sale__sale_number', 'customer__first_name', 'customer__last_name']
    ordering_fields = ['refund_number', 'refund_date', 'total_amount']
    pagination_class = StandardResultsSetPagination
    
    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

    def perform_create(self, serializer):
        sale = _validate_parent_sale(self, serializer.validated_data['sale'])
        amount = serializer.validated_data.get('amount')
        from django.db.models import Sum
        already_refunded = sale.refunds.exclude(
            status='rejected'
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0')
        if amount is None or amount <= 0:
            raise ValidationError('Refund amount must be positive.')
        if already_refunded + amount > sale.amount_paid:
            raise ValidationError(
                'Refund exceeds the paid amount eligible for refund.'
            )
        count = sale.refunds.count() + 1
        refund_number = f'RF-{sale.sale_number}-{count:02d}'
        if Refund.objects.filter(refund_number=refund_number).exists():
            refund_number = f"RF-{sale.sale_number}-{uuid_lib.uuid4().hex[:8].upper()}"
        serializer.save(refund_number=refund_number)

    def perform_update(self, serializer):
        _validate_parent_sale(self, serializer.instance.sale)
        serializer.save()

    @action(detail=True, methods=['get'])
    def items(self, request, pk=None):
        refund = self.get_object()
        items = refund.items.all()
        serializer = RefundItemSerializer(items, many=True, context={'request': request})
        return Response(serializer.data)


class RefundItemViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped through refund parent"""

    parent_field = 'refund'

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

        queryset = RefundItem.objects.all()
    serializer_class = RefundItemSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['refund', 'sale_item', 'product']
    ordering_fields = ['quantity', 'unit_price', 'total_price']
    pagination_class = StandardResultsSetPagination


class POSSessionViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""
    queryset = POSSession.objects.all()
    serializer_class = POSSessionSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['cash_register', 'user', 'status', 'start_time', 'end_time']
    search_fields = ['session_number']
    ordering_fields = ['session_number', 'start_time', 'end_time']
    pagination_class = StandardResultsSetPagination
    
    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())


class POSSettingsViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""
    queryset = POSSettings.objects.all()
    serializer_class = POSSettingsSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    ordering_fields = ['default_receipt_type', 'auto_print_receipt']
    pagination_class = StandardResultsSetPagination
    
    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())
