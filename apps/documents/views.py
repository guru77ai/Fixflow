"""
Views for the documents application.
"""
import logging

from django.contrib.auth.decorators import login_required
from django.http import FileResponse
from django.shortcuts import render
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit_logs.services import AuditLogService
from rest_framework.exceptions import PermissionDenied, ValidationError
from .models import Document
from .selectors import DocumentSelector
from .services import DocumentService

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

class DocumentListAPIView(APIView):
    """
    API endpoint for listing documents.
    """
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        selector = DocumentSelector(request)
        documents = selector.get_documents()
        return Response(documents)


class DocumentDetailAPIView(APIView):
    """
    API endpoint for document details.
    """
    permission_classes = [IsAuthenticated]
    
    def get(self, request, pk):
        selector = DocumentSelector(request)
        document = selector.get_document(pk)
        if document:
            return Response(document)
        return Response({'error': 'Document not found'}, status=status.HTTP_404_NOT_FOUND)


class DocumentUploadAPIView(APIView):
    """
    Multipart upload endpoint. Validation (size, extension, content) and
    tenant scoping are enforced by DocumentService.upload_document.
    """
    permission_classes = [IsAuthenticated]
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


class DocumentDownloadAPIView(APIView):
    """
    Authorization-checked file download. Files are never served from their
    public media URL: tenant ownership is verified here and the response is
    forced to a non-sniffable attachment.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            document = Document.objects.get(pk=pk)
        except Document.DoesNotExist:
            return Response(
                {'error': 'Document not found'},
                status=status.HTTP_404_NOT_FOUND,
            )

        organization = getattr(request, 'organization', None)
        is_platform_operator = (
            request.user.is_staff and request.user.is_superuser
        )
        if (
            document.organization is not None
            and not is_platform_operator
            and (organization is None or document.organization != organization)
        ):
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

        response = FileResponse(
            document.file.open('rb'),
            as_attachment=True,
            filename=document.file_name or 'download',
        )
        response['X-Content-Type-Options'] = 'nosniff'
        return response
