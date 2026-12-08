"""
API Views for CRM module
"""
from rest_framework import viewsets, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from .models import (
    Customer, Device, CustomerType, CustomerSource, CustomerGroup,
    DeviceBrand, DeviceModel, DeviceCategory, CustomerCommunication,
    CustomerDocument
)
from .serializers import (
    CustomerSerializer, DeviceSerializer, CustomerTypeSerializer,
    CustomerSourceSerializer, CustomerGroupSerializer, DeviceBrandSerializer,
    DeviceModelSerializer, DeviceCategorySerializer,
    CustomerCommunicationSerializer, CustomerDocumentSerializer
)
from apps.core.pagination import StandardResultsSetPagination
from apps.core.api_mixins import OrganizationContextAPIMixin, TenantScopedMixin


class CustomerTypeViewSet(OrganizationContextAPIMixin, viewsets.ReadOnlyModelViewSet):
    """Organization-scoped reference data - read-only"""
    queryset = CustomerType.objects.all()
    serializer_class = CustomerTypeSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['is_active']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['name', 'code']
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.queryset.filter(organization=self.get_organization())


class CustomerSourceViewSet(viewsets.ReadOnlyModelViewSet):
    """Global reference data - read-only"""
    queryset = CustomerSource.objects.all()
    serializer_class = CustomerSourceSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['is_active']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['name', 'code']
    pagination_class = StandardResultsSetPagination


class CustomerGroupViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""
    queryset = CustomerGroup.objects.all()
    serializer_class = CustomerGroupSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['is_active']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['name', 'code']
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())


class DeviceCategoryViewSet(viewsets.ReadOnlyModelViewSet):
    """Global reference data - read-only"""
    queryset = DeviceCategory.objects.all()
    serializer_class = DeviceCategorySerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['is_active']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['name', 'code']
    pagination_class = StandardResultsSetPagination


class DeviceBrandViewSet(OrganizationContextAPIMixin, viewsets.ReadOnlyModelViewSet):
    """Organization-scoped reference data - read-only"""
    queryset = DeviceBrand.objects.all()
    serializer_class = DeviceBrandSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['is_active']
    search_fields = ['name', 'code', 'description', 'website']
    ordering_fields = ['name', 'code']
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.queryset.filter(organization=self.get_organization())


class DeviceModelViewSet(OrganizationContextAPIMixin, viewsets.ReadOnlyModelViewSet):
    """Organization-scoped reference data - read-only"""
    queryset = DeviceModel.objects.all()
    serializer_class = DeviceModelSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['brand', 'is_active']
    search_fields = ['name', 'code']
    ordering_fields = ['name', 'code']
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.queryset.filter(organization=self.get_organization())


class CustomerViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'customer_type', 'source', 'customer_group']
    search_fields = ['first_name', 'last_name', 'email', 'phone', 'tax_id']
    ordering_fields = ['first_name', 'last_name', 'created_at']
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

    @action(detail=True, methods=['get'])
    def stats(self, request, pk=None):
        customer = self.get_object()
        data = {
            'total_devices': customer.devices.count(),
            'total_repairs': customer.repair_orders.count(),
            'total_invoices': customer.invoices.count(),
            'total_payments': customer.payments.count(),
            'total_spent': sum(invoice.total_amount or 0 for invoice in customer.invoices.all()),
            'balance': customer.balance or 0,
        }
        return Response(data)

    @action(detail=True, methods=['get'])
    def devices(self, request, pk=None):
        customer = self.get_object()
        devices = customer.devices.all()
        serializer = DeviceSerializer(devices, many=True, context={'request': request})
        return Response(serializer.data)


class DeviceViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""
    queryset = Device.objects.all()
    serializer_class = DeviceSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'category', 'brand', 'model']
    search_fields = ['name', 'serial_number', 'customer__first_name', 'customer__last_name']
    ordering_fields = ['name', 'serial_number', 'created_at']
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

    @action(detail=True, methods=['get'])
    def repairs(self, request, pk=None):
        device = self.get_object()
        repairs = device.repair_orders.all()
        from apps.repair.serializers import RepairOrderSerializer
        serializer = RepairOrderSerializer(repairs, many=True, context={'request': request})
        return Response(serializer.data)


class CustomerCommunicationViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""
    queryset = CustomerCommunication.objects.all()
    serializer_class = CustomerCommunicationSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['customer', 'communication_type']
    search_fields = ['customer__first_name', 'customer__last_name', 'subject', 'message']
    ordering_fields = ['created_at']
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())


class CustomerDocumentViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""
    queryset = CustomerDocument.objects.all()
    serializer_class = CustomerDocumentSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['customer', 'document_type']
    search_fields = ['customer__first_name', 'customer__last_name', 'description']
    ordering_fields = []
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())
