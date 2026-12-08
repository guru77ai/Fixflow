"""
Tests for Financial models.
"""

from django.test import TestCase

from apps.core.tests.utils import TenantTestCaseMixin
from apps.crm.models import Customer
from apps.financial.models import (
    InvoiceStatus,
    InvoiceType,
    Invoice,
    InvoiceItem,
    Payment,
    Expense,
    ExpenseCategory,
)


class TestInvoiceStatus(TestCase):

    def test_invoice_status_creation(self):
        invoice_status = InvoiceStatus.objects.create(
            name="Draft",
            code="DRAFT",
            sequence=1,
        )
        self.assertEqual(invoice_status.name, "Draft")


class TestInvoiceType(TestCase):

    def test_invoice_type_creation(self):
        invoice_type = InvoiceType.objects.create(
            name="Standard",
            code="STD",
            prefix="INV",
        )
        self.assertEqual(invoice_type.name, "Standard")


class TestInvoice(TenantTestCaseMixin, TestCase):

    def _make_invoice(self, organization, branch, number="INV-0001"):
        invoice_status = InvoiceStatus.objects.get_or_create(
            name="Draft",
            code="DRAFT",
        )[0]
        invoice_type = InvoiceType.objects.get_or_create(
            name="Standard",
            code="STD",
        )[0]
        customer = Customer.objects.create(
            first_name="John",
            last_name="Doe",
            organization=organization,
            branch=branch,
        )
        return Invoice.objects.create(
            invoice_number=number,
            invoice_type=invoice_type,
            status=invoice_status,
            customer=customer,
            organization=organization,
            branch=branch,
        )

    def test_invoice_creation(self):
        invoice = self._make_invoice(self.organization, self.branch)
        self.assertEqual(invoice.invoice_number, "INV-0001")
        self.assertEqual(invoice.payment_status, "pending")
        self.assertEqual(invoice.organization, self.organization)


class TestInvoiceItem(TestInvoice):

    def test_invoice_item_creation(self):
        invoice = self._make_invoice(self.organization, self.branch)
        item = InvoiceItem.objects.create(
            invoice=invoice,
            description="Repair service",
            quantity=2,
            unit_price=50.00,
            total_price=100.00,
        )
        self.assertEqual(item.invoice, invoice)
        self.assertEqual(item.total_price, 100.00)


class TestPayment(TenantTestCaseMixin, TestCase):

    def test_payment_creation(self):
        payment = Payment.objects.create(
            payment_number="PAY-0001",
            amount=150.00,
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(payment.payment_number, "PAY-0001")
        self.assertEqual(payment.organization, self.organization)


class TestExpense(TenantTestCaseMixin, TestCase):

    def test_expense_creation(self):
        category = ExpenseCategory.objects.create(
            name="Office Supplies",
            code="OFF",
            organization=self.organization,
            branch=self.branch,
        )
        expense = Expense.objects.create(
            expense_number="EXP-0001",
            title="Printer paper",
            category=category,
            amount=25.00,
            total_amount=25.00,
            expense_date="2023-01-15",
            organization=self.organization,
            branch=self.branch,
        )
        self.assertEqual(expense.title, "Printer paper")
        self.assertEqual(expense.category.name, "Office Supplies")


class TestPerOrgFinancialNumbers(TenantTestCaseMixin, TestCase):
    """MED-3: financial numbers are unique per organization, not globally."""

    NUMBER = "FSRP-MB-20260101-0001"

    def _create_invoice(self, number):
        invoice_type = InvoiceType.objects.create(name="T", code=f"T-{number[-4:]}")
        status = InvoiceStatus.objects.create(name="S", code=f"S-{number[-4:]}")
        return Invoice.objects.create(
            organization=self.organization,
            branch=self.branch,
            invoice_number=number,
            invoice_type=invoice_type,
            status=status,
            total_amount=100,
        )

    def test_same_invoice_number_allowed_across_organizations(self):
        first = self._create_invoice(self.NUMBER)
        duplicate = Invoice.objects.create(
            organization=self.other_organization,
            branch=self.other_branch,
            invoice_number=self.NUMBER,
            invoice_type=first.invoice_type,
            status=first.status,
            total_amount=100,
        )
        self.assertEqual(duplicate.organization, self.other_organization)

    def test_same_invoice_number_rejected_within_organization(self):
        self._create_invoice(self.NUMBER)
        with self.assertRaises(Exception):
            self._create_invoice(self.NUMBER)

    def test_same_payment_number_allowed_across_organizations(self):
        Payment.objects.create(
            organization=self.organization,
            branch=self.branch,
            payment_number=self.NUMBER,
            amount=100,
        )
        duplicate = Payment.objects.create(
            organization=self.other_organization,
            branch=self.other_branch,
            payment_number=self.NUMBER,
            amount=100,
        )
        self.assertEqual(duplicate.organization, self.other_organization)

    def test_same_payment_number_rejected_within_organization(self):
        Payment.objects.create(
            organization=self.organization,
            branch=self.branch,
            payment_number=self.NUMBER,
            amount=100,
        )
        with self.assertRaises(Exception):
            Payment.objects.create(
                organization=self.organization,
                branch=self.branch,
                payment_number=self.NUMBER,
                amount=100,
            )

    def test_same_expense_number_allowed_across_organizations(self):
        category = ExpenseCategory.objects.create(
            organization=self.organization,
            branch=self.branch,
            code="SUP",
            name="Supplies",
        )
        Expense.objects.create(
            organization=self.organization,
            branch=self.branch,
            expense_number=self.NUMBER,
            title="Office supplies",
            amount=100,
            expense_date="2026-01-01",
            category=category,
        )
        duplicate = Expense.objects.create(
            organization=self.other_organization,
            branch=self.other_branch,
            expense_number=self.NUMBER,
            title="Office supplies",
            amount=100,
            expense_date="2026-01-01",
            category=category,
        )
        self.assertEqual(duplicate.organization, self.other_organization)

    def test_same_expense_number_rejected_within_organization(self):
        category = ExpenseCategory.objects.create(
            organization=self.organization,
            branch=self.branch,
            code="SUP",
            name="Supplies",
        )
        Expense.objects.create(
            organization=self.organization,
            branch=self.branch,
            expense_number=self.NUMBER,
            title="Office supplies",
            amount=100,
            expense_date="2026-01-01",
            category=category,
        )
        with self.assertRaises(Exception):
            Expense.objects.create(
                organization=self.organization,
                branch=self.branch,
                expense_number=self.NUMBER,
                title="Office supplies",
                amount=100,
                category=category,
            )
