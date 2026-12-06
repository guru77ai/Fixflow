"""
API Views for Inventory module
"""

from rest_framework import viewsets, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from .models import (
    Warehouse,
    ProductCategory,
    ProductBrand,
    UnitOfMeasure,
    Product,
    ProductSerialNumber,
    StockMovement,
    StockTransfer,
    StockTransferItem,
    StockAdjustment,
    StockAdjustmentItem,
    Service,
    ServiceCategory,
)
from .serializers import (
    WarehouseSerializer,
    ProductCategorySerializer,
    ProductBrandSerializer,
    UnitOfMeasureSerializer,
    ProductSerializer,
    ProductSerialNumberSerializer,
    StockMovementSerializer,
    StockTransferSerializer,
    StockTransferItemSerializer,
    StockAdjustmentSerializer,
    StockAdjustmentItemSerializer,
    ServiceSerializer,
    ServiceCategorySerializer,
)
from apps.core.pagination import StandardResultsSetPagination
from apps.core.api_mixins import TenantScopedMixin


class WarehouseViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""

    queryset = Warehouse.objects.all()
    serializer_class = WarehouseSerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["is_active"]
    search_fields = ["name", "code", "manager__first_name", "manager__last_name"]
    ordering_fields = ["name", "code"]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())


class ProductCategoryViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""

    queryset = ProductCategory.objects.all()
    serializer_class = ProductCategorySerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["parent", "is_active"]
    search_fields = ["name", "code", "description"]
    ordering_fields = ["name", "code"]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())


class ProductBrandViewSet(viewsets.ReadOnlyModelViewSet):
    """Global reference data - read-only"""

    queryset = ProductBrand.objects.all()
    serializer_class = ProductBrandSerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["is_active"]
    search_fields = ["name", "code", "description", "website"]
    ordering_fields = ["name", "code"]
    pagination_class = StandardResultsSetPagination


class UnitOfMeasureViewSet(viewsets.ReadOnlyModelViewSet):
    """Global reference data - read-only"""

    queryset = UnitOfMeasure.objects.all()
    serializer_class = UnitOfMeasureSerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["is_active"]
    search_fields = ["name", "code"]
    ordering_fields = ["name", "code"]
    pagination_class = StandardResultsSetPagination


class ProductViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""

    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["category", "brand", "unit", "is_active"]
    search_fields = ["sku", "name", "barcode", "description"]
    ordering_fields = ["sku", "name", "selling_price", "current_stock"]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

    @action(detail=True, methods=["get"])
    def stock(self, request, pk=None):
        product = self.get_object()
        data = {
            "current_stock": product.current_stock,
            "minimum_stock": product.minimum_stock,
            "maximum_stock": product.maximum_stock,
            "is_below_minimum": product.current_stock < product.minimum_stock,
            "stock_movements": StockMovementSerializer(
                product.stock_movements.all().order_by("-created_at")[:10],
                many=True,
                context={"request": request},
            ).data,
        }
        return Response(data)

    @action(detail=True, methods=["get"])
    def serial_numbers(self, request, pk=None):
        product = self.get_object()
        serial_numbers = product.serial_numbers.all()
        serializer = ProductSerialNumberSerializer(
            serial_numbers, many=True, context={"request": request}
        )
        return Response(serializer.data)


class ProductSerialNumberViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""

    queryset = ProductSerialNumber.objects.all()
    serializer_class = ProductSerialNumberSerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["product", "status", "purchase_date"]
    search_fields = ["serial_number", "product__name", "product__sku"]
    ordering_fields = ["serial_number", "purchase_date"]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())


class StockMovementViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""

    queryset = StockMovement.objects.all()
    serializer_class = StockMovementSerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["product", "movement_type"]
    search_fields = ["product__name", "product__sku", "notes"]
    ordering_fields = ["created_at"]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())


class StockTransferViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""

    queryset = StockTransfer.objects.all()
    serializer_class = StockTransferSerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["status", "transfer_date"]
    search_fields = ["transfer_number", "notes"]
    ordering_fields = ["transfer_number", "transfer_date", "created_at"]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

    @action(detail=True, methods=["get"])
    def items(self, request, pk=None):
        transfer = self.get_object()
        items = transfer.items.all()
        serializer = StockTransferItemSerializer(
            items, many=True, context={"request": request}
        )
        return Response(serializer.data)


class StockTransferItemViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped through stock_transfer parent"""

    queryset = StockTransferItem.objects.all()

    parent_field = "stock_transfer"

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

    serializer_class = StockTransferItemSerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["transfer", "product"]
    ordering_fields = ["quantity"]
    pagination_class = StandardResultsSetPagination


class StockAdjustmentViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""

    queryset = StockAdjustment.objects.all()
    serializer_class = StockAdjustmentSerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = []
    search_fields = ["adjustment_number", "notes"]
    ordering_fields = ["adjustment_number", "created_at"]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

    @action(detail=True, methods=["get"])
    def items(self, request, pk=None):
        adjustment = self.get_object()
        items = adjustment.items.all()
        serializer = StockAdjustmentItemSerializer(
            items, many=True, context={"request": request}
        )
        return Response(serializer.data)


class StockAdjustmentItemViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped through stock_adjustment parent"""

    queryset = StockAdjustmentItem.objects.all()

    parent_field = "stock_adjustment"

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())

    serializer_class = StockAdjustmentItemSerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["adjustment", "product"]
    ordering_fields = []
    pagination_class = StandardResultsSetPagination


class ServiceCategoryViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""

    queryset = ServiceCategory.objects.all()
    serializer_class = ServiceCategorySerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["parent", "is_active"]
    search_fields = ["name", "code", "description"]
    ordering_fields = ["name", "code"]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())


class ServiceViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    """Tenant-scoped: filtered by organization and branch"""

    queryset = Service.objects.all()
    serializer_class = ServiceSerializer
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    filterset_fields = ["category", "is_active"]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "price"]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return self.filter_by_tenant(super().get_queryset())
