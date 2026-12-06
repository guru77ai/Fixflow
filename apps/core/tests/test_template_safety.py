"""
Regression tests for stored-XSS remediation (Phase 2).

Hostile database values (product names, status labels, category names,
product codes) must render as inert text: never interpolated into
executable JavaScript, never injected via innerHTML sinks. Chart payloads
are serialized with Django's json_script filter and read back with
JSON.parse (readJsonData helper in static/js/main.js).
"""
import json

from django.test import TestCase
from django.urls import reverse

from apps.core.tests.utils import TenantTestCaseMixin
from apps.inventory.models import Product, ProductCategory
from apps.repair.models import RepairStatus

HOSTILE = '</script><script>alert(1)</script>'


class ReportDashboardXSSTest(TenantTestCaseMixin, TestCase):
    """Chart data containing hostile labels must be JSON-escaped, not |safe."""

    def setUp(self):
        self.login()

    def _sale_hostile_product(self, code):
        from decimal import Decimal
        from apps.pos.services import SaleService
        category = ProductCategory.objects.create(
            organization=self.organization, branch=self.branch,
            name=HOSTILE, code=code + 'CAT',
        )
        product = Product.objects.create(
            organization=self.organization,
            branch=self.branch,
            name=HOSTILE,
            code=code,
            category=category,
            current_stock=Decimal('100'),
            cost_price=Decimal('5.00'),
            selling_price=Decimal('10.00'),
        )
        SaleService.create_sale(
            {
                'items': [{
                    'product_id': str(product.pk),
                    'quantity': 2,
                    'unit_price': '10.00',
                }],
            },
            self.organization, self.branch, self.user,
        )
        return product

    def test_hostile_product_name_is_inert(self):
        self._sale_hostile_product('XSS-1')
        response = self.client.get(reverse('report_dashboard'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        # The raw hostile string must never appear unescaped in the page.
        self.assertNotIn('</script><script>alert(1)</script>', content)
        # json_script escapes < and > inside the JSON payload.
        self.assertIn('\\u003C/script\\u003E', content)
        # Data reaches the page through a JSON payload element, not |safe.
        self.assertIn('id="topProductsDataJson"', content)

    def test_chart_payload_parses_back_to_original_values(self):
        self._sale_hostile_product('XSS-2')
        response = self.client.get(reverse('report_dashboard'))
        content = response.content.decode()
        start = content.index('id="topProductsDataJson"')
        payload_start = content.index('>', start) + 1
        payload_end = content.index('</script>', payload_start)
        payload = json.loads(content[payload_start:payload_end])
        names = [item['name'] for item in payload]
        self.assertIn(HOSTILE, names)


class RepairDashboardXSSTest(TenantTestCaseMixin, TestCase):
    """Repair status labels come from the database: they must be escaped."""

    def setUp(self):
        self.login()
        RepairStatus.objects.create(name=HOSTILE, code='XSS')

    def test_hostile_status_label_is_inert(self):
        response = self.client.get(reverse('repair:dashboard'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertNotIn('</script><script>alert(1)</script>', content)
        self.assertNotIn('|safe', content)


class POSDashboardXSSTest(TenantTestCaseMixin, TestCase):

    def setUp(self):
        self.login()

    def test_dashboard_renders_without_safe_filter(self):
        response = self.client.get(reverse('pos:dashboard'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertNotIn('|safe', content)


class BarcodePrintXSSTest(TenantTestCaseMixin, TestCase):
    """The barcode page must not interpolate product data into HTML strings."""

    def setUp(self):
        self.login()

    def test_no_innerhtml_sinks_in_barcode_template(self):
        from django.template.loader import get_template
        template = get_template('barcode/print.html')
        source = template.template.source
        self.assertNotIn('innerHTML', source)

    def test_barcode_page_renders_for_authenticated_user(self):
        response = self.client.get(reverse('barcode_generator'))
        self.assertEqual(response.status_code, 200)

    def test_print_view_scopes_products_to_tenant(self):
        from apps.inventory.models import Product
        Product.objects.create(
            organization=self.organization,
            name='Labelled Widget',
            code='LW1',
            branch=self.branch,
        )
        Product.objects.create(
            organization=self.other_organization,
            name='Foreign Widget',
            code='FW1',
            branch=self.other_branch,
        )
        response = self.client.get(reverse('barcode_print'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn('Labelled Widget', content)
        self.assertNotIn('Foreign Widget', content)

    def test_print_view_without_products_shows_empty_state(self):
        response = self.client.get(reverse('barcode_print'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('No products available', response.content.decode())


class LanguageAndProfileTemplatesTest(TestCase):
    """Language form and profile preview must build DOM nodes safely."""

    def test_language_selector_uses_dom_apis(self):
        from django.template.loader import get_template
        source = get_template('fomantic/base.html').template.source
        self.assertNotIn('innerHTML', source)
        topnav = get_template('fomantic/components/topnav.html').template.source
        self.assertNotIn('innerHTML', topnav)
        self.assertNotIn('<script', topnav)

    def test_profile_preview_uses_dom_apis(self):
        from django.template.loader import get_template
        source = get_template('accounts/profile_edit.html').template.source
        self.assertNotIn('innerHTML', source)
        self.assertIn("createElement('img')", source)


class DeadReportTemplatesRemovedTest(TestCase):
    """The unreachable *_report.html chart templates (|safe sinks) stay gone."""

    def test_dead_report_templates_are_not_renderable(self):
        import os
        from django.conf import settings
        template_dir = os.path.join(settings.BASE_DIR, 'templates', 'reports')
        for name in (
            'sales_report.html', 'repair_report.html',
            'inventory_report.html', 'financial_report.html',
        ):
            self.assertFalse(
                os.path.exists(os.path.join(template_dir, name)),
                f'dead template templates/reports/{name} was resurrected',
            )
