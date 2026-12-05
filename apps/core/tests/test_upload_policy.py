"""
Upload-policy regression tests (Phase 7).

Every ModelForm that can persist a FileField/ImageField must enforce the
centralized upload policy (apps.core.forms.UploadPolicyMixin), and the
policy itself must reject oversized files, mismatched content, malformed
images, oversized dimensions, and path-traversal filenames.
"""
import importlib
import io
import pkgutil

from django import forms as django_forms
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from PIL import Image

from apps.core.file_validation import validate_upload, validate_upload_django
from apps.core.forms import UploadPolicyMixin


def _png_bytes(size=(4, 4)):
    buf = io.BytesIO()
    Image.new('RGB', size, color=(1, 2, 3)).save(buf, format='PNG')
    return buf.getvalue()


def _iter_form_modules():
    import apps
    for module_info in pkgutil.walk_packages(apps.__path__, prefix='apps.'):
        if module_info.name.endswith('.forms'):
            yield module_info.name


def _collect_violations():
    """
    Static gate helper: any ModelForm whose model fields include a
    FileField/ImageField must mix in UploadPolicyMixin.
    """
    violations = []
    seen = set()
    for module_name in _iter_form_modules():
        try:
            module = importlib.import_module(module_name)
        except Exception:
            continue
        for attr in vars(module).values():
            if not isinstance(attr, type) or not issubclass(attr, django_forms.ModelForm):
                continue
            if attr in seen:
                continue
            seen.add(attr)
            model = getattr(getattr(attr, 'Meta', None), 'model', None)
            fields = getattr(getattr(attr, 'Meta', None), 'fields', None)
            if model is None or fields is None or fields == '__all__':
                continue
            if not isinstance(fields, (list, tuple)):
                continue
            upload_fields = [
                f.name for f in model._meta.get_fields()
                if getattr(f, 'is_relation', False) is False
                and f.__class__.__name__ in ('FileField', 'ImageField')
            ]
            if not upload_fields:
                continue
            if not any(name in fields for name in upload_fields):
                continue
            if not issubclass(attr, UploadPolicyMixin):
                violations.append(f'{module_name}.{attr.__name__}')
    return violations


class UploadMixinCoverageTestCase(SimpleTestCase):
    def test_every_form_with_uploads_uses_policy_mixin(self):
        violations = _collect_violations()
        self.assertEqual(
            violations, [],
            'ModelForms with FileField/ImageField must inherit UploadPolicyMixin: '
            + ', '.join(violations),
        )


class UploadMixinFunctionalTest(SimpleTestCase):
    def test_user_profile_form_rejects_malformed_avatar(self):
        from apps.accounts.forms import UserProfileForm
        form = UserProfileForm(data={}, files={
            'avatar': SimpleUploadedFile(
                'broken.png', b'\x89PNG\r\n\x1a\ngarbage', content_type='image/png'
            ),
        })
        self.assertFalse(form.is_valid())
        self.assertTrue(form.errors.get('avatar'), form.errors)

    def test_user_profile_form_rejects_disallowed_extension(self):
        from apps.accounts.forms import UserProfileForm
        form = UserProfileForm(data={}, files={
            'avatar': SimpleUploadedFile('shell.svg', b'<svg/>', content_type='image/svg+xml'),
        })
        self.assertFalse(form.is_valid())
        self.assertTrue(form.errors.get('avatar'), form.errors)


class ValidateUploadTestCase(SimpleTestCase):
    def test_valid_png_passes(self):
        file = SimpleUploadedFile('ok.png', _png_bytes(), content_type='image/png')
        name = validate_upload(file, max_size_mb=1, allowed_extensions={'.png'})
        self.assertEqual(name, 'ok.png')

    def test_oversized_file_rejected(self):
        file = SimpleUploadedFile('big.bin', b'x' * 1024, content_type='application/octet-stream')
        with self.assertRaises(Exception):
            validate_upload(file, max_size_mb=0, allowed_extensions={'.bin'})

    def test_disallowed_extension_rejected(self):
        file = SimpleUploadedFile('evil.svg', b'<svg/>', content_type='image/svg+xml')
        with self.assertRaises(Exception):
            validate_upload(file, allowed_extensions={'.png'})

    def test_extension_content_mismatch_rejected(self):
        file = SimpleUploadedFile('fake.pdf', b'not a pdf at all', content_type='application/pdf')
        with self.assertRaises(Exception):
            validate_upload(file, allowed_extensions={'.pdf'})

    def test_malformed_image_rejected(self):
        file = SimpleUploadedFile('broken.png', b'\x89PNG\r\n\x1a\n' +
                                  b'garbage', content_type='image/png')
        with self.assertRaises(Exception):
            validate_upload(file, allowed_extensions={'.png'})

    def test_oversized_image_dimensions_rejected(self):
        with_image = SimpleUploadedFile('huge.png', _png_bytes(
            size=(12000, 12000)), content_type='image/png')
        with self.assertRaises(Exception):
            validate_upload(with_image, allowed_extensions={'.png'}, max_megapixels=24)

    def test_path_traversal_filename_sanitized(self):
        file = SimpleUploadedFile('../../etc/passwd.txt', b'hello', content_type='text/plain')
        name = validate_upload(file, allowed_extensions={'.txt'})
        self.assertNotIn('/', name)
        self.assertNotIn('..', name)

    def test_django_variant_raises_django_validation_error(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        file = SimpleUploadedFile('evil.svg', b'<svg/>', content_type='image/svg+xml')
        with self.assertRaises(DjangoValidationError):
            validate_upload_django(file, allowed_extensions={'.png'})


def _zip_bytes(members):
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        for name, data in members:
            zf.writestr(name, data)
    return buf.getvalue()


class ArchiveAndFormatValidationTestCase(SimpleTestCase):
    """Phase 8: content-structure validation for container formats."""

    def test_valid_docx_accepted(self):
        content = _zip_bytes([
            ('[Content_Types].xml', b'<?xml version="1.0"?><Types/>'),
            ('word/document.xml', b'<doc/>'),
        ])
        content_type = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        file = SimpleUploadedFile('real.docx', content, content_type=content_type)
        self.assertEqual(validate_upload(file, allowed_extensions={'.docx'}), 'real.docx')

    def test_generic_zip_rejected_as_docx(self):
        content = _zip_bytes([('random.txt', b'just a zip')])
        file = SimpleUploadedFile('fake.docx', content, content_type='application/octet-stream')
        with self.assertRaises(Exception):
            validate_upload(file, allowed_extensions={'.docx'})

    def test_corrupt_docx_rejected(self):
        file = SimpleUploadedFile('corrupt.docx', b'PK\x03\x04broken',
                                  content_type='application/octet-stream')
        with self.assertRaises(Exception):
            validate_upload(file, allowed_extensions={'.docx'})

    def test_valid_gz_accepted(self):
        import gzip
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode='wb') as gz:
            gz.write(b'hello compressed world' * 10)
        file = SimpleUploadedFile('data.gz', buf.getvalue(), content_type='application/gzip')
        self.assertEqual(validate_upload(file, allowed_extensions={'.gz'}), 'data.gz')

    def test_corrupt_gz_rejected(self):
        file = SimpleUploadedFile('bad.gz', b'\x1f\x8bnot-really-gzip-data',
                                  content_type='application/gzip')
        with self.assertRaises(Exception):
            validate_upload(file, allowed_extensions={'.gz'})

    def test_legacy_doc_requires_ole2_signature(self):
        file = SimpleUploadedFile('legacy.doc', b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' +
                                  b'\x00' * 512, content_type='application/msword')
        validate_upload(file, allowed_extensions={'.doc'})
        fake = SimpleUploadedFile('fake.doc', b'MZfake executable',
                                  content_type='application/msword')
        with self.assertRaises(Exception):
            validate_upload(fake, allowed_extensions={'.doc'})

    def test_valid_csv_accepted(self):
        file = SimpleUploadedFile('data.csv', b'a,b,c\n1,2,3\n', content_type='text/csv')
        self.assertEqual(validate_upload(file, allowed_extensions={'.csv'}), 'data.csv')

    def test_binary_csv_rejected(self):
        payload = bytes(range(256)) * 4
        file = SimpleUploadedFile('binary.csv', payload, content_type='text/csv')
        with self.assertRaises(Exception):
            validate_upload(file, allowed_extensions={'.csv'})

    def test_non_utf8_text_rejected(self):
        file = SimpleUploadedFile('latin.txt', b'caf\xe9 \xff\xfe', content_type='text/plain')
        with self.assertRaises(Exception):
            validate_upload(file, allowed_extensions={'.txt'})

    def test_ods_requires_structure(self):
        file = SimpleUploadedFile('fake.ods', _zip_bytes(
            [('junk.txt', b'x')]), content_type='application/vnd.oasis.opendocument.spreadsheet')
        with self.assertRaises(Exception):
            validate_upload(file, allowed_extensions={'.ods'})
        real = SimpleUploadedFile('real.ods', _zip_bytes([
            ('mimetype', b'application/vnd.oasis.opendocument.spreadsheet'),
            ('content.xml', b'<?xml version="1.0"?><office/>'),
        ]), content_type='application/vnd.oasis.opendocument.spreadsheet')
        self.assertEqual(validate_upload(real, allowed_extensions={'.ods'}), 'real.ods')
