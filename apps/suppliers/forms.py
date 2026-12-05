"""
Forms for Suppliers module
"""
from django import forms
from apps.core.forms import UploadPolicyMixin
from django.utils.translation import gettext_lazy as _
from .models import SupplierCategory, Supplier, SupplierContact, SupplierDocument


class SupplierCategoryForm(forms.ModelForm):
    """Form for creating and updating supplier categories."""
    
    class Meta:
        model = SupplierCategory
        fields = [
            'name', 'code', 'description',
            'is_active'
        ]
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
        }


class SupplierForm(forms.ModelForm):
    """Form for creating and updating suppliers."""
    
    country = forms.CharField(required=False)
    credit_limit = forms.DecimalField(required=False)
    status = forms.CharField(required=False)
    quality_rating = forms.IntegerField(required=False)
    delivery_rating = forms.IntegerField(required=False)
    
    class Meta:
        model = Supplier
        fields = [
            'code', 'name', 'company_name',
            'category', 'email', 'phone', 'mobile', 'website',
            'address_line_1', 'address_line_2', 'city', 'state', 'postal_code', 'country',
            'tax_id',
            'payment_terms', 'credit_limit',
            'status', 'quality_rating', 'delivery_rating',
            'account_manager', 'is_verified', 'is_preferred',
            'notes',
        ]
        widgets = {
            'address_line_1': forms.Textarea(attrs={'rows': 3}),
            'address_line_2': forms.Textarea(attrs={'rows': 3}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }


class SupplierContactForm(forms.ModelForm):
    """Form for creating and updating supplier contacts."""
    
    class Meta:
        model = SupplierContact
        fields = [
            'supplier', 'first_name', 'last_name', 'position',
            'email', 'phone', 'mobile',
            'is_primary', 'notes'
        ]
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3}),
        }


class SupplierDocumentForm(UploadPolicyMixin, forms.ModelForm):
    """Form for creating and updating supplier documents."""
    
    class Meta:
        model = SupplierDocument
        fields = [
            'supplier', 'document_type',
            'file', 'title', 'description',
            'expiry_date',
        ]
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'expiry_date': forms.DateInput(attrs={'type': 'date'}),
        }
