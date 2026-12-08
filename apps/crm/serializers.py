"""
Serializers for CRM module
"""
from rest_framework import serializers
from .models import (
    Customer, Device, CustomerType, CustomerSource, CustomerGroup,
    DeviceBrand, DeviceModel, DeviceCategory, CustomerCommunication,
    CustomerDocument
)


class OrgScopedFKValidationMixin:
    """Validates that writable FK values belong to the request organization."""

    org_scoped_fk_models = {}

    def _resolve_fk_value(self, field, value):
        if isinstance(value, dict):
            model = self.org_scoped_fk_models.get(field)
            if model is None:
                return None
            return model._default_manager.filter(pk=value.get('uuid')).first()
        return value

    def validate_org_scoped_fks(self, attrs, fields):
        request = self.context.get('request')
        organization = getattr(request, 'organization', None) if request else None
        if organization is None:
            return attrs
        for field in fields:
            value = self._resolve_fk_value(field, attrs.get(field))
            org_id = getattr(value, 'organization_id', None)
            if org_id is not None and org_id != organization.pk:
                raise serializers.ValidationError(
                    {field: 'Related object belongs to a different organization.'}
                )
        return attrs


class CustomerTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerType
        fields = '__all__'


class CustomerSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerSource
        fields = '__all__'


class CustomerGroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerGroup
        fields = '__all__'


class DeviceCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = DeviceCategory
        fields = '__all__'


class DeviceBrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeviceBrand
        fields = '__all__'


class DeviceModelSerializer(serializers.ModelSerializer):
    brand = DeviceBrandSerializer(read_only=True)
    brand_id = serializers.UUIDField(source='brand.uuid', write_only=True, required=False)

    class Meta:
        model = DeviceModel
        fields = '__all__'


class CustomerSerializer(OrgScopedFKValidationMixin, serializers.ModelSerializer):
    org_scoped_fk_models = {
        'customer_type': CustomerType,
        'customer_group': CustomerGroup,
        'referred_by': Customer,
    }
    customer_type = CustomerTypeSerializer(read_only=True)
    customer_type_id = serializers.UUIDField(
        source='customer_type.uuid', write_only=True, required=False
    )
    source = CustomerSourceSerializer(read_only=True)
    source_id = serializers.UUIDField(source='source.uuid', write_only=True, required=False)
    group = CustomerGroupSerializer(read_only=True)
    group_id = serializers.UUIDField(source='group.uuid', write_only=True, required=False)

    class Meta:
        model = Customer
        fields = '__all__'
        read_only_fields = ('uuid', 'created_at', 'updated_at', 'customer_number')

    def validate(self, attrs):
        return self.validate_org_scoped_fks(
            attrs, ('customer_type', 'customer_group', 'referred_by')
        )


class DeviceSerializer(OrgScopedFKValidationMixin, serializers.ModelSerializer):
    org_scoped_fk_models = {
        'customer': Customer,
        'brand': DeviceBrand,
        'model': DeviceModel,
    }
    customer = CustomerSerializer(read_only=True)
    customer_id = serializers.UUIDField(source='customer.uuid', write_only=True, required=False)
    category = DeviceCategorySerializer(read_only=True)
    category_id = serializers.UUIDField(source='category.uuid', write_only=True, required=False)
    brand = DeviceBrandSerializer(read_only=True)
    brand_id = serializers.UUIDField(source='brand.uuid', write_only=True, required=False)
    model = DeviceModelSerializer(read_only=True)
    model_id = serializers.UUIDField(source='model.uuid', write_only=True, required=False)

    class Meta:
        model = Device
        fields = '__all__'
        read_only_fields = ('uuid', 'created_at', 'updated_at', 'device_number')

    def _flatten_fk_uuids(self, validated_data):
        for key in ('customer', 'brand', 'model', 'category'):
            value = validated_data.get(key)
            if isinstance(value, dict):
                validated_data[f'{key}_id'] = value.get('uuid')
                del validated_data[key]

    def create(self, validated_data):
        self._flatten_fk_uuids(validated_data)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        self._flatten_fk_uuids(validated_data)
        return super().update(instance, validated_data)

    def validate(self, attrs):
        return self.validate_org_scoped_fks(attrs, ('customer', 'brand', 'model'))


class CustomerCommunicationSerializer(serializers.ModelSerializer):
    customer = CustomerSerializer(read_only=True)
    customer_id = serializers.UUIDField(source='customer.uuid', write_only=True)
    created_by = serializers.CharField(source='created_by.get_full_name', read_only=True)

    class Meta:
        model = CustomerCommunication
        fields = '__all__'
        read_only_fields = ('uuid', 'created_at', 'updated_at')


class CustomerDocumentSerializer(serializers.ModelSerializer):
    customer = CustomerSerializer(read_only=True)
    customer_id = serializers.UUIDField(source='customer.uuid', write_only=True)
    uploaded_by = serializers.CharField(source='uploaded_by.get_full_name', read_only=True)

    class Meta:
        model = CustomerDocument
        fields = '__all__'
        read_only_fields = ('uuid', 'uploaded_at')
