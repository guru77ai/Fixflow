"""
Shared tenant-context resolution for HTML and API requests.

This module is the single source of truth for resolving and validating the
active organization and branch for an authenticated user. Middleware, DRF
authentication, view mixins, and context processors must all use these
functions instead of duplicating membership/branch-access queries.

Client-provided identifiers (headers, session, query params) are treated as
selectors only. Authorization is always validated server-side against active
memberships and branch grants.
"""
import logging

from apps.branches.models import Branch
from apps.organizations.models import Organization, OrganizationMembership

logger = logging.getLogger(__name__)

# Role codes that confer organization-wide administration.
ADMIN_ROLE_CODES = ('admin', 'super_admin', 'owner')


def is_platform_operator(user):
    """True for platform operators only.

    Platform operators manage platform-wide resources (system settings,
    backups, platform audits). Being an organization owner/admin does NOT
    confer platform privileges. Must match ``PlatformOperatorPermission``.
    """
    return bool(
        user
        and getattr(user, 'is_authenticated', False)
        and getattr(user, 'is_staff', False)
        and getattr(user, 'is_superuser', False)
    )


def get_active_membership(user, organization):
    """Return the user's active membership for an organization, or None."""
    if not getattr(user, 'is_authenticated', False):
        return None
    return OrganizationMembership.objects.filter(
        user=user,
        organization=organization,
        is_active=True,
    ).select_related('role').first()


def is_organization_owner(user, organization):
    """
    True when the user holds an active owner membership in the active
    organization. Owner-only operations (e.g. deleting an organization)
    must never be authorized by a deactivated historical membership.
    """
    if not getattr(user, 'is_authenticated', False) or organization is None:
        return False
    if not organization.is_active:
        return False
    return OrganizationMembership.objects.filter(
        organization=organization,
        user=user,
        is_active=True,
        is_owner=True,
    ).exists()


def is_organization_owner_or_admin(user, organization):
    """
    Strict administrative capability: organization owner/admin (is_owner,
    is_admin, or an admin role code) or platform operator.

    Unlike :func:`is_organization_admin` (which also accepts
    ``can_access_all_branches`` for branch *visibility*), this predicate is
    for organization *administration* such as managing the branch structure;
    ``can_access_all_branches`` alone must never confer administrative
    rights.
    """
    membership = get_active_membership(user, organization)
    if not membership:
        return False
    if getattr(user, 'is_superuser', False):
        return True
    if membership.is_owner or membership.is_admin:
        return True
    role_code = getattr(membership.role, 'code', None)
    return role_code in ADMIN_ROLE_CODES


def can_manage_branches(user, organization):
    """
    Branch-management capability (create/update/deactivate branches and
    assign branch managers). Requires an active membership with the strict
    organization-admin capability defined above.
    """
    if organization is None:
        return False
    return is_organization_owner_or_admin(user, organization)


def is_organization_admin(user, organization):
    """True if the user's active membership grants organization-wide admin rights."""
    if organization is None:
        return False
    if is_platform_operator(user):
        return True
    membership = get_active_membership(user, organization)
    if not membership:
        return False
    if getattr(user, 'is_superuser', False):
        return True
    if membership.is_owner or membership.is_admin or membership.can_access_all_branches:
        return True
    role_code = getattr(membership.role, 'code', None)
    return role_code in ADMIN_ROLE_CODES


def get_user_organizations(user):
    """Return the active organizations the user is an active member of."""
    if not getattr(user, 'is_authenticated', False):
        return Organization.objects.none()
    return Organization.objects.filter(
        is_active=True,
        memberships__user=user,
        memberships__is_active=True,
    ).distinct().order_by('name')


def has_organization_access(user, organization):
    """
    True when the user holds an active membership in an active
    organization. The single lifecycle predicate for module-level
    membership checks; never treat a membership row's existence as
    authorization.
    """
    if not getattr(user, 'is_authenticated', False) or organization is None:
        return False
    if not organization.is_active:
        return False
    if is_platform_operator(user):
        return True
    return OrganizationMembership.objects.filter(
        organization=organization,
        user=user,
        is_active=True,
    ).exists()


def get_accessible_branches(user, organization):
    """
    Return the active branches of ``organization`` the user may access:
    every branch when the user is an organization admin, otherwise branches
    with an active BranchUserAccess grant (can_access=True).
    """
    if not getattr(user, 'is_authenticated', False) or organization is None:
        return Branch.objects.none()
    branches = Branch.objects.filter(organization=organization, is_active=True)
    if is_organization_admin(user, organization):
        return branches.order_by('code')
    return branches.filter(
        user_access__user=user,
        user_access__is_active=True,
        user_access__can_access=True,
    ).distinct().order_by('code')


def has_branch_access(user, organization, branch):
    """Validate server-side that the user may operate on ``branch``."""
    if branch is None or organization is None:
        return False
    if branch.organization_id != organization.pk:
        return False
    return get_accessible_branches(user, organization).filter(pk=branch.pk).exists()


def resolve_organization(request):
    """Resolve and validate the active organization, or None."""
    organization, _state = resolve_organization_detailed(request)
    return organization


def resolve_organization_detailed(request):
    """
    Resolve the active organization and report how it was resolved.

    Returns ``(organization, state)`` where state is one of:
    ``'ok'`` (validated), ``'none'`` (nothing selected / nothing available),
    or ``'invalid'`` (an identifier was selected but is unauthorized or no
    longer valid). Callers must reject ``'invalid'`` explicitly.
    """
    organization = getattr(request, 'organization', None)
    if organization is not None:
        return organization, 'ok'

    user = getattr(request, 'user', None)
    if not getattr(user, 'is_authenticated', False):
        return None, 'none'

    requested_id = request.META.get('HTTP_X_ORGANIZATION_ID')
    if not requested_id:
        session = getattr(request, 'session', None)
        if session is not None:
            requested_id = session.get('organization_id')

    if requested_id:
        organization = _get_organization_for_user(user, requested_id)
        if organization is not None:
            return organization, 'ok'
        return None, 'invalid'

    membership = OrganizationMembership.objects.filter(
        user=user,
        is_active=True,
        organization__is_active=True,
    ).select_related('organization').order_by('organization__name').first()
    if membership:
        return membership.organization, 'ok'
    return None, 'none'


def _get_organization_for_user(user, org_id):
    """Fetch an active organization by ID and validate the user's access."""
    try:
        organization = Organization.objects.get(pk=org_id, is_active=True)
    except (Organization.DoesNotExist, ValueError, TypeError):
        return None
    if is_platform_operator(user):
        return organization
    if get_active_membership(user, organization) is None:
        return None
    return organization


def resolve_branch(request, organization):
    """Resolve and validate the active branch, or None."""
    branch, _state = resolve_branch_detailed(request, organization)
    return branch


def resolve_branch_detailed(request, organization):
    """
    Resolve the active branch and report how it was resolved.

    Returns ``(branch, state)`` with the same states as
    :func:`resolve_organization_detailed`.
    """
    branch = getattr(request, 'branch', None)
    if branch is not None:
        return branch, 'ok'

    if organization is None:
        return None, 'none'
    user = getattr(request, 'user', None)
    if not getattr(user, 'is_authenticated', False):
        return None, 'none'

    requested_id = request.META.get('HTTP_X_BRANCH_ID')
    if not requested_id:
        session = getattr(request, 'session', None)
        if session is not None:
            requested_id = session.get('branch_id')

    if requested_id:
        branch = _get_branch_for_user(user, organization, requested_id)
        if branch is not None:
            return branch, 'ok'
        return None, 'invalid'

    default_branch = get_accessible_branches(user, organization).first()
    if default_branch is not None:
        return default_branch, 'ok'
    return None, 'none'


def _get_branch_for_user(user, organization, branch_id):
    """Fetch an active branch by ID and validate the user's access."""
    try:
        branch = Branch.objects.get(pk=branch_id, organization=organization, is_active=True)
    except (Branch.DoesNotExist, ValueError, TypeError):
        return None
    if has_branch_access(user, organization, branch):
        return branch
    return None
