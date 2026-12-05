"""
Views for the documents application.
"""
import logging

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit_logs.services import AuditLogService
from rest_framework.exceptions import PermissionDenied, ValidationError
from . import access
from .models import Document, DocumentVersion
from .selectors import DocumentSelector
from .services import DocumentService
from apps.core.api_base import TenantAPIView
from apps.core.file_serving import serve_file_attachment

logger = logging.getLogger('apps.security')


# Frontend Views

@login_required
def document_list_view(request):
    """
    List all documents for the resolved organization.
    """
    selector = DocumentSelector(request)
    filters = {}
    search = (request.GET.get('search') or '').strip()
    if search:
        filters['search'] = search
    document_type = request.GET.get('document_type')
    if document_type:
        filters['document_type'] = document_type
    status = request.GET.get('status')
    if status == 'approved':
        filters['is_approved'] = True
    elif status == 'pending':
        filters['is_approved'] = False
    documents = selector.get_documents(**filters)

    context = {
        'page_title': _('Documents'),
        'documents': documents,
    }

    return render(request, 'documents/list.html', context)


# API Views

class DocumentListAPIView(TenantAPIView):
    """
    API endpoint for listing documents.
    """
    
    def get(self, request):
        selector = DocumentSelector(request)
        documents = selector.get_documents()
        return Response(documents)


class DocumentDetailAPIView(TenantAPIView):
    """
    API endpoint for document details.
    """
    
    def get(self, request, pk):
        selector = DocumentSelector(request)
        document = selector.get_document(pk)
        if document:
            return Response(document)
        return Response({'error': 'Document not found'}, status=status.HTTP_404_NOT_FOUND)


class DocumentUploadAPIView(TenantAPIView):
    """
    Multipart upload endpoint. Validation (size, extension, content) and
    tenant scoping are enforced by DocumentService.upload_document.
    """
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        file = request.FILES.get('file')
        if file is None:
            return Response(
                {'error': 'A file is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = {
            key: value
            for key, value in request.data.items()
            if key != 'file'
        }
        try:
            document = DocumentService(request).upload_document(file, data)
        except (PermissionDenied, ValidationError):
            raise
        except Exception:
            logger.exception('Document upload failed')
            return Response(
                {'error': 'Upload failed.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return Response(document, status=status.HTTP_201_CREATED)


class DocumentDownloadAPIView(TenantAPIView):
    """
    Authorization-checked file download. The lookup is bound to the shared
    authorized queryset, so a document ID alone never grants access and
    files are never served from their public media URL.
    """

    def get(self, request, pk):
        organization = getattr(request, 'organization', None)
        queryset = access.get_authorized_documents(request.user, organization)
        document = queryset.filter(pk=pk).first() if queryset is not None else None
        if document is None:
            return Response(
                {'error': 'Document not found'},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not document.file:
            return Response(
                {'error': 'Document has no file'},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not document.file.storage.exists(document.file.name):
            return Response(
                {'error': 'Document file is missing'},
                status=status.HTTP_404_NOT_FOUND,
            )

        AuditLogService.record(
            'read',
            request.user,
            entity=document,
            entity_type='Document',
            organization=document.organization,
            branch=document.branch,
            ip_address=request.META.get('REMOTE_ADDR'),
            request_path=request.path[:255],
            user_agent=(request.META.get('HTTP_USER_AGENT') or '')[:65535],
            notes='Document downloaded',
        )

        return serve_file_attachment(document.file, document.file_name)


class DocumentVersionListAPIView(TenantAPIView):
    """
    List versions of a document under the same authorization policy as
    the parent document.
    """

    def get(self, request, pk):
        organization = getattr(request, 'organization', None)
        queryset = access.get_authorized_documents(request.user, organization)
        document = queryset.filter(pk=pk).first() if queryset is not None else None
        if document is None:
            return Response(
                {'error': 'Document not found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        versions = DocumentVersion.objects.filter(document=document)
        selector = DocumentSelector(request)
        return Response([
            selector.get_document_version_data(version)
            for version in versions.order_by('-version_number')
        ])


class DocumentVersionDownloadAPIView(TenantAPIView):
    """
    Download a document version. Authorization matches the parent
    document and the version must belong to that document: a version ID
    from another document is never accepted.
    """

    def get(self, request, pk):
        organization = getattr(request, 'organization', None)
        queryset = access.get_authorized_documents(request.user, organization)
        version = None
        if queryset is not None:
            version = DocumentVersion.objects.filter(
                pk=pk, document__in=queryset
            ).select_related('document').first()
        if version is None:
            return Response(
                {'error': 'Document version not found'},
                status=status.HTTP_404_NOT_FOUND,
            )

        document = version.document
        if not version.file:
            return Response(
                {'error': 'Version has no file'},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not version.file.storage.exists(version.file.name):
            return Response(
                {'error': 'Version file is missing'},
                status=status.HTTP_404_NOT_FOUND,
            )

        AuditLogService.record(
            'read',
            request.user,
            entity=document,
            entity_type='DocumentVersion',
            organization=document.organization,
            branch=document.branch,
            ip_address=request.META.get('REMOTE_ADDR'),
            request_path=request.path[:255],
            user_agent=(request.META.get('HTTP_USER_AGENT') or '')[:65535],
            notes=f'Document version {version.version_number} downloaded',
        )

        return serve_file_attachment(version.file, version.file_name)
