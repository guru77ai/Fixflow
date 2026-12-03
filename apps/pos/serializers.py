"""
Serializers for POS module.

Writable relations use PrimaryKeyRelatedField (validated existence); tenant
scoping and protected-field handling are enforced in the viewsets/services.
"""
from rest_framework import serializers

from apps.accounts.models import User
from apps.crm.models import Customer
from apps.inventory.models import Product, Service
from .models import (
    PaymentMethod, CashRegister, Sale, SaleItem, SalePayment,
    Receipt, Refund, RefundItem, POSSession, POSSettings
)


class PaymentMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentMethod
        fields = '__all__'


class CashRegisterSerializer(serializers.ModelSerializer):
    class Meta:
        model = CashRegister
        fields = '__all__'
        read_only_fields = ('uuid', 'created_at', 'updated_at')


class SaleSerializer(serializers.ModelSerializer):
    customer = serializers.CharField(source='customer.full_name', read_only=True)
    customer_id = serializers.PrimaryKeyRelatedField(
        source='customer', queryset=Customer.objects.all(),
        required=False, allow_null=True,
    )
    cash_register = serializers.CharField(source='cash_register.name', read_only=True)
    cash_register_id = serializers.PrimaryKeyRelatedField(
        source='cash_register', queryset=CashRegister.objects.all(),
        required=False, allow_null=True,
    )
    technician = serializers.CharField(source='technician.get_full_name', read_only=True)
    technician_id = serializers.PrimaryKeyRelatedField(
        source='technician', queryset=User.objects.all(),
        required=False, allow_null=True,
    )

    class Meta:
        model = Sale
        fields = '__all__'
        read_only_fields = (
            'uuid', 'created_at', 'updated_at', 'sale_number', 'subtotal',
            'total_amount', 'tax_amount', 'amount_paid', 'balance',
            'payment_status', 'organization', 'branch', 'sold_by', 'invoice',
            'invoice_number',
        )


class SaleItemSerializer(serializers.ModelSerializer):
    sale = serializers.CharField(source='sale.sale_number', read_only=True)
    sale_id = serializers.PrimaryKeyRelatedField(
        source='sale', queryset=Sale.objects.all(),
    )
    product = serializers.CharField(source='product.name', read_only=True)
    product_id = serializers.PrimaryKeyRelatedField(
        source='product', queryset=Product.objects.all(),
        required=False, allow_null=True,
    )
    service = serializers.CharField(source='service.name', read_only=True)
    service_id = serializers.PrimaryKeyRelatedField(
        source='service', queryset=Service.objects.all(),
        required=False, allow_null=True,
    )

    class Meta:
        model = SaleItem
        fields = '__all__'
        read_only_fields = ('uuid', 'total_price', 'tax_amount')

    def validate(self, attrs):
        product = attrs.get('product')
        service = attrs.get('service')
        if product is not None:
            attrs['product_name'] = product.name
            attrs['product_code'] = product.code
        elif service is not None:
            attrs['product_name'] = service.name
        quantity = attrs.get('quantity')
        if quantity is not None and quantity <= 0:
            raise serializers.ValidationError('Quantity must be positive.')
        return attrs


class SalePaymentSerializer(serializers.ModelSerializer):
    sale = serializers.CharField(source='sale.sale_number', read_only=True)
    sale_id = serializers.PrimaryKeyRelatedField(
        source='sale', queryset=Sale.objects.all(),
    )
    payment_method = PaymentMethodSerializer(read_only=True)
    payment_method_id = serializers.PrimaryKeyRelatedField(
        source='payment_method', queryset=PaymentMethod.objects.all(),
        required=False, allow_null=True,
    )
    processed_by = serializers.CharField(source='processed_by.get_full_name', read_only=True)

    class Meta:
        model = SalePayment
        fields = '__all__'
        read_only_fields = ('uuid', 'created_at', 'status', 'processed_by')

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError('Payment amount must be positive.')
        return value


class ReceiptSerializer(serializers.ModelSerializer):
    sale = serializers.CharField(source='sale.sale_number', read_only=True)
    sale_id = serializers.PrimaryKeyRelatedField(
        source='sale', queryset=Sale.objects.all(),
    )
    customer = serializers.CharField(source='customer.full_name', read_only=True)
    customer_id = serializers.PrimaryKeyRelatedField(
        source='customer', queryset=Customer.objects.all(),
        required=False, allow_null=True,
    )
    created_by = serializers.CharField(source='created_by.get_full_name', read_only=True)

    class Meta:
        model = Receipt
        fields = '__all__'
        read_only_fields = ('uuid', 'created_at')


class RefundSerializer(serializers.ModelSerializer):
    sale = serializers.CharField(source='sale.sale_number', read_only=True)
    sale_id = serializers.PrimaryKeyRelatedField(
        source='sale', queryset=Sale.objects.all(),
    )
    customer = serializers.CharField(source='customer.full_name', read_only=True)
    customer_id = serializers.PrimaryKeyRelatedField(
        source='customer', queryset=Customer.objects.all(),
        required=False, allow_null=True,
    )
    processed_by = serializers.CharField(source='processed_by.get_full_name', read_only=True)
    approved_by = serializers.CharField(source='approved_by.get_full_name', read_only=True)

    class Meta:
        model = Refund
        fields = '__all__'
        read_only_fields = (
            'uuid', 'created_at', 'updated_at', 'refund_number', 'status',
        )


class RefundItemSerializer(serializers.ModelSerializer):
    refund = serializers.CharField(source='refund.refund_number', read_only=True)
    refund_id = serializers.PrimaryKeyRelatedField(
        source='refund', queryset=Refund.objects.all(),
    )
    sale_item = serializers.CharField(source='sale_item.pk', read_only=True)
    sale_item_id = serializers.PrimaryKeyRelatedField(
        source='sale_item', queryset=SaleItem.objects.all(),
        required=False, allow_null=True,
    )
    product = serializers.CharField(source='product.name', read_only=True)
    product_id = serializers.PrimaryKeyRelatedField(
        source='product', queryset=Product.objects.all(),
        required=False, allow_null=True,
    )

    class Meta:
        model = RefundItem
        fields = '__all__'
        read_only_fields = ('uuid',)


class POSSessionSerializer(serializers.ModelSerializer):
    cash_register = CashRegisterSerializer(read_only=True)
    cash_register_id = serializers.PrimaryKeyRelatedField(
        source='cash_register', queryset=CashRegister.objects.all(),
    )
    user = serializers.CharField(source='user.get_full_name', read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(
        source='user', queryset=User.objects.all(),
    )

    class Meta:
        model = POSSession
        fields = '__all__'
        read_only_fields = ('uuid', 'created_at', 'updated_at', 'session_number')


class POSSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = POSSettings
        fields = '__all__'
        read_only_fields = ('uuid',)
