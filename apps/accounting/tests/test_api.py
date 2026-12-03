"""
Tests for accounting API endpoints.
"""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.accounting.models import Account, AccountType, ChartOfAccounts


class AccountingAPITestCase(TenantTestCaseMixin, APITestCase):

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_ORGANIZATION_ID=str(self.organization.pk))

    def _make_account(self, organization, branch, code='1000'):
        account_type = AccountType.objects.get_or_create(
            name='Asset', code='ASSET',
        )[0]
        chart = ChartOfAccounts.objects.get_or_create(
            name='Standard', code='STD',
            defaults={'organization': organization, 'branch': branch},
        )[0]
        return Account.objects.create(
            code=code,
            name='Cash',
            chart_of_accounts=chart,
            account_type=account_type,
            organization=organization,
            branch=branch,
        )


class AccountAPITest(AccountingAPITestCase):

    def test_account_list(self):
        self._make_account(self.organization, self.branch)
        url = reverse('account-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertGreaterEqual(len(results), 1)

    def test_account_list_is_tenant_scoped(self):
        other = self._make_account(
            self.other_organization, self.other_branch, code='OTHER'
        )
        url = reverse('account-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        ids = [str(item.get('id') or item.get('pk')) for item in results]
        self.assertNotIn(str(other.pk), ids)

    def test_account_detail(self):
        account = self._make_account(self.organization, self.branch)
        url = reverse('account-detail', args=[account.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class AccountTypeAPITest(AccountingAPITestCase):

    def test_account_type_list_is_read_only(self):
        url = reverse('accounttype-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.post(url, {'name': 'Asset', 'code': 'ASSET'})
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
