"""
Forms for Inventory module
"""

from django import forms
from apps.core.forms import UploadPolicyMixin
from apps.core.forms import TenantFormKwargsMixin
from .models import (
    Warehouse,
    ProductCategory,
    ProductBrand,
    UnitOfMeasure,
    Product,
    Service,
    ServiceCategory,
    StockAdjustment,
)


class WarehouseForm(UploadPolicyMixin, TenantFormKwargsMixin, forms.ModelForm):
    """Form for creating and updating warehouses."""

    class Meta:
        model = Warehouse
        fields = [
            "name",
            "code",
            "address",
            "phone",
            "email",
            "manager",
            "is_active",
            "is_central",
            "organization",
            "branch",
        ]
        widgets = {
            "address": forms.Textarea(attrs={"rows": 3}),
            "description": forms.Textarea(attrs={"rows": 3}),
        }


class ProductCategoryForm(TenantFormKwargsMixin, forms.ModelForm):
    """Form for creating and updating product categories."""

    class Meta:
        model = ProductCategory
        fields = [
            "name",
            "code",
            "description",
            "parent",
            "icon",
            "color",
            "is_active",
            "organization",
            "branch",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }


class ProductBrandForm(UploadPolicyMixin, TenantFormKwargsMixin, forms.ModelForm):
    """Form for creating and updating product brands."""

    class Meta:
        model = ProductBrand
        fields = ["name", "code", "logo", "website", "description", "is_active"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }


class UnitOfMeasureForm(forms.ModelForm):
    """Form for creating and updating units of measure."""

    class Meta:
        model = UnitOfMeasure
        fields = ["name", "code", "description", "is_active"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }


class ProductForm(UploadPolicyMixin, TenantFormKwargsMixin, forms.ModelForm):
    """Form for creating and updating products."""

    class Meta:
        model = Product
        fields = [
            "code",
            "sku",
            "barcode",
            "name",
            "description",
            "category",
            "brand",
            "product_type",
            "unit",
            "stock_type",
            "initial_stock",
            "current_stock",
            "minimum_stock",
            "maximum_stock",
            "purchase_price",
            "selling_price",
            "wholesale_price",
            "cost_price",
            "tax_rate",
            "is_taxable",
            "supplier_code",
            "warehouse",
            "location",
            "weight",
            "dimensions",
            "color",
            "model",
            "part_number",
            "is_serialized",
            "is_active",
            "is_for_sale",
            "is_for_purchase",
            "is_for_repair",
            "image",
            "tags",
            "organization",
            "branch",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "dimensions": forms.TextInput(attrs={"placeholder": "L x W x H in cm"}),
        }


class ServiceForm(TenantFormKwargsMixin, forms.ModelForm):
    """Form for creating and updating services."""

    class Meta:
        model = Service
        fields = [
            "code",
            "name",
            "description",
            "category",
            "service_type",
            "estimated_duration",
            "price",
            "cost",
            "is_taxable",
            "tax_rate",
            "is_active",
            "organization",
            "branch",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }


class StockAdjustmentForm(TenantFormKwargsMixin, forms.ModelForm):
    """Form for the stock adjustment header (reason and notes)."""

    class Meta:
        model = StockAdjustment
        fields = ["reason", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 3}),
        }


class StockAdjustmentItemForm(forms.Form):
    """Single-line stock correction: pick a product and its corrected stock."""

    product = forms.ModelChoiceField(
        queryset=Product.objects.none(),
        label="Product",
    )
    new_quantity = forms.DecimalField(
        min_value=0,
        max_digits=15,
        decimal_places=3,
        label="Counted Quantity",
    )
    unit_cost = forms.DecimalField(
        min_value=0,
        max_digits=15,
        decimal_places=2,
        required=False,
        label="Unit Cost",
        help_text="Defaults to the product cost price.",
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
        label="Notes",
    )

    def __init__(self, *args, organization=None, branch=None, **kwargs):
        super().__init__(*args, **kwargs)
        if organization:
            self.fields["product"].queryset = Product.objects.filter(
                organization=organization, branch=branch
            ).order_by("code")


class ServiceCategoryForm(TenantFormKwargsMixin, forms.ModelForm):
    """Form for creating and updating service categories."""

    class Meta:
        model = ServiceCategory
        fields = [
            "name",
            "code",
            "description",
            "parent",
            "is_active",
            "organization",
            "branch",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }
