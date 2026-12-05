"""
Authorization regression tests for documents (Phase 6).

One shared policy (apps.documents.access) must govern list, detail,
versions, and downloads. Default deny applies: no organization context,
cross-tenant IDs, inactive memberships, and branch-unauthorized members
must never reach a document or its file.
"""
import io
import tempfile
from uuid import uuid4

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import (
    TenantTestCaseMixin,
    create_branch,
    create_branch_access,
    create_membership,
    create_user,
)
from apps.documents.models import Document, DocumentVersion

MEDIA_ROOT = tempfile.mkdtemp(prefix='fixflow-test-media-')

API_LIST_URL = '/api/v1/documents/'


def _file(content=b'hello document', name='doc.txt'):
    return SimpleUploadedFile(name, content)


@override_settings(MEDIA_ROOT=MEDIA_ROOT)
class DocumentAccessTest(TenantTestCaseMixin, APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.document = Document.objects.create(
            document_type='invoice',
            file=_file(),
            file_name='invoice.txt',
            file_size=14,
            title='Invoice Q1',
            organization=self.organization,
        )
        self.org_level_document = Document.objects.create(
            document_type='report',
            file=_file(),
            file_name='report.txt',
            file_size=14,
            title='Org Report',
            organization=self.organization,
            branch=None,
        )
        self.other_document = Document.objects.create(
            document_type='receipt',
            file=_file(),
            file_name='receipt.txt',
            file_size=14,
            title='Other receipt',
            organization=self.other_organization,
        )
        self.version = DocumentVersion.objects.create(
            document=self.document,
            version_number=1,
            file=_file(),
            file_name='invoice-v1.txt',
            file_size=14,
        )

    def _login(self, user):
        self.client.force_authenticate(user=user)

    def test_admin_lists_only_own_organization_documents(self):
        self._login(self.user)
        response = self.client.get(API_LIST_URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = {row['id'] for row in response.data}
        self.assertIn(str(self.document.pk), ids)
        self.assertNotIn(str(self.other_document.pk), ids)

    def test_detail_requires_authorized_queryset(self):
        self._login(self.user)
        response = self.client.get(f'{API_LIST_URL}{self.document.pk}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = self.client.get(f'{API_LIST_URL}{self.other_document.pk}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_unknown_document_id_is_404(self):
        self._login(self.user)
        response = self.client.get(f'{API_LIST_URL}{uuid4()}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_download_returns_attachment_with_nosniff(self):
        self._login(self.user)
        response = self.client.get(f'{API_LIST_URL}{self.document.pk}/download/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('attachment', response['Content-Disposition'])
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(b''.join(response.streaming_content), b'hello document')

    def test_cross_tenant_download_is_404(self):
        self._login(self.other_user)
        response = self.client.get(f'{API_LIST_URL}{self.document.pk}/download/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_inactive_membership_cannot_access_documents(self):
        member = create_user(email='inactive@example.com', username='inactive')
        create_membership(member, self.organization, is_admin=True)
        self._login(member)
        self.assertEqual(
            self.client.get(API_LIST_URL).status_code,
            status.HTTP_200_OK,
        )
        membership = member.memberships.get(organization=self.organization)
        membership.is_active = False
        membership.save()
        self.assertEqual(
            self.client.get(API_LIST_URL).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.get(f'{API_LIST_URL}{self.document.pk}/download/').status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_branch_scoped_member_sees_only_authorized_branch_documents(self):
        member = create_user(email='branchy@example.com', username='branchy')
        create_membership(member, self.organization, is_admin=False)
        create_branch_access(member, self.branch)
        other_branch = create_branch(self.organization, name='Second', code='SB')

        branch_document = Document.objects.create(
            document_type='certificate',
            file=_file(),
            file_name='cert.txt',
            file_size=14,
            title='Branch cert',
            organization=self.organization,
            branch=self.branch,
        )
        hidden_document = Document.objects.create(
            document_type='certificate',
            file=_file(),
            file_name='hidden.txt',
            file_size=14,
            title='Hidden cert',
            organization=self.organization,
            branch=other_branch,
        )

        self._login(member)
        response = self.client.get(API_LIST_URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = {row['id'] for row in response.data}
        self.assertIn(str(self.org_level_document.pk), ids)
        self.assertIn(str(branch_document.pk), ids)
        self.assertNotIn(str(hidden_document.pk), ids)
        self.assertNotIn(str(self.other_document.pk), ids)

        self.assertEqual(
            self.client.get(f'{API_LIST_URL}{branch_document.pk}/download/').status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.client.get(f'{API_LIST_URL}{hidden_document.pk}/download/').status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_member_without_branch_grants_still_sees_org_level_documents(self):
        member = create_user(email='nogrant@example.com', username='nogrant')
        create_membership(member, self.organization, is_admin=False)
        branch_document = Document.objects.create(
            document_type='certificate',
            file=_file(),
            file_name='cert.txt',
            file_size=14,
            title='Branch cert',
            organization=self.organization,
            branch=self.branch,
        )
        self._login(member)
        response = self.client.get(API_LIST_URL)
        ids = {row['id'] for row in response.data}
        self.assertIn(str(self.org_level_document.pk), ids)
        self.assertNotIn(str(branch_document.pk), ids)

    def test_responses_never_expose_media_url(self):
        self._login(self.user)
        response = self.client.get(f'{API_LIST_URL}{self.document.pk}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn('file_url', response.data)
        self.assertIn('download_url', response.data)

    def test_version_list_is_scoped_to_parent_document_access(self):
        self._login(self.user)
        response = self.client.get(f'{API_LIST_URL}{self.document.pk}/versions/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        self._login(self.other_user)
        response = self.client.get(f'{API_LIST_URL}{self.document.pk}/versions/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_version_download_requires_parent_access(self):
        self._login(self.user)
        response = self.client.get(f'{API_LIST_URL}versions/{self.version.pk}/download/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('attachment', response['Content-Disposition'])
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')

        self._login(self.other_user)
        response = self.client.get(f'{API_LIST_URL}versions/{self.version.pk}/download/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_version_of_foreign_document_is_404_for_org_member(self):
        foreign_version = DocumentVersion.objects.create(
            document=self.other_document,
            version_number=1,
            file=_file(),
            file_name='other-v1.txt',
            file_size=14,
        )
        self._login(self.user)
        response = self.client.get(f'{API_LIST_URL}versions/{foreign_version.pk}/download/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
