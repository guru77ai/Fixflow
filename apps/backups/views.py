"""
Views for the backups application.

Backups contain the entire database and are platform-wide, privileged
operations: create, list, download, and delete are restricted to platform
operators (active staff superusers) via PlatformOperatorPermission.
"""
import os

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import FileResponse
from django.shortcuts import redirect
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import PlatformOperatorPermission
from .models import Backup
from .selectors import BackupSelector
from .services import BackupService


def _is_platform_operator(user):
    return user.is_authenticated and user.is_staff and user.is_superuser


def _backup_directory():
    return os.path.realpath(os.path.join(settings.BASE_DIR, 'backups'))


def _is_within_backup_directory(path):
    if not path:
        return False
    resolved = os.path.realpath(path)
    return resolved == _backup_directory() or resolved.startswith(_backup_directory() + os.sep)


# Frontend Views

@login_required
@user_passes_test(_is_platform_operator)
def backup_list_view(request):
    """
    List all backups the user's organizations own.
    """
    selector = BackupSelector(request)
    backups = selector.get_backups()

    context = {
        'page_title': _('Backups'),
        'backups': backups,
    }

    return render(request, 'backups/list.html', context)


@login_required
@user_passes_test(_is_platform_operator)
def backup_create_view(request):
    """
    Create a new backup.
    """
    if request.method == 'POST':
        service = BackupService(request)
        backup = service.create_backup(
            description=request.POST.get('description', ''),
            backup_type='manual'
        )

        if backup:
            messages.success(request, _('Backup created successfully.'))
            return redirect('backup_list')
        else:
            messages.error(request, _('Failed to create backup.'))
            return redirect('backup_list')

    context = {
        'page_title': _('Create Backup'),
    }

    return render(request, 'backups/create.html', context)


@login_required
@user_passes_test(_is_platform_operator)
def backup_download_view(request, pk):
    """
    Download a backup file after validating ownership and path containment.
    """
    backup = Backup.objects.filter(pk=pk).first()

    selector = BackupSelector(request)
    if backup is None or not selector.has_backup_access(backup):
        messages.error(request, _('You do not have access to this backup.'))
        return redirect('backup_list')

    file_path = backup.file_path
    if not _is_within_backup_directory(file_path) or not os.path.isfile(file_path):
        messages.error(request, _('Backup file not found.'))
        return redirect('backup_list')

    response = FileResponse(
        open(file_path, 'rb'),
        content_type='application/octet-stream',
        as_attachment=True,
        filename=os.path.basename(backup.file_name),
    )
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@login_required
@user_passes_test(_is_platform_operator)
def backup_delete_view(request, pk):
    """
    Delete a backup.
    """
    backup = Backup.objects.filter(pk=pk).first()

    selector = BackupSelector(request)
    if backup is None or not selector.has_backup_access(backup):
        messages.error(request, _('You do not have access to this backup.'))
        return redirect('backup_list')

    if request.method == 'POST':
        # Soft delete
        backup.is_active = False
        backup.save()
        messages.success(request, _('Backup deleted successfully.'))
        return redirect('backup_list')

    context = {
        'page_title': _('Delete Backup'),
        'backup': backup,
    }

    return render(request, 'backups/delete.html', context)


# API Views

class BackupListAPIView(APIView):
    """
    API endpoint for listing and creating backups.
    Restricted to organization administrators.
    """
    permission_classes = [IsAuthenticated, PlatformOperatorPermission]

    def get(self, request):
        selector = BackupSelector(request)
        backups = selector.get_backups()
        return Response(backups)

    def post(self, request):
        service = BackupService(request)
        backup = service.create_backup(
            description=request.data.get('description', ''),
            backup_type='manual'
        )
        if backup:
            return Response(backup, status=status.HTTP_201_CREATED)
        return Response(
            {'error': 'Failed to create backup'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


class BackupDetailAPIView(APIView):
    """
    API endpoint for backup details.
    Restricted to organization administrators.
    """
    permission_classes = [IsAuthenticated, PlatformOperatorPermission]

    def get(self, request, pk):
        selector = BackupSelector(request)
        backup = selector.get_backup(pk)
        if backup:
            return Response(backup)
        return Response({'error': 'Backup not found'}, status=status.HTTP_404_NOT_FOUND)

    def delete(self, request, pk):
        selector = BackupSelector(request)
        backup = Backup.objects.filter(pk=pk).first()
        if backup is None or not selector.has_backup_access(backup):
            return Response({'error': 'Backup not found'}, status=status.HTTP_404_NOT_FOUND)
        success = BackupService(request).delete_backup(pk)
        if success:
            return Response({'message': 'Backup deleted successfully'})
        return Response({'error': 'Backup not found'}, status=status.HTTP_404_NOT_FOUND)
