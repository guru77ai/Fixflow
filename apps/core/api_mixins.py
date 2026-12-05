"""
API mixins for organization and branch context in DRF ViewSets.
These mixins ensure that API endpoints properly scope queries to the current tenant.
"""
from rest_framework import mixins as drf_mixins
from rest_framework.exceptions import PermissionDenied, NotFound
from django.core.exceptions import ObjectDoesNotExist


class OrganizationContextAPIMixin:
    """
    Mixin for DRF ViewSets that ensures organization context is available.
    
    This mixin:
    1. Verifies that request.organization exists and is valid
    2. Provides helper methods for scoping querysets
    3. Fails with 403 if organization context is missing
    """
    
    def get_organization(self):
        """
        Get the current organization from the request.
        Raises PermissionDenied if not available.
        """
        if not hasattr(self.request, 'organization') or not self.request.organization:
            raise PermissionDenied("Organization context required")
        return self.request.organization
    
    def get_organization_id(self):
        """
        Get the current organization ID from the request.
        """
        org = self.get_organization()
        return org.pk


class BranchContextAPIMixin:
    """
    Mixin for DRF ViewSets that ensures branch context is available.
    
    This mixin:
    1. Verifies that request.branch exists and is valid
    2. Provides helper methods for scoping querysets
    3. Fails with 403 if branch context is missing
    """
    
    def get_branch(self):
        """
        Get the current branch from the request.
        Raises PermissionDenied if not available.
        """
        if not hasattr(self.request, 'branch') or not self.request.branch:
            raise PermissionDenied("Branch context required")
        return self.request.branch
    
    def get_branch_id(self):
        """
        Get the current branch ID from the request.
        """
        branch = self.get_branch()
        return branch.pk


class TenantScopedMixin(OrganizationContextAPIMixin, BranchContextAPIMixin):
    """
    Mixin that provides tenant-scoping for ViewSets.
    
    This mixin:
    1. Requires both organization and branch context
    2. Provides methods to scope querysets to the current tenant
    3. Validates that objects belong to the current tenant
    4. Supports both direct tenant fields and parent-based ownership
    """
    
    organization_field = 'organization'
    branch_field = 'branch'
    # For models owned through a parent relationship
    # Specify the parent field name (e.g., 'repair_order') and the parent's tenant fields
    parent_field = None
    parent_organization_field = 'organization'
    parent_branch_field = 'branch'
    
    def get_queryset(self):
        """
        Base queryset method that should be overridden by subclasses.
        By default, returns the model's default queryset.
        Subclasses should call super().get_queryset() and then apply their filters.
        """
        # Return the base queryset from the ViewSet
        if hasattr(self, 'queryset') and self.queryset is not None:
            return self.queryset
        elif hasattr(self, 'model'):
            return self.model.objects.all()
        # Fallback to parent implementation
        if hasattr(super(), 'get_queryset'):
            return super().get_queryset()
        return self.model.objects.all() if hasattr(self, 'model') else self.queryset
    
    def filter_by_organization(self, queryset):
        """
        Filter a queryset by the current organization.
        Supports both direct organization field and parent-based filtering.
        Fails closed: when no tenant relation can be identified the request
        is denied instead of returning an unscoped queryset.
        """
        org = self.get_organization()
        
        # Try direct field first
        if hasattr(queryset.model, self.organization_field):
            return queryset.filter(**{self.organization_field: org})
        
        # Try parent-based filtering
        if self.parent_field and hasattr(queryset.model, self.parent_field):
            parent_field_name = self.parent_field
            parent_org_field = self.parent_organization_field
            filter_kwargs = {f'{parent_field_name}__{parent_org_field}': org}
            return queryset.filter(**filter_kwargs)
        
        raise PermissionDenied(
            'Tenant scoping is not configured for this resource.'
        )
    
    def filter_by_branch(self, queryset):
        """
        Filter a queryset by the current branch.
        Supports both direct branch field and parent-based filtering.
        Fails closed when no tenant relation can be identified.
        """
        branch = self.get_branch()
        
        # Try direct field first
        if hasattr(queryset.model, self.branch_field):
            return queryset.filter(**{self.branch_field: branch})
        
        # Try parent-based filtering
        if self.parent_field and hasattr(queryset.model, self.parent_field):
            parent_field_name = self.parent_field
            parent_branch_field = self.parent_branch_field
            filter_kwargs = {f'{parent_field_name}__{parent_branch_field}': branch}
            return queryset.filter(**filter_kwargs)
        
        raise PermissionDenied(
            'Tenant scoping is not configured for this resource.'
        )
    
    def filter_by_tenant(self, queryset):
        """
        Filter a queryset by both organization and branch.
        """
        return self.filter_by_organization(self.filter_by_branch(queryset))
    
    def validate_organization(self, obj):
        """
        Validate that an object belongs to the current organization.
        Null ownership is denied: only objects with a matching organization
        pass. Fails closed when no tenant relation can be identified.
        """
        org = self.get_organization()
        if hasattr(obj, self.organization_field):
            org_field = getattr(obj, self.organization_field, None)
            if org_field is None or org_field.pk != org.pk:
                raise PermissionDenied("Object does not belong to current organization")
            return
        if self.parent_field and hasattr(obj, self.parent_field):
            parent = getattr(obj, self.parent_field, None)
            if parent is None:
                raise PermissionDenied("Object does not belong to current organization")
            parent_org = getattr(parent, self.parent_organization_field, None)
            if parent_org is None or parent_org.pk != org.pk:
                raise PermissionDenied("Object does not belong to current organization")
            return
        raise PermissionDenied(
            'Tenant scoping is not configured for this resource.'
        )
    
    def validate_branch(self, obj):
        """
        Validate that an object belongs to the current branch.
        Null ownership is denied: only objects with a matching branch pass.
        Fails closed when no tenant relation can be identified.
        """
        branch = self.get_branch()
        if hasattr(obj, self.branch_field):
            branch_field = getattr(obj, self.branch_field, None)
            if branch_field is None or branch_field.pk != branch.pk:
                raise PermissionDenied("Object does not belong to current branch")
            return
        if self.parent_field and hasattr(obj, self.parent_field):
            parent = getattr(obj, self.parent_field, None)
            if parent is None:
                raise PermissionDenied("Object does not belong to current branch")
            parent_branch = getattr(parent, self.parent_branch_field, None)
            if parent_branch is None or parent_branch.pk != branch.pk:
                raise PermissionDenied("Object does not belong to current branch")
            return
        raise PermissionDenied(
            'Tenant scoping is not configured for this resource.'
        )
    
    def validate_tenant(self, obj):
        """
        Validate that an object belongs to both the current organization and branch.
        """
        self.validate_organization(obj)
        self.validate_branch(obj)
    
    def get_object(self):
        """
        Override get_object to validate tenant context.
        """
        obj = super().get_object()
        self.validate_tenant(obj)
        return obj
    
    def _model_has_tenant_fields(self):
        serializer = getattr(self, 'serializer_class', None)
        model = getattr(getattr(serializer, 'Meta', None), 'model', None)
        if model is None:
            return False
        field_names = {f.name for f in model._meta.get_fields()}
        return self.organization_field in field_names
    
    def perform_create(self, serializer):
        """
        Create with tenant ownership taken from the request context only.
        Client-supplied organization/branch values can never select a
        different tenant; a mismatch is rejected outright.
        """
        validated_data = serializer.validated_data
        
        if self._model_has_tenant_fields():
            org = self.get_organization()
            branch = self.get_branch()
            if self.organization_field in validated_data:
                client_org = validated_data[self.organization_field]
                if client_org is None or client_org.pk != org.pk:
                    raise PermissionDenied("Cannot override organization context")
                del validated_data[self.organization_field]
            if self.branch_field in validated_data:
                client_branch = validated_data[self.branch_field]
                if client_branch is None or client_branch.pk != branch.pk:
                    raise PermissionDenied("Cannot override branch context")
                del validated_data[self.branch_field]
            serializer.save(
                **{
                    self.organization_field: org,
                    self.branch_field: branch,
                }
            )
            return
        
        # Parent-scoped resources: the parent must belong to this tenant.
        if self.parent_field and self.parent_field in validated_data:
            parent = validated_data[self.parent_field]
            if parent is not None:
                self.validate_tenant(parent)
        serializer.save()
    
    def perform_update(self, serializer):
        """
        Updates must never move a record between organizations or branches.
        Client-supplied tenant values are rejected; the persisted ownership
        stays with the object.
        """
        validated_data = serializer.validated_data
        org = self.get_organization()
        
        if self._model_has_tenant_fields():
            if self.organization_field in validated_data:
                client_org = validated_data[self.organization_field]
                if client_org is None or client_org.pk != org.pk:
                    raise PermissionDenied("Cannot change organization context")
                del validated_data[self.organization_field]
            if self.branch_field in validated_data:
                client_branch = validated_data[self.branch_field]
                branch = self.get_branch()
                if client_branch is None or client_branch.pk != branch.pk:
                    raise PermissionDenied("Cannot change branch context")
                del validated_data[self.branch_field]
        
        if self.parent_field and self.parent_field in validated_data:
            parent = validated_data[self.parent_field]
            if parent is not None:
                self.validate_tenant(parent)
        
        serializer.save()


class TenantScopedModelViewSet(
    TenantScopedMixin,
    drf_mixins.CreateModelMixin,
    drf_mixins.RetrieveModelMixin,
    drf_mixins.UpdateModelMixin,
    drf_mixins.ListModelMixin,
    drf_mixins.DestroyModelMixin
):
    """
    Base ViewSet class that automatically scopes all operations to the current tenant.
    
    Subclasses should:
    1. Set queryset to the full queryset (e.g., Model.objects.all())
    2. Set serializer_class
    3. Override organization_field and/or branch_field if different from defaults
    4. The queryset will be automatically filtered by tenant in get_queryset()
    """
    
    def get_queryset(self):
        """
        Automatically filter queryset by tenant.
        """
        queryset = super().get_queryset()
        return self.filter_by_tenant(queryset)


class TenantScopedReadOnlyModelViewSet(
    TenantScopedMixin,
    drf_mixins.RetrieveModelMixin,
    drf_mixins.ListModelMixin
):
    """
    Read-only ViewSet that automatically scopes queries to the current tenant.
    """
    
    def get_queryset(self):
        """
        Automatically filter queryset by tenant.
        """
        queryset = super().get_queryset()
        return self.filter_by_tenant(queryset)
