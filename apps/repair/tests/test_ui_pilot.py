"""
UI-migration pilot tests: Fomantic-UI repair order list (?ui=fomantic).
"""

from django.test import TestCase
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.models import Customer, Device
from apps.repair.models import RepairCategory, RepairOrder, RepairPriority, RepairStatus, RepairType


class RepairOrderPilotUITest(TenantTestCaseMixin, TestCase):

    def setUp(self):
        self.login()

    def _make_order(self, organization, branch, order_number="RO-1", status_code="INP",
                    status_name="In Progress", urgent=False):
        status = RepairStatus.objects.get_or_create(
            code=status_code, defaults={"name": status_name}
        )[0]
        priority = RepairPriority.objects.get_or_create(
            code="HIGH", defaults={"name": "High", "level": 1}
        )[0]
        category = RepairCategory.objects.get_or_create(
            code="HW", defaults={"name": "Hardware"}
        )[0]
        repair_type = RepairType.objects.get_or_create(
            code="SCR",
            defaults={"name": "Screen Replacement", "category": category},
        )[0]
        customer = Customer.objects.create(
            organization=organization,
            branch=branch,
            code=order_number,
            first_name="John",
            last_name="Doe",
        )
        device = Device.objects.create(
            organization=organization,
            branch=branch,
            name="My Phone",
            customer=customer,
        )
        return RepairOrder.objects.create(
            organization=organization,
            branch=branch,
            order_number=order_number,
            customer=customer,
            device=device,
            status=status,
            priority=priority,
            repair_category=category,
            repair_type=repair_type,
            issue_description="Broken screen",
            is_urgent=urgent,
            received_date="2023-01-01",
        )

    def test_pilot_repair_list_renders_fomantic_shell(self):
        self._make_order(self.organization, self.branch, order_number="RO-100")
        response = self.client.get(reverse("repair:repairorder_list") + "?ui=fomantic")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ff-sidebar")
        self.assertContains(response, "fomantic/semantic.min.css")
        self.assertContains(response, "RO-100")

    def test_default_repair_list_uses_fomantic_shell(self):
        response = self.client.get(reverse("repair:repairorder_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "fomantic/semantic.min.css")

    def test_pilot_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("repair:repairorder_list") + "?ui=fomantic")
        self.assertEqual(response.status_code, 302)

    def test_pilot_shows_kpis(self):
        self._make_order(
            self.organization,
            self.branch,
            order_number="RO-IP",
            status_code="INP",
            status_name="In Progress",
        )
        response = self.client.get(reverse("repair:repairorder_list") + "?ui=fomantic")
        self.assertContains(response, "ff-kpi")
        self.assertContains(response, "In Progress")

    def test_pilot_search_filter(self):
        self._make_order(self.organization, self.branch, order_number="RO-A")
        self._make_order(self.organization, self.branch, order_number="RO-B")
        response = self.client.get(
            reverse("repair:repairorder_list") + "?ui=fomantic&search=RO-A"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "RO-A")
        self.assertNotContains(response, "RO-B")

    def test_pilot_status_filter(self):
        self._make_order(
            self.organization,
            self.branch,
            order_number="RO-IP",
            status_code="INP",
            status_name="In Progress",
        )
        completed = self._make_order(
            self.organization,
            self.branch,
            order_number="RO-DONE",
            status_code="CMP",
            status_name="Completed",
        )
        response = self.client.get(
            reverse("repair:repairorder_list")
            + f"?ui=fomantic&status={completed.status.pk}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "RO-DONE")
        self.assertNotContains(response, "RO-IP")

    def test_pilot_is_tenant_scoped(self):
        self._make_order(self.other_organization, self.other_branch, order_number="RO-OTHER")
        response = self.client.get(reverse("repair:repairorder_list") + "?ui=fomantic")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "RO-OTHER")

    def test_pilot_empty_state(self):
        response = self.client.get(reverse("repair:repairorder_list") + "?ui=fomantic")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ff-empty")
