"""
Tests for HR API endpoints.
"""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.hr.models import Department, Employee


class HRAPITestCase(TenantTestCaseMixin, APITestCase):

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_ORGANIZATION_ID=str(self.organization.pk))


class DepartmentAPITest(HRAPITestCase):

    def test_department_list(self):
        Department.objects.create(
            name='Engineering', code='ENG',
            organization=self.organization, branch=self.branch,
        )
        url = reverse('department-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertGreaterEqual(len(results), 1)

    def test_department_list_is_tenant_scoped(self):
        other = Department.objects.create(
            name='Other', code='OTH',
            organization=self.other_organization, branch=self.other_branch,
        )
        url = reverse('department-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        ids = [str(item.get('id') or item.get('pk')) for item in results]
        self.assertNotIn(str(other.pk), ids)


class EmployeeAPITest(HRAPITestCase):

    def _make_employee(self, organization, branch, number='EMP001'):
        return Employee.objects.create(
            employee_number=number,
            first_name='John',
            last_name='Doe',
            hire_date='2023-01-01',
            organization=organization,
            branch=branch,
        )

    def test_employee_list_is_tenant_scoped(self):
        other = self._make_employee(
            self.other_organization, self.other_branch, number='EMP-OTHER'
        )
        url = reverse('employee-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data['results'] if isinstance(response.data, dict) else response.data
        ids = [str(item.get('id') or item.get('pk')) for item in results]
        self.assertNotIn(str(other.pk), ids)

    def test_employee_detail(self):
        employee = self._make_employee(self.organization, self.branch)
        url = reverse('employee-detail', args=[employee.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class EmploymentTypeAPITest(HRAPITestCase):

    def test_employment_type_list_is_read_only(self):
        url = reverse('employmenttype-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.post(url, {'name': 'Full Time', 'code': 'FT'})
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
