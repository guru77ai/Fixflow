"""
Phase 5 regression tests: upload validation, tenant-checked downloads,
XSS inertness in the documents list template, and audit coverage.
"""
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.template import Context, Template
from django.test import RequestFactory, override_settings
from django.urls import reverse

from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.test import APIClient
from rest_framework.test import APITestCase

from apps.audit_logs.models import AuditLog
from apps.core.tests.utils import TenantTestCaseMixin
from apps.documents.models import Document
from apps.documents.services import DocumentService

MEDIA_ROOT = tempfile.mkdtemp(prefix='fixflow-test-media-')


def _png_bytes():  # noqa: E302
    from PIL import Image
    import io
    buf = io.BytesIO()
    Image.new('RGB', (4, 4), color=(10, 20, 30)).save(buf, format='PNG')
    return buf.getvalue()


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class DocumentUploadServiceTests(TenantTestCaseMixin, APITestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def _request(self):
        request = self.factory.post('/documents/upload/')
        request.user = self.user
        request.organization = self.organization
        request.branch = self.branch
        return request

    def test_valid_png_upload_stores_randomized_tenant_path(self):
        file = SimpleUploadedFile('invoice report.png', _png_bytes(), content_type='image/png')
        document = DocumentService(self._request()).upload_document(file, {'title': 'Invoice'})
        self.assertIn('download_url', document)
        self.assertNotIn('file_url', document)
        stored = Document.objects.get(pk=document['id'])
        self.assertIn(f'uploads/{self.organization.pk}/', stored.file.name)
        self.assertNotIn('invoice report', stored.file.name)
        self.assertEqual(stored.organization, self.organization)

    def test_path_traversal_filename_is_sanitized(self):
        file = SimpleUploadedFile('../../etc/passwd.txt', b'hello', content_type='text/plain')
        data = DocumentService(self._request()).upload_document(file, {})
        self.assertEqual(data['file_name'], 'passwd.txt')

    def test_svg_upload_is_rejected(self):
        file = SimpleUploadedFile(
            'payload.svg',
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            content_type='image/svg+xml',
        )
        with self.assertRaises(ValidationError):
            DocumentService(self._request()).upload_document(file, {})

    def test_html_upload_is_rejected(self):
        file = SimpleUploadedFile('evil.html', b'<script>alert(1)</script>',
                                  content_type='text/html')
        with self.assertRaises(ValidationError):
            DocumentService(self._request()).upload_document(file, {})

    def test_executable_extension_is_rejected(self):
        file = SimpleUploadedFile('tool.exe', b'MZ\x90\x00',
                                  content_type='application/octet-stream')
        with self.assertRaises(ValidationError):
            DocumentService(self._request()).upload_document(file, {})

    def test_oversized_file_is_rejected(self):
        file = SimpleUploadedFile('big.pdf', b'%PDF-1.4 ' + b'A' *
                                  (11 * 1024 * 1024), content_type='application/pdf')
        with self.assertRaises(ValidationError):
            DocumentService(self._request()).upload_document(file, {})

    def test_pdf_with_non_pdf_content_is_rejected(self):
        file = SimpleUploadedFile('fake.pdf', b'just some text', content_type='application/pdf')
        with self.assertRaises(ValidationError):
            DocumentService(self._request()).upload_document(file, {})

    def test_corrupt_image_is_rejected(self):
        file = SimpleUploadedFile(
            'broken.png', b'\x89PNG\r\n\x1a\nnot-really-a-png', content_type='image/png')
        with self.assertRaises(ValidationError):
            DocumentService(self._request()).upload_document(file, {})

    def test_branch_of_other_organization_is_rejected(self):
        file = SimpleUploadedFile('doc.txt', b'hello', content_type='text/plain')
        with self.assertRaises(PermissionDenied):
            DocumentService(self._request()).upload_document(
                file, {'branch_id': str(self.other_branch.pk)}
            )

    def test_raw_branch_id_string_never_reaches_fk(self):
        file = SimpleUploadedFile('doc.txt', b'hello', content_type='text/plain')
        with self.assertRaises(ValidationError):
            DocumentService(self._request()).upload_document(
                file, {'branch_id': 'not-a-uuid'}
            )
        self.assertFalse(Document.objects.filter(branch__isnull=False).exists())

    def test_missing_organization_context_fails_closed(self):
        request = self.factory.post('/documents/upload/')
        request.user = self.user
        request.organization = None
        file = SimpleUploadedFile('doc.txt', b'hello', content_type='text/plain')
        with self.assertRaises(ValidationError):
            DocumentService(request).upload_document(file, {})

    def test_upload_writes_audit_log(self):
        file = SimpleUploadedFile('audited.txt', b'hello', content_type='text/plain')
        data = DocumentService(self._request()).upload_document(file, {})
        self.assertTrue(
            AuditLog.objects.filter(
                entity_type='Document',
                entity_id=data['id'],
                action='create',
                organization=self.organization,
            ).exists()
        )


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class DocumentDownloadAPITests(TenantTestCaseMixin, APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.force_login(self.user)
        self.headers = {
            'HTTP_X_ORGANIZATION_ID': str(self.organization.pk),
            'HTTP_X_BRANCH_ID': str(self.branch.pk),
        }
        self.document = Document.objects.create(
            document_type='other',
            file=SimpleUploadedFile('report.txt', b'file-body', content_type='text/plain'),
            file_name='report.txt',
            file_size=9,
            title='Report',
            organization=self.organization,
            branch=self.branch,
            uploaded_by=self.user,
        )

    def test_download_serves_attachment_with_nosniff(self):
        url = reverse('documents:api_download', args=[self.document.pk])
        response = self.client.get(url, **self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment', response['Content-Disposition'])
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(b''.join(response.streaming_content), b'file-body')

    def test_cross_tenant_download_returns_404(self):
        other_client = APIClient()
        other_client.force_login(self.other_user)
        url = reverse('documents:api_download', args=[self.document.pk])
        response = other_client.get(url, **{
            'HTTP_X_ORGANIZATION_ID': str(self.other_organization.pk),
            'HTTP_X_BRANCH_ID': str(self.other_branch.pk),
        })
        self.assertEqual(response.status_code, 404)

    def test_anonymous_download_is_unauthorized(self):
        client = APIClient()
        url = reverse('documents:api_download', args=[self.document.pk])
        response = client.get(url, **self.headers)
        self.assertEqual(response.status_code, 401)

    def test_download_writes_audit_log(self):
        url = reverse('documents:api_download', args=[self.document.pk])
        self.client.get(url, **self.headers)
        self.assertTrue(
            AuditLog.objects.filter(
                entity_type='Document',
                entity_id=self.document.pk,
                action='read',
            ).exists()
        )


class DocumentXSSInertnessTests(TenantTestCaseMixin, APITestCase):
    """Hostile document titles/refs must render escaped in the list template."""

    def _render(self, document):
        template = Template(
            '{% for doc in documents %}'
            '{{ doc.title }}|{{ doc.reference_number }}|{{ doc.file_name }}'
            '{% endfor %}'
        )
        return template.render(Context({'documents': [document]}))

    def test_hostile_title_is_escaped(self):
        payload = '<script>alert("xss")</script>'
        document = {
            'title': payload,
            'reference_number': '"><img src=x onerror=alert(1)>',
            'file_name': '<<script>file.txt',
        }
        rendered = self._render(document)
        self.assertNotIn('<script>', rendered)
        self.assertIn('&lt;script&gt;', rendered)
        self.assertNotIn('<img', rendered)

    def test_document_list_view_renders_with_hostile_data(self):
        from django.test import Client

        Document.objects.create(
            document_type='other',
            file_name='evil-<script>.txt',
            file_size=1,
            title='<script>alert(1)</script>',
            organization=self.organization,
            uploaded_by=self.user,
        )
        client = Client()
        client.force_login(self.user)
        session = client.session
        session['organization_id'] = str(self.organization.pk)
        session['branch_id'] = str(self.branch.pk)
        session.save()
        response = client.get(reverse('documents:list'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertNotIn('<script>alert(1)</script>', content)
        self.assertIn('&lt;script&gt;', content)
