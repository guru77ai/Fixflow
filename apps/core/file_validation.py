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

# Archive/content-structure limits (Phase 8): a valid magic prefix is not
# sufficient for container formats.
MAX_ARCHIVE_ENTRIES = 500
MAX_ARCHIVE_UNCOMPRESSED_MB = 200
MAX_ZIP_COMPRESSION_RATIO = 200
MAX_GZ_COMPRESSION_RATIO = 1000
MAX_TEXT_CONTROL_RATIO = 0.05
TEXT_ALLOWED_CONTROL_CHARS = set('\t\n\r')

# Required archive members for structured document formats.
_ZIP_STRUCTURE_REQUIREMENTS = {
    '.docx': ['[Content_Types].xml', 'word/'],
    '.xlsx': ['[Content_Types].xml', 'xl/'],
    '.ods': ['mimetype', 'content.xml'],
}

# OLE2 compound-document signature for legacy Office formats.
OLE2_SIGNATURE = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'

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
    '.doc': [OLE2_SIGNATURE],
    '.xls': [OLE2_SIGNATURE],
    '.docx': [b'PK\x03\x04'],
    '.xlsx': [b'PK\x03\x04'],
    '.ods': [b'PK\x03\x04'],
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


def _validate_text(file):
    """Text/CSV: must decode as UTF-8 and be free of binary payloads."""
    try:
        file.seek(0)
        raw = file.read()
        file.seek(0)
    except (OSError, ValueError):
        raise ValidationError('Uploaded file is unreadable.')
    try:
        raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValidationError('Text files must be valid UTF-8.')
    if not raw:
        return
    control = sum(
        1 for byte in raw
        if byte < 0x20 and chr(byte) not in TEXT_ALLOWED_CONTROL_CHARS
    )
    if control / len(raw) > MAX_TEXT_CONTROL_RATIO:
        raise ValidationError('Text file contains binary content.')


def _validate_zip_container(file, ext):
    """
    ZIP-based formats: entry count, uncompressed size, and compression
    ratio limits; structured formats must also contain their required
    members (a bare ZIP header is not enough for OOXML/ODF).
    """
    import zipfile
    try:
        file.seek(0)
        archive = zipfile.ZipFile(file)
        file.seek(0)
    except (zipfile.BadZipFile, OSError, ValueError):
        raise ValidationError('Corrupted archive file.')

    with archive:
        entries = archive.infolist()
        if len(entries) > MAX_ARCHIVE_ENTRIES:
            raise ValidationError('Archive contains too many entries.')
        total_uncompressed = 0
        total_compressed = 0
        for entry in entries:
            if entry.file_size > MAX_ARCHIVE_UNCOMPRESSED_MB * 1024 * 1024:
                raise ValidationError('Archive entry is too large.')
            total_uncompressed += entry.file_size
            total_compressed += entry.compress_size
        if total_uncompressed > MAX_ARCHIVE_UNCOMPRESSED_MB * 1024 * 1024:
            raise ValidationError('Archive decompresses to an unbounded size.')
        if total_compressed > 0:
            ratio = total_uncompressed / total_compressed
            if ratio > MAX_ZIP_COMPRESSION_RATIO:
                raise ValidationError('Archive compression ratio is suspicious.')

        if ext in _ZIP_STRUCTURE_REQUIREMENTS:
            names = [entry.filename for entry in entries]
            for required in _ZIP_STRUCTURE_REQUIREMENTS[ext]:
                if not any(name == required or name.startswith(required) for name in names):
                    raise ValidationError('File does not match its document format.')


def _validate_gzip(file, max_size_mb):
    """gzip: bounded decompression and a sane compression ratio."""
    import gzip
    max_uncompressed = max(max_size_mb, 1) * 1024 * 1024 * 10
    try:
        file.seek(0)
        with gzip.GzipFile(fileobj=file) as gz:
            decompressed = 0
            while True:
                chunk = gz.read(1024 * 1024)
                if not chunk:
                    break
                decompressed += len(chunk)
                if decompressed > max_uncompressed:
                    raise ValidationError('Archive decompresses to an unbounded size.')
        file.seek(0)
    except ValidationError:
        raise
    except (OSError, EOFError, gzip.BadGzipFile, ValueError):
        raise ValidationError('Corrupted archive file.')

    try:
        compressed_size = file.size or 0
    except (OSError, ValueError):
        compressed_size = 0
    if compressed_size > 0 and decompressed / compressed_size > MAX_GZ_COMPRESSION_RATIO:
        raise ValidationError('Archive compression ratio is suspicious.')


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

    # Content-structure validation beyond the magic prefix (Phase 8).
    if ext in {'.txt', '.csv'}:
        _validate_text(file)
    elif ext == '.gz':
        _validate_gzip(file, max_size_mb)
    elif ext in {'.zip', '.docx', '.xlsx', '.ods'}:
        _validate_zip_container(file, ext)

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
