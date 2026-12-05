"""
Selectors for the branches application.
"""
from django.db.models import Q
from apps.core import tenant
from .models import Branch, BranchUserAccess
from apps.organizations.models import Organization


class BranchSelector:
    """
    Selector for branch-related queries.
    """
    
    def __init__(self, request):
        self.request = request
        self.user = request.user
        self.organization = getattr(request, 'organization', None)
    
    def get_branch(self, pk):
        """
        Get a branch by ID.
        """
        try:
            branch = Branch.objects.get(pk=pk)
            
            # Check access
            if not self.has_branch_access(branch):
                return None
            
            return self.get_branch_data(branch)
        except Branch.DoesNotExist:
            return None
    
    def get_user_branches(self):
        """
        Get branches that the current user has access to in the current organization.
        Returns a simplified list for selection UI.
        """
        if not self.user.is_authenticated:
            return []
        
        # Get current organization from request
        organization = None
        if hasattr(self.request, 'organization') and self.request.organization:
            organization = self.request.organization
        
        if not organization:
            return []
        
        if self.user.is_superuser:
            queryset = Branch.objects.filter(organization=organization, is_active=True)
        else:
            # Branch visibility follows the shared tenant policy: active
            # membership plus active grants (or org-wide visibility).
            if not tenant.has_organization_access(self.user, organization):
                return []
            return [
                self.get_branch_data(branch)
                for branch in tenant.get_accessible_branches(self.user, organization)
            ]
        
        return [
            {
                'id': str(branch.id),
                'name': branch.name,
                'code': branch.code,
                'address': branch.address,
                'city': branch.city,
            }
            for branch in queryset.order_by('code', 'name')
        ]
    
    def get_branches(self, **filters):
        """
        Get a list of branches.
        """
        queryset = Branch.objects.all()
        
        # Apply organization filter based on user access
        if self.user.is_authenticated:
            if self.user.is_superuser:
                # Superusers can see all branches
                pass
            else:
                # Regular users only see branches of their active
                # organizations that the shared tenant policy grants them.
                org_ids = tenant.get_user_organizations(self.user).values_list('id', flat=True)
                queryset = queryset.filter(organization_id__in=org_ids)
                accessible = tenant.get_accessible_branches(self.user, self.organization)
                if self.organization is not None:
                    queryset = queryset.filter(
                        id__in=accessible.values_list('id', flat=True)
                    )
                else:
                    queryset = queryset.filter(is_active=True)
        else:
            # Anonymous users can't see any branches
            queryset = queryset.none()
        
        # Apply additional filters
        if 'organization_id' in filters:
            queryset = queryset.filter(organization_id=filters['organization_id'])
        
        if 'is_active' in filters:
            queryset = queryset.filter(is_active=filters['is_active'])
        
        if 'is_main_branch' in filters:
            queryset = queryset.filter(is_main_branch=filters['is_main_branch'])
        
        if 'search' in filters and filters['search']:
            search = filters['search']
            queryset = queryset.filter(
                Q(name__icontains=search) |
                Q(code__icontains=search) |
                Q(organization__name__icontains=search)
            )
        
        return [
            self.get_branch_data(branch) for branch in queryset.order_by('organization__name', 'code')
        ]
    
    def has_branch_access(self, branch):
        """
        Check if user has access to a branch.
        """
        if not self.user.is_authenticated:
            return False

        if self.user.is_superuser:
            return True

        # Visibility follows the shared tenant policy: active membership,
        # active organization, and either an active branch grant or the
        # organization-wide visibility capability.
        return tenant.has_branch_access(self.user, branch.organization, branch)
    
    def get_branch_data(self, branch):
        """
        Get branch data for responses.
        """
        return {
            'id': str(branch.id),
            'organization': {
                'id': str(branch.organization.id),
                'name': branch.organization.name,
                'code': branch.organization.code,
            },
            'code': branch.code,
            'name': branch.name,
            'address': branch.address,
            'city': branch.city,
            'state': branch.state,
            'postal_code': branch.postal_code,
            'country': branch.country,
            'phone': branch.phone,
            'secondary_phone': branch.secondary_phone,
            'email': branch.email,
            'website': branch.website,
            'manager': {
                'id': str(branch.manager.id) if branch.manager else None,
                'email': branch.manager.email if branch.manager else None,
                'username': branch.manager.username if branch.manager else None,
                'first_name': branch.manager.first_name if branch.manager else None,
                'last_name': branch.manager.last_name if branch.manager else None,
            } if branch.manager else None,
            'is_main_branch': branch.is_main_branch,
            'is_active': branch.is_active,
            'created_at': branch.created_at,
            'updated_at': branch.updated_at,
        }
    
    def get_branch_access(self, branch):
        """
        Get user access information for a branch.
        """
        try:
            access = BranchUserAccess.objects.get(
                branch=branch,
                user=self.user
            )
            return {
                'id': str(access.id),
                'can_access': access.can_access,
                'can_manage': access.can_manage,
            }
        except BranchUserAccess.DoesNotExist:
            return None
