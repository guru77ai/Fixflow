"""
Centralized upload validation for FileField/ImageField content.

Every user-supplied upload must pass through `validate_upload` before it is
persisted. Validation is fail-closed: size limits, extension allow-lists,
basename sanitization, magic-byte content checks, and (for images) full
Pillow decoding. Client-declared MIME types are never trusted.
"""
import os

from django.core.exceptions import ValidationError as DjangoValidationError
from PIL import Image, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

# Hard default; callers may lower it via max_size_mb.
DEFAULT_MAX_SIZE_MB = 10

# Shared per-purpose extension profiles. Callers with stricter workflows
# should pass narrower allow-lists, never broader ones.
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp'}
DOCUMENT_EXTENSIONS = {
    '.pdf', '.doc', '.docx', '.txt', '.csv',
    '.xls', '.xlsx', '.ods',
    '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp',
    '.zip', '.gz',
}

# Upper bound on accepted image dimensions (megapixels). Guards against
# decompression bombs beyond Pillow's own conservative threshold.
DEFAULT_MAX_MEGAPIXELS = 24

# Extension → list of accepted magic-byte signatures (prefix match).
_MAGIC_BYTES = {
    '.pdf': [b'%PDF-'],
    '.png': [b'\x89PNG\r\n\x1a\n'],
    '.jpg': [b'\xff\xd8\xff'],
    '.jpeg': [b'\xff\xd8\xff'],
    '.gif': [b'GIF87a', b'GIF89a'],
    '.webp': [b'RIFF'],
    '.bmp': [b'BM'],
    '.zip': [b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08'],
    '.docx': [b'PK\x03\x04'],
    '.xlsx': [b'PK\x03\x04'],
    '.gz': [b'\x1f\x8b'],
}

# Extensions that are dangerous regardless of claimed type (HTML/SVG can
# carry script payloads; executables and scripts are never legitimate
# uploads in this application).
BLOCKED_EXTENSIONS = {
    '.html', '.htm', '.svg', '.xhtml', '.js', '.mjs', '.css', '.xml',
    '.exe', '.dll', '.so', '.bat', '.cmd', '.sh', '.ps1', '.py', '.php',
    '.jsp', '.asp', '.aspx', '.wsf', '.vbs',
}


def sanitize_basename(name):
    """Strip directory components and dangerous characters from a filename."""
    base = os.path.basename(name or '')
    base = base.replace('\\', '_').replace('/', '_').replace('..', '_')
    base = ''.join(
        ch if (ch.isalnum() or ch in ' ._-') else '_' for ch in base
    ).strip(' ._')
    return base or 'upload'


def get_extension(name):
    return os.path.splitext(name or '')[1].lower()


def validate_upload(file, *, max_size_mb=DEFAULT_MAX_SIZE_MB, allowed_extensions=None,
                    allow_images=True, max_megapixels=DEFAULT_MAX_MEGAPIXELS):
    """
    Validate an uploaded file. Raises rest_framework ValidationError on any
    failure. Returns the sanitized basename.
    """
    if file is None:
        raise ValidationError('No file provided.')

    max_size = max_size_mb * 1024 * 1024
    try:
        file_size = file.size
    except (OSError, ValueError):
        raise ValidationError('Uploaded file is unreadable.')
    if file_size is None or file_size <= 0:
        raise ValidationError('Uploaded file is empty.')
    if file_size > max_size:
        raise ValidationError(f'File exceeds the maximum size of {max_size_mb}MB.')

    original_name = file.name or ''
    ext = get_extension(original_name)

    if ext in BLOCKED_EXTENSIONS:
        raise ValidationError('This file type is not allowed.')
    if allowed_extensions is not None and ext not in allowed_extensions:
        raise ValidationError('This file type is not allowed.')

    # Read the header for content inspection.
    try:
        file.seek(0)
        header = file.read(16) or b''
        file.seek(0)
    except (OSError, ValueError):
        raise ValidationError('Uploaded file is unreadable.')

    if not header:
        raise ValidationError('Uploaded file is empty.')

    expected = _MAGIC_BYTES.get(ext)
    if expected and not any(header.startswith(sig) for sig in expected):
        raise ValidationError('File content does not match its type.')

    # Images must fully decode with Pillow; this rejects polyglots and
    # truncated or hostile image payloads.
    if allow_images and ext in {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp'}:
        try:
            file.seek(0)
            with Image.open(file) as img:
                img.verify()
            file.seek(0)
            with Image.open(file) as img:
                img.load()
            file.seek(0)
        except (
            UnidentifiedImageError,
            OSError,
            ValueError,
            AttributeError,
            SyntaxError,
            Image.DecompressionBombError,
        ):
            raise ValidationError('Invalid or corrupted image file.')

        try:
            file.seek(0)
            with Image.open(file) as img:
                width, height = img.size
            file.seek(0)
        except (UnidentifiedImageError, OSError, ValueError, AttributeError):
            raise ValidationError('Invalid or corrupted image file.')
        if width * height > max_megapixels * 1_000_000:
            raise ValidationError('Image dimensions exceed the allowed maximum.')

    return sanitize_basename(original_name)


def validate_upload_django(file, **kwargs):
    """Model/form-level variant raising Django ValidationError."""
    try:
        return validate_upload(file, **kwargs)
    except ValidationError as exc:
        raise DjangoValidationError(exc.detail[0] if exc.detail else 'Invalid file.')
