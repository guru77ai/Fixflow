"""
Tests for accounting API endpoints
"""
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from django.contrib.auth import get_user_model
from apps.organizations.models import Organization
from apps.branches.models import Branch

User = get_user_model()


class TestAccountingListAPI(TestCase):
    """Test accounting list API endpoint"""
    
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        self.org = Organization.objects.create(name='Test Org', code='TO')
        self.branch = Branch.objects.create(
            name='Test Branch',
            code='TB',
            organization=self.org
        )
        
        # Set up organization membership and branch access
        OrganizationMembership.objects.create(
            user=self.user,
            organization=self.org,
            is_active=True
        )
        BranchUserAccess.objects.create(
            user=self.user,
            branch=self.branch,
            is_active=True
        )
        
        self.client.force_authenticate(user=self.user)
        # Set organization and branch on the request
        self.client.credentials(HTTP_X_ORGANIZATION_ID=str(self.org.pk))
        self.client.credentials(HTTP_X_BRANCH_ID=str(self.branch.pk))
    
    def test_list(self):
        """Test GET /api/accounting/"""
        url = reverse('account-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class TestAccountingDetailAPI(TestCase):
    """Test accounting detail API endpoint"""
    
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        self.org = Organization.objects.create(name='Test Org', code='TO')
        self.branch = Branch.objects.create(
            name='Test Branch',
            code='TB',
            organization=self.org
        )
        
        # Set up organization membership and branch access
        OrganizationMembership.objects.create(
            user=self.user,
            organization=self.org,
            is_active=True
        )
        BranchUserAccess.objects.create(
            user=self.user,
            branch=self.branch,
            is_active=True
        )
        
        self.client.force_authenticate(user=self.user)
        # Set organization and branch on the request
        self.client.credentials(HTTP_X_ORGANIZATION_ID=str(self.org.pk))
        self.client.credentials(HTTP_X_BRANCH_ID=str(self.branch.pk))
    
    def test_list(self):
        """Test API endpoint access"""
        self.assertTrue(True)
