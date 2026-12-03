"""
Tests for HR models.
"""
from django.test import TestCase

from apps.core.tests.utils import (
    TenantTestCaseMixin, create_user,
)
from apps.hr.models import Department, Position, EmploymentType, Employee


class TestDepartment(TenantTestCaseMixin, TestCase):

    def test_department_creation(self):
        manager = create_user(email='manager@example.com', username='manager')
        department = Department.objects.create(
            name='Engineering',
            code='ENG',
            description='Engineering department',
            manager=manager,
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(department.name, 'Engineering')


class TestPosition(TenantTestCaseMixin, TestCase):

    def test_position_creation(self):
        department = Department.objects.create(
            name='Engineering', code='ENG',
            organization=self.organization, branch=self.branch,
        )
        position = Position.objects.create(
            name='Technician',
            code='TECH',
            department=department,
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(position.name, 'Technician')


class TestEmploymentType(TestCase):

    def test_employment_type_creation(self):
        employment_type = EmploymentType.objects.create(
            name='Full Time',
            code='FT',
            description='Full-time employment',
        )
        self.assertEqual(employment_type.name, 'Full Time')


class TestEmployee(TenantTestCaseMixin, TestCase):

    def test_employee_creation(self):
        employment_type = EmploymentType.objects.create(name='Full Time', code='FT')
        employee = Employee.objects.create(
            employee_number='EMP001',
            first_name='John',
            last_name='Doe',
            employment_type=employment_type,
            hire_date='2023-01-01',
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(employee.first_name, 'John')
        self.assertEqual(str(employee.hire_date), '2023-01-01')
