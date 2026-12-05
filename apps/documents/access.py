"""
Single authorization policy for documents and document versions.

Scope model:
- platform-owned / global visibility: only platform operators
  (``is_platform_operator``) may list or read documents outside their
  resolved tenant context;
- organization-owned documents require an active membership in the
  document's organization and the request's resolved organization must
  match the document's organization;
- organization administrators (visibility level) see every document of
  the organization; branch-scoped members see organization-level
  documents (``branch is null``) plus documents of the branches they are
  actively granted access to;
- documents without an organization are denied for everyone except
  platform operators (default deny).
"""
from django.db.models import Q

from apps.core import tenant
from .models import Document


def is_platform_operator(user):
    return tenant.is_platform_operator(user)


def get_authorized_documents(user, organization):
    """
    Return the queryset of documents ``user`` may access under the given
    (already validated) organization context, or ``None`` when access is
    denied entirely (no context and not a platform operator).
    """
    if not getattr(user, 'is_authenticated', False):
        return None

    if is_platform_operator(user):
        return Document.objects.all()

    if organization is None:
        return None

    documents = Document.objects.filter(organization=organization)

    if tenant.is_organization_admin(user, organization):
        return documents

    accessible_branches = tenant.get_accessible_branches(user, organization)
    return documents.filter(
        Q(branch__isnull=True) | Q(branch__in=accessible_branches)
    ).distinct()


def user_can_access_document(user, organization, document):
    """
    Object-level check bound to the same rules as
    ``get_authorized_documents``. Fails closed: unknown ownership,
    missing context, or inactive grants all deny access.
    """
    if not getattr(user, 'is_authenticated', False) or document is None:
        return False

    if is_platform_operator(user):
        return True

    if document.organization is None:
        return False

    if organization is None or document.organization != organization:
        return False

    if tenant.is_organization_admin(user, organization):
        return True

    if document.branch_id is None:
        return True

    accessible_branches = tenant.get_accessible_branches(user, organization)
    return accessible_branches.filter(pk=document.branch_id).exists()
