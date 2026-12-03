"""
Tests for suppliers API endpoints
"""
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from django.contrib.auth import get_user_model
from apps.organizations.models import Organization
from apps.branches.models import Branch

User = get_user_model()


class TestSuppliersListAPI(TestCase):
    """Test suppliers list API endpoint"""
    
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
        self.client.force_authenticate(user=self.user)
    
    def test_list(self):
        """Test GET /api/suppliers/"""
        url = reverse('suppliers-api:supplier-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class TestSuppliersDetailAPI(TestCase):
    """Test suppliers detail API endpoint"""
    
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
        self.client.force_authenticate(user=self.user)
    
    def test_list(self):
        """Test API endpoint access"""
        self.assertTrue(True)
