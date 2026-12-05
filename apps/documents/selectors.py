"""
Selectors for the documents application.

All access flows through apps.documents.access: the only authorization
policy for document list, detail, versions, and download. Lookups are
always bound to the authorized queryset, never by bare primary key.
"""
from django.db.models import Q
from apps.core import tenant
from . import access
from .models import Document, DocumentVersion, DocumentType, DocumentCategory


class DocumentSelector:
    """
    Selector for document queries.
    """
    
    def __init__(self, request):
        self.request = request
        self.user = request.user
        self.organization = getattr(request, 'organization', None)
    
    def _authorized_queryset(self):
        return access.get_authorized_documents(self.user, self.organization)

    def get_document(self, pk):
        """
        Get a document by ID through the authorized queryset only.
        """
        queryset = self._authorized_queryset()
        if queryset is None:
            return None
        document = queryset.filter(pk=pk).first()
        if document is None:
            return None
        return self.get_document_data(document)
    
    def get_documents(self, **filters):
        """
        Get a list of documents through the shared authorization policy.

        The scope is the resolved organization for organization users
        (branch-restricted for non-admins) and everything for platform
        operators. Callers without any context receive an empty list,
        never the unscoped queryset.
        """
        queryset = self._authorized_queryset()
        if queryset is None:
            return []

        # Apply additional filters
        if 'document_type' in filters:
            queryset = queryset.filter(document_type=filters['document_type'])

        if 'related_entity_type' in filters:
            queryset = queryset.filter(related_entity_type=filters['related_entity_type'])

        if 'related_entity_id' in filters:
            queryset = queryset.filter(related_entity_id=filters['related_entity_id'])

        if 'branch_id' in filters:
            queryset = queryset.filter(branch_id=filters['branch_id'])

        if 'uploaded_by' in filters:
            queryset = queryset.filter(uploaded_by=filters['uploaded_by'])

        if 'is_public' in filters:
            queryset = queryset.filter(is_public=filters['is_public'])

        if 'is_approved' in filters:
            queryset = queryset.filter(is_approved=filters['is_approved'])

        if 'search' in filters and filters['search']:
            search = filters['search']
            queryset = queryset.filter(
                Q(title__icontains=search) |
                Q(description__icontains=search) |
                Q(file_name__icontains=search) |
                Q(reference_number__icontains=search) |
                Q(tags__icontains=search)
            )

        return [
            self.get_document_data(doc) for doc in queryset.order_by('-created_at')[:50]
        ]

    def has_organization_access(self, organization):
        """
        Check if user has access to an organization via the shared
        tenant policy (active membership, active organization).
        """
        return tenant.has_organization_access(self.user, organization)
    
    def get_document_data(self, document):
        """
        Get document data for responses.
        """
        return {
            'id': str(document.id),
            'document_type': document.document_type,
            'document_type_display': document.get_document_type_display(),
            'file_name': document.file_name,
            'file_size': document.file_size,
            'file_size_display': document.get_file_size_display(),
            'file_type': document.file_type,
            'download_url': f'/api/v1/documents/{document.pk}/download/',
            'title': document.title,
            'description': document.description,
            'reference_number': document.reference_number,
            'related_entity_type': document.related_entity_type,
            'related_entity_id': str(document.related_entity_id) if document.related_entity_id else None,
            'organization': {
                'id': str(document.organization.id),
                'name': document.organization.name,
            } if document.organization else None,
            'branch': {
                'id': str(document.branch.id),
                'name': document.branch.name,
            } if document.branch else None,
            'uploaded_by': {
                'id': str(document.uploaded_by.id) if document.uploaded_by else None,
                'email': document.uploaded_by.email if document.uploaded_by else None,
            } if document.uploaded_by else None,
            'document_date': document.document_date.isoformat() if document.document_date else None,
            'expiry_date': document.expiry_date.isoformat() if document.expiry_date else None,
            'is_public': document.is_public,
            'is_approved': document.is_approved,
            'tags': document.tags,
            'created_at': document.created_at.isoformat(),
            'updated_at': document.updated_at.isoformat(),
        }
    
    def get_document_versions(self, document_id, **filters):
        """
        Get versions of a document through the authorized queryset.
        """
        queryset = self._authorized_queryset()
        if queryset is None:
            return []
        document = queryset.filter(pk=document_id).first()
        if document is None:
            return []

        versions = DocumentVersion.objects.filter(document=document)

        # Apply filters
        if 'version_number' in filters:
            versions = versions.filter(version_number=filters['version_number'])

        return [
            self.get_document_version_data(version) for version in versions.order_by('-version_number')
        ]
    
    def get_document_version_data(self, version):
        """
        Get document version data for responses.
        """
        return {
            'id': str(version.id),
            'version_number': version.version_number,
            'file_name': version.file_name,
            'file_size': version.file_size,
            'description': version.description,
            'uploaded_by': {
                'id': str(version.uploaded_by.id) if version.uploaded_by else None,
                'email': version.uploaded_by.email if version.uploaded_by else None,
            } if version.uploaded_by else None,
            'created_at': version.created_at.isoformat(),
        }
    
    def get_document_types(self):
        """
        Get a list of document types.
        """
        return [
            {
                'code': choice[0],
                'name': choice[1],
            }
            for choice in Document.DOCUMENT_TYPES
        ]
    
    def get_document_categories(self):
        """
        Get a list of document categories.
        """
        return [
            {
                'id': str(category.id),
                'name': category.name,
                'code': category.code,
                'description': category.description,
                'is_active': category.is_active,
            }
            for category in DocumentCategory.objects.filter(is_active=True).order_by('name')
        ]
