"""
Centralized DRF permission classes for role-based access control.

Roles and semantics are derived from the actual models:

- ``accounts.Role`` (with ``accounts.Permission`` codenames) attached to an
  ``organizations.OrganizationMembership`` via ``membership.role``.
- ``OrganizationMembership`` flags: ``is_owner``, ``is_admin``,
  ``can_manage_users``, ``can_manage_settings``, ``can_access_all_branches``.
- ``BranchUserAccess`` flags: ``can_access``, ``can_manage``.

All checks deny by default and only consider active memberships
(``OrganizationMembership.is_active``). Superusers follow Django's active-user
semantics (``is_active and is_superuser``).
"""
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from apps.core import tenant


class TenantContextPermission(BasePermission):
    """
    Resolves and validates tenant context AFTER authentication.

    DRF runs permission checks only once ``request.user`` has been fully
    authenticated, which makes this the correct (and safe) place to resolve
    organization/branch context: an authentication class cannot do this
    without re-entering DRF's ``_authenticate()`` loop, and it would never see
    the user authenticated by an earlier authenticator.

    Sets ``request.organization`` and ``request.branch`` for the viewset.
    Fails closed with 403 when tenant context is missing, invalid, or not
    authorized. Views can opt out with ``tenant_context_required = False``.
    """
    message = 'Organization context required.'

    def has_permission(self, request, view):
        if getattr(view, 'tenant_context_required', True) is False:
            return True
        if not request.user or not request.user.is_authenticated:
            # IsAuthenticated (checked first) is responsible for the 401.
            return True

        organization, org_state = tenant.resolve_organization_detailed(request)
        if org_state == 'invalid':
            raise PermissionDenied('You do not have access to this organization.')
        if organization is None:
            raise PermissionDenied('Organization context required.')

        request.organization = organization

        branch, branch_state = tenant.resolve_branch_detailed(request, organization)
        if branch_state == 'invalid':
            raise PermissionDenied('You do not have access to this branch.')
        request.branch = branch
        return True


class IsOrganizationMember(BasePermission):
    """
    Allows access only to authenticated users with an active membership in
    the request's resolved organization (request.organization).
    """
    message = 'You are not a member of an organization.'

    def has_permission(self, request, view):
        organization = getattr(request, 'organization', None)
        if organization is None:
            return False
        return tenant.get_active_membership(request.user, organization) is not None


class OrganizationAdminPermission(BasePermission):
    """
    Allows organization owners/admins (or platform superusers) only.
    """
    message = 'Organization administrator privileges required.'

    def has_permission(self, request, view):
        organization = getattr(request, 'organization', None)
        if organization is None:
            return False
        return tenant.is_organization_admin(request.user, organization)


class PlatformOperatorPermission(BasePermission):
    """
    Allows platform operators only (active staff superusers).

    Used for platform-wide resources such as whole-database backups that must
    never be exposed to organization members.
    """
    message = 'Platform operator privileges required.'

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_staff and user.is_superuser)


class HasOrganizationPermission(BasePermission):
    """
    Checks the custom permission codename against the user's active
    membership role permissions. Takes a ``permission_codename`` attribute on
    the view, or a ``required_permission`` kwarg when used inline.

    Denies by default: members whose role has not explicitly been granted the
    codename are rejected.
    """
    message = 'You do not have permission to perform this action.'

    def has_permission(self, request, view):
        organization = getattr(request, 'organization', None)
        if organization is None:
            return False

        user = request.user
        if user.is_superuser:
            return True

        codename = getattr(view, 'permission_codename', None)
        if not codename:
            return False

        membership = tenant.get_active_membership(user, organization)
        if membership is None:
            return False

        if membership.is_owner or membership.is_admin:
            return True

        if not membership.role:
            return False

        return membership.role.permissions.filter(codename=codename).exists()
