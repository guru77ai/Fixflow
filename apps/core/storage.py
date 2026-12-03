"""
Storage helpers for user uploads.

Uploads get randomized names (UUIDs) and are grouped under the owning
tenant, so user-controlled filenames never reach the filesystem and files
are not enumerable or predictable.
"""
import uuid

from apps.core.file_validation import get_extension


def tenant_upload_path(instance, filename):
    """
    FileField upload_to callback: uploads/<tenant-id>/<uuid>.<ext>

    Works for any instance exposing `organization` (or a nullable one);
    falls back to 'shared' when no organization is set (e.g. platform files).
    """
    organization = getattr(instance, 'organization', None)
    tenant_id = str(organization.pk) if organization else 'shared'
    ext = get_extension(filename)
    return f'uploads/{tenant_id}/{uuid.uuid4().hex}{ext}'


def versioned_upload_path(instance, filename):
    """upload_to callback for document versions (nested under the document)."""
    organization = getattr(instance, 'organization', None)
    document = getattr(instance, 'document', None)
    document_org = getattr(document, 'organization', None) if document else None
    tenant_id = str((organization or document_org).pk) if (organization or document_org) else 'shared'
    ext = get_extension(filename)
    return f'uploads/{tenant_id}/versions/{uuid.uuid4().hex}{ext}'
