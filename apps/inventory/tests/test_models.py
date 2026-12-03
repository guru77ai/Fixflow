"""
Tests for Inventory models.
"""
from django.test import TestCase

from apps.core.tests.utils import (
    TenantTestCaseMixin, create_user, create_organization, create_branch,
)
from apps.inventory.models import (
    Warehouse, ProductCategory, ProductBrand, UnitOfMeasure,
    Product, Service,
)


class TestWarehouse(TenantTestCaseMixin, TestCase):

    def test_warehouse_creation(self):
        manager = create_user(email='manager@example.com', username='manager')
        warehouse = Warehouse.objects.create(
            name='Main Warehouse',
            code='MW',
            manager=manager,
            address='123 Warehouse St',
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(warehouse.name, 'Main Warehouse')
        self.assertEqual(warehouse.code, 'MW')
        self.assertEqual(warehouse.organization, self.organization)


class TestProductCategory(TenantTestCaseMixin, TestCase):

    def test_product_category_creation(self):
        category = ProductCategory.objects.create(
            name='Electronics',
            code='ELEC',
            description='Electronic products',
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(category.name, 'Electronics')


class TestProductBrand(TestCase):

    def test_product_brand_creation(self):
        brand = ProductBrand.objects.create(
            name='Samsung',
            code='SAM',
        )
        self.assertEqual(brand.name, 'Samsung')


class TestUnitOfMeasure(TestCase):

    def test_uom_creation(self):
        uom = UnitOfMeasure.objects.create(
            name='Piece',
            code='PCS',
        )
        self.assertEqual(uom.name, 'Piece')


class TestProduct(TenantTestCaseMixin, TestCase):

    def test_product_creation(self):
        category = ProductCategory.objects.create(
            name='Electronics', code='ELEC',
            organization=self.organization, branch=self.branch,
        )
        brand = ProductBrand.objects.create(name='Samsung', code='SAM')
        uom = UnitOfMeasure.objects.create(name='Piece', code='PCS')

        product = Product.objects.create(
            code='SAM-GS23-001',
            sku='SKU-SAM-GS23-001',
            name='Samsung Galaxy S23',
            barcode='123456789012',
            category=category,
            brand=brand,
            unit=uom,
            purchase_price=800.00,
            selling_price=1000.00,
            initial_stock=10,
            current_stock=10,
            minimum_stock=5,
            maximum_stock=100,
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(product.name, 'Samsung Galaxy S23')
        self.assertEqual(product.purchase_price, 800.00)


class TestService(TenantTestCaseMixin, TestCase):

    def test_service_creation(self):
        service = Service.objects.create(
            code='SVC001',
            name='Screen Repair',
            description='LCD screen replacement service',
            estimated_duration=60,
            price=150.00,
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(service.name, 'Screen Repair')
        self.assertEqual(service.price, 150.00)
