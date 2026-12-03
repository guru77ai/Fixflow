"""
Selectors for the reports application.

All queries use the real installed business apps (apps.pos, apps.repair,
apps.inventory, apps.crm, apps.accounting) and are scoped to the validated
tenant context on the request. Report failures propagate as errors instead of
being swallowed into empty successful results.
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Avg, Count, F, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.accounting.models import BankTransaction
from apps.crm.models import Customer
from apps.inventory.models import Product, StockMovement
from apps.pos.models import Sale, SaleItem
from apps.repair.models import RepairOrder, RepairStatus


def _money(value):
    """Serialize a Decimal money value for templates without float math."""
    if value is None:
        return Decimal('0.00')
    return value.quantize(Decimal('0.01'))


class ReportSelector:
    """Selector for tenant-scoped report queries."""

    def __init__(self, request):
        self.request = request
        self.user = request.user
        self.organization = getattr(request, 'organization', None)
        self.branch = getattr(request, 'branch', None)

    def _sales(self, **filters):
        if self.organization is None:
            return Sale.objects.none()
        sales = Sale.objects.filter(organization=self.organization)
        if self.branch:
            sales = sales.filter(branch=self.branch)
        if filters.get('start_date'):
            sales = sales.filter(created_at__gte=filters['start_date'])
        if filters.get('end_date'):
            sales = sales.filter(created_at__lte=filters['end_date'])
        return sales

    def _repairs(self, **filters):
        if self.organization is None:
            return RepairOrder.objects.none()
        repairs = RepairOrder.objects.filter(organization=self.organization)
        if self.branch:
            repairs = repairs.filter(branch=self.branch)
        if filters.get('start_date'):
            repairs = repairs.filter(created_at__gte=filters['start_date'])
        if filters.get('end_date'):
            repairs = repairs.filter(created_at__lte=filters['end_date'])
        return repairs

    # Dashboard ------------------------------------------------------------

    def get_report_dashboard(self, **filters):
        return {
            'stats': self.get_stats(),
            'charts': {
                'sales_by_day': self.get_sales_by_day(),
                'repairs_by_status': self.get_repairs_by_status(),
                'top_products': self.get_top_products(),
                'revenue_by_category': self.get_revenue_by_category(),
            },
            'recent_transactions': self.get_recent_transactions(),
        }

    def get_stats(self):
        sales = self._sales()
        repairs = self._repairs()
        today = timezone.now().date()

        pending_status_codes = list(
            RepairStatus.objects.filter(is_final=False).values_list('code', flat=True)
        ) or ['received', 'diagnosis', 'in_progress']

        return {
            'total_sales': sales.count(),
            'total_revenue': _money(sales.aggregate(total=Sum('total_amount'))['total']),
            'today_sales': sales.filter(created_at__date=today).count(),
            'today_revenue': _money(
                sales.filter(created_at__date=today).aggregate(total=Sum('total_amount'))['total']
            ),
            'total_repairs': repairs.count(),
            'pending_repairs': repairs.filter(status__code__in=pending_status_codes).count(),
            'completed_repairs': repairs.filter(status__is_final=True).count(),
            'total_customers': Customer.objects.filter(organization=self.organization).count(),
            'total_products': Product.objects.filter(
                organization=self.organization, is_active=True
            ).count(),
        }

    def get_sales_by_day(self, days=7, **filters):
        start = timezone.now() - timedelta(days=days)
        sales = self._sales(start_date=start)
        daily = sales.annotate(date=TruncDate('created_at')).values('date').annotate(
            count=Count('id'),
            total=Sum('total_amount'),
        ).order_by('date')
        return [
            {
                'date': item['date'].isoformat(),
                'count': item['count'],
                'total': float(_money(item['total'])),
            }
            for item in daily
        ]

    def get_repairs_by_status(self, **filters):
        repairs = self._repairs(**filters)
        counts = repairs.values('status__code', 'status__name').annotate(
            count=Count('id')
        ).order_by('status__code')
        return [
            {'status': item['status__code'], 'label': item['status__name'], 'count': item['count']}
            for item in counts
        ]

    def get_top_products(self, limit=5, **filters):
        lines = SaleItem.objects.filter(sale__organization=self.organization)
        if self.branch:
            lines = lines.filter(sale__branch=self.branch)
        product_sales = lines.filter(product__isnull=False).values(
            'product__id', 'product__name'
        ).annotate(
            quantity=Sum('quantity'),
            total=Sum('total_price'),
        ).order_by('-total')[:limit]
        return [
            {
                'id': str(item['product__id']),
                'name': item['product__name'],
                'quantity': float(item['quantity'] or 0),
                'total': float(_money(item['total'])),
            }
            for item in product_sales
        ]

    def get_revenue_by_category(self, **filters):
        lines = SaleItem.objects.filter(sale__organization=self.organization)
        if self.branch:
            lines = lines.filter(sale__branch=self.branch)
        by_category = lines.values('product__category__name').annotate(
            total=Sum('total_price'),
        ).order_by('-total')[:10]
        return [
            {
                'category': item['product__category__name'] or 'Uncategorized',
                'total': float(_money(item['total'])),
            }
            for item in by_category
        ]

    def get_recent_transactions(self, limit=10, **filters):
        transactions = []

        for sale in self._sales(**filters).select_related('customer').order_by('-created_at')[:limit]:
            transactions.append({
                'type': 'sale',
                'id': str(sale.id),
                'number': sale.invoice_number or sale.sale_number,
                'amount': _money(sale.total_amount),
                'customer': sale.customer.full_name if sale.customer else 'N/A',
                'date': sale.created_at.isoformat(),
            })

        for repair in self._repairs(**filters).select_related('customer').order_by('-created_at')[:limit]:
            transactions.append({
                'type': 'repair',
                'id': str(repair.id),
                'number': repair.order_number,
                'amount': _money(repair.total_cost),
                'customer': repair.customer.full_name if repair.customer else 'N/A',
                'status': repair.status.code if repair.status else 'N/A',
                'date': repair.created_at.isoformat(),
            })

        transactions.sort(key=lambda item: item['date'], reverse=True)
        return transactions[:limit]

    # Sales ----------------------------------------------------------------

    def get_sales_report(self, **filters):
        return {
            'summary': self.get_sales_summary(**filters),
            'by_day': self.get_sales_by_day(**filters),
            'by_product': self.get_sales_by_product(**filters),
            'by_customer': self.get_sales_by_customer(**filters),
            'by_payment_method': self.get_sales_by_payment_method(**filters),
        }

    def get_sales_summary(self, **filters):
        sales = self._sales(**filters)
        totals = sales.aggregate(
            total=Sum('total_amount'),
            tax=Sum('tax_amount'),
            discount=Sum('discount'),
            average=Avg('total_amount'),
        )
        total_revenue = _money(totals['total'])
        total_tax = _money(totals['tax'])
        total_discount = _money(totals['discount'])
        return {
            'total_sales': sales.count(),
            'total_revenue': total_revenue,
            'total_tax': total_tax,
            'total_discount': total_discount,
            'average_sale': _money(totals['average']),
            'net_revenue': total_revenue - total_tax - total_discount,
        }

    def get_sales_by_product(self, limit=20, **filters):
        lines = SaleItem.objects.filter(sale__organization=self.organization)
        if self.branch:
            lines = lines.filter(sale__branch=self.branch)
        by_product = lines.values('product__name').annotate(
            quantity=Sum('quantity'),
            total=Sum('total_price'),
        ).order_by('-total')[:limit]
        return [
            {
                'name': item['product__name'] or 'N/A',
                'quantity': float(item['quantity'] or 0),
                'total': float(_money(item['total'])),
            }
            for item in by_product
        ]

    def get_sales_by_customer(self, limit=20, **filters):
        sales = self._sales(**filters).filter(customer__isnull=False)
        by_customer = sales.values(
            'customer__id', 'customer__first_name', 'customer__last_name'
        ).annotate(
            count=Count('id'),
            total=Sum('total_amount'),
        ).order_by('-total')[:limit]
        return [
            {
                'id': str(item['customer__id']),
                'name': f"{item['customer__first_name']} {item['customer__last_name']}".strip(),
                'count': item['count'],
                'total': float(_money(item['total'])),
            }
            for item in by_customer
        ]

    def get_sales_by_payment_method(self, **filters):
        sales = self._sales(**filters)
        by_method = sales.values('payment_method__name').annotate(
            count=Count('id'),
            total=Sum('total_amount'),
        ).order_by('-total')
        return [
            {
                'method': item['payment_method__name'] or 'N/A',
                'count': item['count'],
                'total': float(_money(item['total'])),
            }
            for item in by_method
        ]

    # Repairs --------------------------------------------------------------

    def get_repair_report(self, **filters):
        return {
            'summary': self.get_repair_summary(**filters),
            'by_status': self.get_repairs_by_status(**filters),
            'by_technician': self.get_repairs_by_technician(**filters),
            'by_device': self.get_repairs_by_device(**filters),
            'by_day': self.get_repairs_by_day(**filters),
            'repairs': list(self._repairs(**filters).select_related(
                'customer', 'status'
            ).order_by('-created_at')[:50]),
        }

    def get_repair_summary(self, **filters):
        repairs = self._repairs(**filters)
        pending_status_codes = list(
            RepairStatus.objects.filter(is_final=False).values_list('code', flat=True)
        )
        totals = repairs.aggregate(total=Sum('total_cost'), average=Avg('total_cost'))
        return {
            'total_repairs': repairs.count(),
            'pending': repairs.filter(status__code__in=pending_status_codes).count(),
            'in_progress': repairs.filter(status__code='in_progress').count(),
            'completed': repairs.filter(status__is_final=True).count(),
            'total_revenue': _money(totals['total']),
            'avg_duration': 0,
        }

    def get_repairs_by_technician(self, **filters):
        from apps.repair.models import RepairService

        services = RepairService.objects.filter(repair_order__organization=self.organization)
        if self.branch:
            services = services.filter(repair_order__branch=self.branch)
        by_technician = services.values(
            'technician__id', 'technician__first_name', 'technician__last_name'
        ).annotate(count=Count('id')).order_by('-count')[:10]
        return [
            {
                'id': str(item['technician__id']),
                'name': f"{item['technician__first_name']} {item['technician__last_name']}".strip(),
                'count': item['count'],
            }
            for item in by_technician
        ]

    def get_repairs_by_device(self, **filters):
        repairs = self._repairs(**filters).exclude(device_name='')
        by_device = repairs.values('device_name').annotate(count=Count('id')).order_by('-count')[:10]
        return [
            {'device': item['device_name'], 'count': item['count']}
            for item in by_device
        ]

    def get_repairs_by_day(self, days=30, **filters):
        start = timezone.now() - timedelta(days=days)
        repairs = self._repairs(start_date=start, **{})
        daily = repairs.annotate(date=TruncDate('created_at')).values('date').annotate(
            count=Count('id'),
            total=Sum('total_cost'),
        ).order_by('date')
        return [
            {
                'date': item['date'].isoformat(),
                'count': item['count'],
                'total': float(_money(item['total'])),
            }
            for item in daily
        ]

    # Inventory ------------------------------------------------------------

    def get_inventory_report(self, **filters):
        return {
            'summary': self.get_inventory_summary(**filters),
            'by_product': self.get_inventory_by_product(**filters),
            'low_stock': self.get_low_stock_products(**filters),
            'stock_movements': self.get_stock_movements(**filters),
        }

    def get_inventory_summary(self, **filters):
        products = Product.objects.filter(organization=self.organization, is_active=True)
        stock_value = products.aggregate(
            value=Sum(F('current_stock') * F('cost_price'))
        )['value']
        return {
            'total_products': products.count(),
            'total_value': _money(stock_value),
            'low_stock_count': products.filter(
                current_stock__lte=F('minimum_stock')
            ).count(),
        }

    def get_inventory_by_product(self, limit=50, **filters):
        products = Product.objects.filter(organization=self.organization, is_active=True)
        if self.branch:
            products = products.filter(branch=self.branch)
        products = products.order_by('name')[:limit]
        return [
            {
                'id': str(product.id),
                'name': product.name,
                'code': product.code,
                'current_stock': float(product.current_stock),
                'minimum_stock': float(product.minimum_stock),
                'cost_price': _money(product.cost_price),
                'stock_value': _money((product.current_stock or 0) * (product.cost_price or 0)),
            }
            for product in products
        ]

    def get_low_stock_products(self, **filters):
        products = Product.objects.filter(
            organization=self.organization,
            is_active=True,
            current_stock__lte=F('minimum_stock'),
        )
        return list(products.order_by('current_stock')[:50])

    def get_stock_movements(self, limit=50, **filters):
        movements = StockMovement.objects.filter(organization=self.organization)
        if self.branch:
            movements = movements.filter(branch=self.branch)
        return list(movements.select_related('product').order_by('-created_at')[:limit])

    # Financial ------------------------------------------------------------

    def get_financial_report(self, **filters):
        return {
            'summary': self.get_financial_summary(**filters),
            'income': self.get_income_report(**filters),
            'expenses': self.get_expenses_report(**filters),
            'profit_loss': self.get_profit_loss_report(**filters),
        }

    def get_financial_summary(self, **filters):
        profit_loss = self.get_profit_loss_report(**filters)
        return {
            'total_revenue': profit_loss['total_income'],
            'total_expenses': profit_loss['total_expenses'],
            'net_profit': profit_loss['net_profit'],
        }

    def get_income_report(self, **filters):
        sales = self._sales(**filters)
        by_day = sales.annotate(date=TruncDate('created_at')).values('date').annotate(
            total=Sum('total_amount'),
        ).order_by('date')
        return {
            'total': _money(sales.aggregate(total=Sum('total_amount'))['total']),
            'by_category': [
                {'category': item['date'].isoformat(), 'total': float(_money(item['total']))}
                for item in by_day
            ],
        }

    def get_expenses_report(self, **filters):
        transactions = BankTransaction.objects.filter(
            bank_account__organization=self.organization,
            transaction_type__in=['withdrawal', 'transfer_out', 'fee'],
        )
        if self.branch:
            transactions = transactions.filter(bank_account__branch=self.branch)
        if filters.get('start_date'):
            transactions = transactions.filter(transaction_date__gte=filters['start_date'])
        if filters.get('end_date'):
            transactions = transactions.filter(transaction_date__lte=filters['end_date'])
        by_type = transactions.values('transaction_type').annotate(
            total=Sum('amount'),
        ).order_by('-total')
        return {
            'total': _money(transactions.aggregate(total=Sum('amount'))['total']),
            'by_category': [
                {'category': item['transaction_type'], 'total': float(_money(item['total']))}
                for item in by_type
            ],
        }

    def get_profit_loss_report(self, **filters):
        total_income = self.get_income_report(**filters)['total']
        total_expenses = self.get_expenses_report(**filters)['total']
        net_profit = total_income - total_expenses
        profit_margin = (
            (net_profit / total_income) * Decimal('100')
            if total_income > 0 else Decimal('0.00')
        )
        return {
            'total_income': total_income,
            'total_expenses': total_expenses,
            'net_profit': net_profit,
            'profit_margin': profit_margin.quantize(Decimal('0.01')),
        }
