"""
Pilot tests for the stock adjustment create flow (?ui=fomantic).
"""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin
from apps.inventory.models import Product, StockAdjustment, StockAdjustmentItem, StockMovement


class StockAdjustmentPilotTest(TenantTestCaseMixin, TestCase):

    def setUp(self):
        self.login()

    def _make_product(self, organization, branch, code="P1", name="Screen", stock="10"):
        return Product.objects.create(
            code=code,
            name=name,
            organization=organization,
            branch=branch,
            current_stock=Decimal(stock),
            cost_price=Decimal("5.00"),
        )

    def _post(self, product, new_quantity="12"):
        return self.client.post(
            reverse("inventory:stockadjustment_create") + "?ui=fomantic",
            {
                "reason": "count_error",
                "notes": "cycle count",
                "product": str(product.pk),
                "new_quantity": new_quantity,
                "unit_cost": "5.00",
                "notes_item": "",
            },
        )

    def test_create_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("inventory:stockadjustment_create"))
        self.assertEqual(response.status_code, 302)

    def test_pilot_form_renders_fomantic_shell(self):
        response = self.client.get(
            reverse("inventory:stockadjustment_create") + "?ui=fomantic"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ff-sidebar")
        self.assertContains(response, '<form class="ui form"')
        self.assertContains(response, "csrfmiddlewaretoken")

    def test_default_form_renders_legacy_shell(self):
        response = self.client.get(reverse("inventory:stockadjustment_create"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "fomantic/semantic.min.css")

    def test_form_validation_errors(self):
        response = self.client.post(
            reverse("inventory:stockadjustment_create") + "?ui=fomantic", {}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ff-error-text")
        self.assertEqual(StockAdjustment.objects.count(), 0)

    def test_adjustment_updates_stock_and_writes_movement(self):
        product = self._make_product(self.organization, self.branch)
        response = self._post(product, new_quantity="12")
        self.assertEqual(StockAdjustment.objects.count(), 1)
        adjustment = StockAdjustment.objects.get()
        self.assertRedirects(
            response,
            reverse("inventory:stockadjustment_detail", kwargs={"pk": adjustment.pk}),
        )
        self.assertEqual(adjustment.reason, "count_error")
        self.assertEqual(adjustment.performed_by, self.user)
        self.assertTrue(adjustment.adjustment_number.startswith("ADJ-"))
        item = StockAdjustmentItem.objects.get(adjustment=adjustment)
        self.assertEqual(item.old_quantity, Decimal("10"))
        self.assertEqual(item.new_quantity, Decimal("12"))
        self.assertEqual(item.difference, Decimal("2"))
        product.refresh_from_db()
        self.assertEqual(product.current_stock, Decimal("12"))
        movement = StockMovement.objects.get(reference_number=adjustment.adjustment_number)
        self.assertEqual(movement.movement_type, "adjustment_plus")
        self.assertEqual(movement.quantity, Decimal("2"))

    def test_decrease_creates_adjustment_minus_movement(self):
        product = self._make_product(self.organization, self.branch, stock="10")
        self._post(product, new_quantity="7")
        movement = StockMovement.objects.get()
        self.assertEqual(movement.movement_type, "adjustment_minus")
        product.refresh_from_db()
        self.assertEqual(product.current_stock, Decimal("7"))

    def test_zero_difference_records_no_movement(self):
        product = self._make_product(self.organization, self.branch, stock="10")
        self._post(product, new_quantity="10")
        self.assertEqual(StockAdjustment.objects.count(), 1)
        self.assertEqual(StockMovement.objects.count(), 0)
        product.refresh_from_db()
        self.assertEqual(product.current_stock, Decimal("10"))

    def test_unit_cost_defaults_to_product_cost(self):
        product = self._make_product(self.organization, self.branch)
        self.client.post(
            reverse("inventory:stockadjustment_create") + "?ui=fomantic",
            {
                "reason": "damage",
                "product": str(product.pk),
                "new_quantity": "8",
            },
        )
        item = StockAdjustmentItem.objects.get()
        self.assertEqual(item.unit_cost, Decimal("5.00"))

    def test_product_queryset_is_branch_scoped(self):
        product = self._make_product(self.other_organization, self.other_branch)
        response = self.client.get(
            reverse("inventory:stockadjustment_create") + "?ui=fomantic"
        )
        self.assertNotContains(response, f'value="{product.pk}"')

    def test_cannot_adjust_other_tenant_product(self):
        product = self._make_product(self.other_organization, self.other_branch)
        response = self._post(product)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(StockAdjustment.objects.count(), 0)
