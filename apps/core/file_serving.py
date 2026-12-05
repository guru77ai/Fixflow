"""
Safe private-file serving for authorization-checked download views.

Files are always streamed through these helpers after the caller has
verified tenant authorization; the public media URL is never the serving
path for user documents.
"""
from django.http import FileResponse

_FORBIDDEN_FILENAME_CHARS = set('\r\n"\\\x00')


def safe_download_name(name, fallback='download'):
    """
    Return a filename safe for a Content-Disposition header: control
    characters, quotes, backslashes, and line breaks are stripped.
    """
    cleaned = ''.join(
        char for char in (name or '') if char not in _FORBIDDEN_FILENAME_CHARS
    ).strip().lstrip('.')
    return cleaned[:255] or fallback


def serve_file_attachment(file_field, download_name, content_type=None):
    """
    Build a non-sniffable, forced-download FileResponse for a private
    storage file. The caller must have authorized access already.
    """
    file_handle = file_field.open('rb')
    response = FileResponse(
        file_handle,
        as_attachment=True,
        filename=safe_download_name(download_name),
    )
    response['X-Content-Type-Options'] = 'nosniff'
    if content_type and '/' in content_type and ';' not in content_type:
        response['Content-Type'] = content_type
    return response
