"""
Forms for the branches application.
"""
from django import forms
from django.utils.translation import gettext_lazy as _
from .models import Branch
from apps.core import tenant
from apps.organizations.models import Organization, OrganizationMembership


class BranchForm(forms.ModelForm):
    """
    Form for creating and editing branches.
    """
    organization = forms.ModelChoiceField(
        label=_('Organization'),
        queryset=None,
        widget=forms.Select(attrs={
            'class': 'form-select',
        })
    )
    code = forms.CharField(
        label=_('Branch Code'),
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': _('Branch Code'),
        })
    )
    name = forms.CharField(
        label=_('Name'),
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': _('Branch Name'),
        })
    )
    address = forms.CharField(
        label=_('Address'),
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'placeholder': _('Address'),
            'rows': 2,
        })
    )
    city = forms.CharField(
        label=_('City'),
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': _('City'),
        })
    )
    state = forms.CharField(
        label=_('State'),
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': _('State'),
        })
    )
    postal_code = forms.CharField(
        label=_('Postal Code'),
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': _('Postal Code'),
        })
    )
    country = forms.CharField(
        label=_('Country'),
        initial='Algeria',
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': _('Country'),
        })
    )
    phone = forms.CharField(
        label=_('Phone'),
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': _('Phone'),
        })
    )
    secondary_phone = forms.CharField(
        label=_('Secondary Phone'),
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': _('Secondary Phone'),
        })
    )
    email = forms.EmailField(
        label=_('Email'),
        required=False,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': _('Email'),
        })
    )
    website = forms.URLField(
        label=_('Website'),
        required=False,
        widget=forms.URLInput(attrs={
            'class': 'form-control',
            'placeholder': _('Website'),
        })
    )
    manager = forms.ModelChoiceField(
        label=_('Branch Manager'),
        queryset=None,
        required=False,
        widget=forms.Select(attrs={
            'class': 'form-select',
        })
    )
    is_main_branch = forms.BooleanField(
        label=_('Main Branch'),
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input',
        })
    )
    auto_generate_documents = forms.BooleanField(
        label=_('Auto Generate Documents'),
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input',
        })
    )
    notes = forms.CharField(
        label=_('Notes'),
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'placeholder': _('Notes'),
            'rows': 3,
        })
    )
    is_active = forms.BooleanField(
        label=_('Active'),
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input',
        })
    )
    
    class Meta:
        model = Branch
        fields = [
            'organization', 'code', 'name',
            'address', 'city', 'state', 'postal_code', 'country',
            'phone', 'secondary_phone', 'email', 'website',
            'manager', 'is_main_branch', 'auto_generate_documents',
            'notes', 'is_active'
        ]

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user


        if user and user.is_authenticated:
            # Only organizations the user may actively administer; inactive
            # or historical membership rows must not appear.
            if user.is_superuser:
                org_queryset = Organization.objects.filter(is_active=True)
            else:
                org_queryset = Organization.objects.filter(
                    is_active=True,
                    memberships__user=user,
                    memberships__is_active=True,
                ).distinct()
                org_queryset = org_queryset.exclude(
                    pk__in=[
                        org.pk for org in org_queryset
                        if not tenant.can_manage_branches(user, org)
                    ]
                )
            self.fields['organization'].queryset = org_queryset

            # The manager must be an active user of the target organization.
            from django.contrib.auth import get_user_model
            User = get_user_model()
            if 'organization' in self.data:
                org_id = self.data['organization']
                self.fields['manager'].queryset = User.objects.filter(
                    organization_id=org_id, is_active=True
                )
            elif self.instance and self.instance.organization_id:
                self.fields['manager'].queryset = User.objects.filter(
                    organization_id=self.instance.organization_id, is_active=True
                )
            else:
                self.fields['manager'].queryset = User.objects.none()
        else:
            self.fields['organization'].queryset = Organization.objects.none()
            self.fields['manager'].queryset = User.objects.none()

    def save(self, commit=True):
        branch = super().save(commit=False)

        if self.instance and self.instance.pk:
            # Tenant ownership is immutable on update: whatever the form
            # data says, an existing branch keeps its organization.
            branch.organization_id = (
                Branch.objects.only('organization_id').get(pk=branch.pk).organization_id
            )
        elif not branch.organization and self.user:
            from apps.organizations.models import Organization, OrganizationMembership
            membership = OrganizationMembership.objects.filter(
                user=self.user, is_active=True
            ).select_related('organization').first()
            if membership and membership.organization.is_active and tenant.can_manage_branches(
                self.user, membership.organization
            ):
                branch.organization = membership.organization

        if commit:
            branch.save()

        return branch
