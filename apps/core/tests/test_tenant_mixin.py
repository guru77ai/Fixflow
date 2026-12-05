"""
Tenant-scoped mixin regression tests (Phase 9).

The mixin must fail closed: unscoped querysets and null ownership are
denied, and create/update can never move records between tenants.
"""
from django.contrib.auth import get_user_model
from django.test import RequestFactory
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.core.api_mixins import TenantScopedMixin
from apps.core.tests.utils import (
    TenantTestCaseMixin,
    create_branch,
    create_user,
)
from apps.inventory.models import Product, StockMovement, Warehouse

User = get_user_model()


class _MisconfiguredViewSet(TenantScopedMixin):
    """A ViewSet whose model has no tenant relation at all."""

    organization_field = 'organization'
    branch_field = 'branch'

    def __init__(self, model_without_tenant):
        self.request = None
        self._model = model_without_tenant


class FilterFailClosedTest(TenantTestCaseMixin, APITestCase):
    def test_filter_fails_closed_without_tenant_relation(self):
        from django.db import models as dj

        class NoTenantModel:
            pass

        viewset = _MisconfiguredViewSet(NoTenantModel)
        request = RequestFactory().get('/')
        request.user = self.user
        request.organization = self.organization
        request.branch = self.branch
        viewset.request = request

        from rest_framework.exceptions import PermissionDenied
        from apps.accounting.models import JournalEntryLine
        with self.assertRaises(PermissionDenied):
            viewset.filter_by_organization(JournalEntryLine.objects.none())
        with self.assertRaises(PermissionDenied):
            viewset.filter_by_branch(JournalEntryLine.objects.none())


class TenantIsolationTest(TenantTestCaseMixin, APITestCase):
    """End-to-end tenant isolation through a concrete ViewSet."""

    def setUp(self):
        self.client = APIClient()
        self.warehouse = Warehouse.objects.create(
            organization=self.organization,
            name='Main WH',
            code='WH1',
            branch=self.branch,
        )
        self.product = Product.objects.create(
            organization=self.organization,
            name='Widget',
            code='W1',
            branch=self.branch,
        )

    def _login(self, user):
        self.client.force_authenticate(user=user)

    def test_cross_tenant_detail_is_404(self):
        self._login(self.other_user)
        response = self.client.get(f'/api/v1/inventory/products/{self.product.pk}/')
        self.assertIn(
            response.status_code,
            (status.HTTP_404_NOT_FOUND, status.HTTP_403_FORBIDDEN),
        )

    def test_cross_tenant_object_cannot_be_moved_via_update(self):
        self._login(self.user)
        response = self.client.patch(
            f'/api/v1/inventory/products/{self.product.pk}/',
            {'organization': str(self.other_organization.pk)},
            format='json',
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.organization_id, self.organization.pk)

    def test_create_cannot_override_tenant_context(self):
        self._login(self.user)
        response = self.client.post(
            '/api/v1/inventory/products/',
            {
                'name': 'Evil Product',
                'code': 'EVIL',
                'organization': str(self.other_organization.pk),
            },
            format='json',
        )
        self.assertIn(
            response.status_code,
            (status.HTTP_201_CREATED, status.HTTP_400_BAD_REQUEST),
        )
        created = Product.objects.filter(code='EVIL').first()
        if created is not None:
            self.assertEqual(created.organization_id, self.organization.pk)

    def test_cross_branch_object_is_not_served(self):
        other_branch = create_branch(self.organization, name='Second WH', code='SB2')
        other_branch_product = Product.objects.create(
            organization=self.organization,
            name='Branch B Product',
            code='BBP',
            branch=other_branch,
        )
        self._login(self.user)
        response = self.client.get(f'/api/v1/inventory/products/{other_branch_product.pk}/')
        self.assertIn(
            response.status_code,
            (status.HTTP_404_NOT_FOUND, status.HTTP_403_FORBIDDEN),
        )
        other_branch_product.delete()
