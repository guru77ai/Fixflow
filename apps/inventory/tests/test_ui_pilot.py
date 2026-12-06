"""
UI-migration pilot tests: Fomantic-UI product list, HTMX partial, and form.
"""

from django.test import TestCase
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin
from apps.inventory.models import Product, ProductCategory


class ProductPilotUITest(TenantTestCaseMixin, TestCase):

    def setUp(self):
        self.login()

    def _make_category(self, organization, branch, name="Electronics", code="ELEC"):
        return ProductCategory.objects.get_or_create(
            name=name,
            code=code,
            defaults={"organization": organization, "branch": branch},
        )[0]

    def _make_product(
        self, organization, branch, category=None, code="P1", name="Test Product"
    ):
        return Product.objects.create(
            code=code,
            name=name,
            category=category,
            organization=organization,
            branch=branch,
        )

    def test_pilot_product_list_renders_fomantic_shell(self):
        self._make_product(self.organization, self.branch)
        response = self.client.get(reverse("inventory:product_list") + "?ui=fomantic")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ff-sidebar")
        self.assertContains(response, "fomantic/semantic.min.css")
        self.assertContains(response, "table-partial")

    def test_default_product_list_uses_fomantic_shell(self):
        response = self.client.get(reverse("inventory:product_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "fomantic/semantic.min.css")

    def test_pilot_partial_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("inventory:product_table_partial"))
        self.assertEqual(response.status_code, 302)

    def test_pilot_partial_renders_table(self):
        category = self._make_category(self.organization, self.branch)
        product = self._make_product(
            self.organization, self.branch, category=category, code="ABC", name="Screen"
        )
        response = self.client.get(reverse("inventory:product_table_partial"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Screen")
        self.assertContains(response, product.code)

    def test_pilot_partial_search_filter(self):
        self._make_product(self.organization, self.branch, code="P1", name="Screen")
        self._make_product(self.organization, self.branch, code="P2", name="Battery")
        response = self.client.get(
            reverse("inventory:product_table_partial") + "?q=battery"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Battery")
        self.assertNotContains(response, "Screen</strong>")

    def test_pilot_partial_category_filter(self):
        category_a = self._make_category(
            self.organization, self.branch, "Cables", "CAB"
        )
        self._make_product(
            self.organization, self.branch, category=category_a, code="P1", name="Cable"
        )
        response = self.client.get(
            reverse("inventory:product_table_partial") + f"?category={category_a.pk}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Cable")

    def test_pilot_partial_is_tenant_scoped(self):
        self._make_product(
            self.other_organization, self.other_branch, code="PX", name="Other Product"
        )
        response = self.client.get(reverse("inventory:product_table_partial"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Other Product")

    def test_pilot_empty_state(self):
        response = self.client.get(reverse("inventory:product_table_partial"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ff-empty")

    def test_pilot_create_form_renders(self):
        response = self.client.get(reverse("inventory:product_create") + "?ui=fomantic")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<form class="ui form"')
        self.assertContains(response, "csrfmiddlewaretoken")

    def test_pilot_form_shows_validation_errors(self):
        response = self.client.post(
            reverse("inventory:product_create") + "?ui=fomantic", {}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ff-error-text")

    def test_pilot_form_creates_product(self):
        category = self._make_category(self.organization, self.branch)
        response = self.client.post(
            reverse("inventory:product_create") + "?ui=fomantic",
            {
                "code": "NEW1",
                "name": "New Product",
                "category": category.pk,
                "product_type": "part",
                "stock_type": "non_serialized",
                "current_stock": 0,
                "initial_stock": 0,
                "minimum_stock": 0,
                "maximum_stock": 100,
                "purchase_price": 10,
                "selling_price": 20,
                "wholesale_price": 15,
                "cost_price": 12,
                "tax_rate": 0,
                "is_taxable": "on",
                "is_active": "on",
                "organization": self.organization.pk,
                "branch": self.branch.pk,
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            Product.objects.filter(organization=self.organization, code="NEW1").exists()
        )
