"""
Shared test utilities: factories for tenant fixtures used across app tests.
"""
from django.contrib.auth import get_user_model

from apps.branches.models import Branch, BranchUserAccess
from apps.organizations.models import Organization, OrganizationMembership

User = get_user_model()


def create_user(email='user@example.com', username='user', password='testpass123!', **kwargs):
    kwargs.setdefault('is_active', True)
    return User.objects.create_user(
        email=email, username=username, password=password, **kwargs
    )


def create_organization(name='Test Org', code='TO', **kwargs):
    return Organization.objects.create(name=name, code=code, **kwargs)


def create_branch(organization, name='Main Branch', code='MB', **kwargs):
    return Branch.objects.create(organization=organization, name=name, code=code, **kwargs)


def create_membership(user, organization, role=None, is_admin=False, is_owner=False, **kwargs):
    kwargs.setdefault('is_active', True)
    kwargs.setdefault('can_access_all_branches', is_admin)
    return OrganizationMembership.objects.create(
        user=user,
        organization=organization,
        role=role,
        is_admin=is_admin,
        is_owner=is_owner,
        **kwargs,
    )


def create_branch_access(user, branch, can_access=True, **kwargs):
    kwargs.setdefault('is_active', True)
    return BranchUserAccess.objects.create(
        user=user, branch=branch, can_access=can_access, **kwargs
    )


class TenantTestCaseMixin:
    """Provides an organization, a branch, and an admin user with full access."""

    @classmethod
    def setUpTestData(cls):
        cls.user = create_user(email='admin@example.com', username='admin')
        cls.organization = create_organization()
        cls.branch = create_branch(cls.organization)
        cls.membership = create_membership(cls.user, cls.organization, is_admin=True)
        cls.branch_access = create_branch_access(cls.user, cls.branch)

        cls.other_user = create_user(email='other@example.com', username='other')
        cls.other_organization = create_organization(name='Other Org', code='OO')
        cls.other_branch = create_branch(cls.other_organization, name='Other Branch', code='OB')
        create_membership(cls.other_user, cls.other_organization, is_admin=True)
        create_branch_access(cls.other_user, cls.other_branch)

    def login(self):
        self.client.force_login(self.user)
