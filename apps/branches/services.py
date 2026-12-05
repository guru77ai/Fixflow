"""
Services for the branches application.

Branch administration (create/update/deactivate, manager assignment) is an
organization-administration capability: it requires the strict
organization-admin predicate (``tenant.can_manage_branches``). Ordinary
membership, ``can_access_all_branches`` (branch visibility), and branch
access grants must never confer it.

The service re-checks the policy even though the views also enforce it, so
direct service callers cannot bypass authorization. All mutations are
recorded in the audit log.
"""
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import PermissionDenied

from apps.audit_logs.services import AuditLogService
from apps.core import tenant

from .models import Branch, BranchUserAccess
from apps.organizations.models import Organization


class BranchService:
    """
    Service for branch-related operations.
    """
    
    def __init__(self, request):
        self.request = request
        self.user = request.user
    
    def _require_branch_manager(self, organization):
        if not tenant.can_manage_branches(self.user, organization):
            raise PermissionDenied('Branch administration privileges required.')

    def _audit_context(self):
        return {
            'ip_address': getattr(self.request, 'META', {}).get('REMOTE_ADDR'),
            'request_path': getattr(self.request, 'path', None),
            'user_agent': getattr(self.request, 'META', {}).get('HTTP_USER_AGENT', '')[:255],
        }

    def _resolve_target_organization(self, data):
        """
        Branch tenant ownership comes from the validated tenant context, never
        from client data. Platform operators may target another organization
        explicitly; everyone else manages the resolved organization only.
        """
        organization = getattr(self.request, 'organization', None)
        if organization is None and tenant.is_platform_operator(self.user):
            organization_id = data.get('organization_id')
            if organization_id:
                organization = Organization.objects.filter(
                    pk=organization_id, is_active=True
                ).first()
            return organization
        if organization is not None and data.get('organization_id'):
            if str(data['organization_id']) != str(organization.pk):
                raise PermissionDenied(
                    'Branches can only be created in the active organization.'
                )
        return organization

    def _validate_manager(self, manager_id, organization):
        """
        A branch manager must be an active user belonging to the same
        organization; cross-tenant assignments are rejected.
        """
        if not manager_id:
            return None
        from django.contrib.auth import get_user_model
        User = get_user_model()
        manager = User.objects.filter(
            pk=manager_id, organization=organization, is_active=True
        ).first()
        if manager is None:
            raise PermissionDenied(
                'Branch manager must be an active member of the same organization.'
            )
        return manager

    def create_branch(self, data):
        """
        Create a new branch (organization administrators only).
        """
        organization = self._resolve_target_organization(data)
        if organization is None or not organization.is_active:
            raise PermissionDenied('Active organization context required.')
        self._require_branch_manager(organization)

        manager = self._validate_manager(data.get('manager_id'), organization)
        branch = Branch.objects.create(
            organization=organization,
            code=data.get('code'),
            name=data.get('name'),
            address=data.get('address', ''),
            city=data.get('city', ''),
            state=data.get('state', ''),
            postal_code=data.get('postal_code', ''),
            country=data.get('country', 'Algeria'),
            phone=data.get('phone', ''),
            secondary_phone=data.get('secondary_phone', ''),
            email=data.get('email', ''),
            website=data.get('website', ''),
            manager=manager,
            is_main_branch=data.get('is_main_branch', False),
            auto_generate_documents=data.get('auto_generate_documents', True),
            next_sale_number=data.get('next_sale_number', 1),
            next_repair_number=data.get('next_repair_number', 1),
            next_purchase_number=data.get('next_purchase_number', 1),
            notes=data.get('notes', ''),
            is_active=data.get('is_active', True)
        )
        AuditLogService.record(
            'create', self.user, entity=branch,
            notes='Branch created',
            organization=organization, branch=branch,
            **self._audit_context(),
        )
        return self.get_branch_data(branch)

    def update_branch(self, pk, data, partial=False):
        """
        Update a branch (organization administrators only).

        Tenant ownership is immutable: client-supplied organization/branch
        identifiers are ignored, so a branch can never be moved between
        organizations through an update.
        """
        try:
            branch = Branch.objects.select_related('organization').get(pk=pk)
        except (Branch.DoesNotExist, ValueError, TypeError):
            return None

        self._require_branch_manager(branch.organization)

        # Privileged metadata: never mutable through this path.
        data = {
            key: value for key, value in data.items()
            if key not in ('organization', 'organization_id', 'branch_id', 'id')
        }

        if 'manager_id' in data:
            data['manager'] = self._validate_manager(
                data.pop('manager_id'), branch.organization
            )

        mutable = (
            'code', 'name', 'address', 'city', 'state', 'postal_code',
            'country', 'phone', 'secondary_phone', 'email', 'website',
            'manager', 'is_main_branch', 'auto_generate_documents',
            'notes', 'is_active',
        )
        changed = []
        for field in mutable:
            if field in data:
                setattr(branch, field, data[field])
                changed.append(field)
        if changed:
            branch.save()
            AuditLogService.record(
                'update', self.user, entity=branch,
                changed_fields=sorted(changed),
                notes='Branch updated (%s)' % ', '.join(sorted(changed)),
                organization=branch.organization, branch=branch,
                **self._audit_context(),
            )

        return self.get_branch_data(branch)

    def delete_branch(self, pk):
        """
        Deactivate a branch (organization administrators only).
        """
        try:
            branch = Branch.objects.select_related('organization').get(pk=pk)
        except (Branch.DoesNotExist, ValueError, TypeError):
            return False

        self._require_branch_manager(branch.organization)

        branch.is_active = False
        branch.save()
        AuditLogService.record(
            'delete', self.user, entity=branch,
            notes='Branch deactivated',
            organization=branch.organization, branch=branch,
            **self._audit_context(),
        )
        return True

    def has_organization_access(self, organization_id):
        """
        Check if the user has *administrative* access to the organization:
        active membership plus the branch-management capability.
        """
        if not getattr(self.user, 'is_authenticated', False):
            return False

        organization = Organization.objects.filter(
            pk=organization_id, is_active=True
        ).first()
        if organization is None:
            return False
        return tenant.can_manage_branches(self.user, organization)

    def has_branch_access(self, branch):
        """
        Check if user may view/access a branch (visibility, not
        administration). Uses the shared tenant policy.
        """
        if not getattr(self.user, 'is_authenticated', False):
            return False
        return branch.pk in tenant.get_accessible_branches(
            self.user, branch.organization
        ).values_list('pk', flat=True)

    def get_branch_data(self, branch):
        """
        Get branch data for API responses.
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
            'auto_generate_documents': branch.auto_generate_documents,
            'next_sale_number': branch.next_sale_number,
            'next_repair_number': branch.next_repair_number,
            'next_purchase_number': branch.next_purchase_number,
            'notes': branch.notes,
            'is_active': branch.is_active,
            'created_at': branch.created_at.isoformat(),
            'updated_at': branch.updated_at.isoformat(),
        }
