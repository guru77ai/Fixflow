"""
Services for the documents application.
"""
import logging

from django.core.exceptions import ValidationError as DjangoValidationError

from apps.core.file_validation import validate_upload
from .models import Document, DocumentVersion
from rest_framework.exceptions import PermissionDenied, ValidationError

logger = logging.getLogger('apps.security')

# Mirrors the validator's magic-byte coverage; anything else is rejected.
ALLOWED_UPLOAD_EXTENSIONS = {
    '.pdf', '.doc', '.docx', '.txt', '.csv',
    '.xls', '.xlsx', '.ods',
    '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp',
    '.zip', '.gz',
}


class DocumentService:
    """
    Service for document operations.
    """

    def __init__(self, request):
        self.request = request
        self.user = request.user
        self.organization = getattr(request, 'organization', None)

    def upload_document(self, file, data):
        """
        Upload a new document with security validation.

        Validates:
        - User authentication
        - Organization context
        - File type and content
        - File size limits
        - Safe file names (prevent path traversal)
        - Allowed file extensions
        """
        # Validate user authentication
        if not self.user.is_authenticated:
            raise PermissionDenied('Authentication required to upload documents')

        # Validate organization context
        if not self.organization:
            raise ValidationError('Organization context required')

        # Validate file exists
        if not file:
            raise ValidationError('No file provided')

        # Centralized fail-closed validation: size, extension allow-list,
        # basename sanitization, magic bytes, and full image decoding when
        # applicable. Client-declared MIME type is never trusted.
        safe_file_name = validate_upload(
            file,
            max_size_mb=10,
            allowed_extensions=ALLOWED_UPLOAD_EXTENSIONS,
        )
        file_size = file.size

        # Validate organization from data matches request organization
        if data.get('organization_id'):
            if str(data['organization_id']) != str(self.organization.pk):
                raise PermissionDenied('Cannot upload document to another organization')

        # Validate branch belongs to organization if provided; pass the
        # validated Branch instance to the model, never the raw client ID.
        branch = None
        if data.get('branch_id'):
            from apps.branches.models import Branch
            try:
                branch = Branch.objects.get(pk=data['branch_id'])
            except (
                Branch.DoesNotExist,
                DjangoValidationError,
                ValueError,
                TypeError,
            ):
                raise ValidationError('Invalid branch ID')
            if branch.organization_id != self.organization.pk:
                raise PermissionDenied('Cannot upload document to a branch of another organization')

        # Create document record
        document = Document.objects.create(
            document_type=data.get('document_type', 'other'),
            file=file,
            file_name=safe_file_name,
            file_size=file_size,
            file_type=file.content_type,
            title=data.get('title', safe_file_name),
            description=data.get('description', ''),
            reference_number=data.get('reference_number', ''),
            related_entity_type=data.get('related_entity_type'),
            related_entity_id=data.get('related_entity_id'),
            organization=self.organization,
            branch=branch,
            uploaded_by=self.user,
            document_date=data.get('document_date'),
            expiry_date=data.get('expiry_date'),
            is_public=data.get('is_public', False),
            is_approved=data.get('is_approved', False),
            tags=data.get('tags', '')
        )
        self._record_upload_audit(document)

        return self.get_document_data(document)

    def create_document_version(self, document, file, data):
        """
        Create a new version of a document.
        """
        if not self.user.is_authenticated:
            raise PermissionDenied('Authentication required')

        if document.organization and document.organization != self.organization:
            raise PermissionDenied('Cannot modify documents of another organization')
        if not self.organization:
            raise ValidationError('Organization context required')

        if not file:
            raise ValidationError('No file provided')

        safe_file_name = validate_upload(
            file,
            max_size_mb=10,
            allowed_extensions=ALLOWED_UPLOAD_EXTENSIONS,
        )

        last_version = DocumentVersion.objects.filter(
            document=document
        ).order_by('-version_number').first()

        next_version = 1
        if last_version:
            next_version = last_version.version_number + 1

        version = DocumentVersion.objects.create(
            document=document,
            version_number=next_version,
            file=file,
            file_name=safe_file_name,
            file_size=file.size,
            description=data.get('description', ''),
            uploaded_by=self.user
        )
        return self.get_document_version_data(version)

    def _record_upload_audit(self, document):
        """
        Best-effort audit entry for uploads; never blocks the upload itself.
        """
        try:
            from apps.audit_logs.services import AuditLogService
            AuditLogService.record(
                'create',
                self.user,
                entity=document,
                entity_type='Document',
                organization=self.organization,
                branch=document.branch,
                ip_address=self.request.META.get('REMOTE_ADDR'),
                request_path=self.request.path[:255],
                user_agent=(self.request.META.get('HTTP_USER_AGENT') or '')[:65535],
                new_values={
                    'file_name': document.file_name,
                    'file_size': document.file_size,
                    'document_type': document.document_type,
                },
                notes='Document uploaded',
            )
        except Exception:
            logger.exception('Document upload audit logging failed')

    def get_document_data(self, document):
        """
        Get document data for API responses.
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
            'related_entity_id': (
                str(document.related_entity_id) if document.related_entity_id else None
            ),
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

    def get_document_version_data(self, version):
        """
        Get document version data for API responses.
        """
        return {
            'id': str(version.id),
            'document': {
                'id': str(version.document.id),
                'title': version.document.title,
            },
            'version_number': version.version_number,
            'file_name': version.file_name,
            'file_size': version.file_size,
            'file_size_display': (
                version.get_file_size_display()
                if hasattr(version, 'get_file_size_display')
                else f"{version.file_size} bytes"
            ),
            'download_url': f'/api/v1/documents/versions/{version.pk}/download/',
            'description': version.description,
            'uploaded_by': {
                'id': str(version.uploaded_by.id) if version.uploaded_by else None,
                'email': version.uploaded_by.email if version.uploaded_by else None,
            } if version.uploaded_by else None,
            'created_at': version.created_at.isoformat(),
        }
