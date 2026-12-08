"""
Seed the FixSoftRepair Pro database with realistic demo data.

The script is idempotent: every record is created with get_or_create, so it can
be re-run safely and only fills in what is missing.

Usage:
    python scripts/seed_database.py
    python scripts/seed_database.py --settings config.settings.development
    SEED_ADMIN_PASSWORD='s3cret' python scripts/seed_database.py
"""

import argparse
import os
import sys
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import django

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

parser = argparse.ArgumentParser(description="Seed the FixSoftRepair Pro database.")
parser.add_argument(
    "--settings",
    default=os.environ.get("DJANGO_SETTINGS_MODULE", "config.settings.development"),
    help="Django settings module (default: config.settings.development)",
)
args, _ = parser.parse_known_args()

os.environ.setdefault("DJANGO_SETTINGS_MODULE", args.settings)
django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from django.db import transaction  # noqa: E402
from django.utils import timezone  # noqa: E402

from apps.accounts.models import Role  # noqa: E402
from apps.accounting.models import Account, AccountType, ChartOfAccounts  # noqa: E402
from apps.branches.models import Branch, BranchUserAccess  # noqa: E402
from apps.crm.models import (  # noqa: E402
    Customer,
    CustomerGroup,
    CustomerSource,
    CustomerType,
    Device,
    DeviceBrand,
    DeviceCategory,
    DeviceModel,
)
from apps.financial.models import (  # noqa: E402
    Expense,
    ExpenseCategory,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    InvoiceType,
    Payment,
)
from apps.hr.models import Department, Employee, EmploymentType, LeaveType, Position  # noqa: E402
from apps.inventory.models import (  # noqa: E402
    Product,
    ProductBrand,
    ProductCategory,
    Service,
    UnitOfMeasure,
    Warehouse,
)
from apps.notifications.models import Notification  # noqa: E402
from apps.organizations.models import Organization, OrganizationMembership  # noqa: E402
from apps.pos.models import (  # noqa: E402
    CashRegister,
    PaymentMethod,
    POSSettings,
    Sale,
    SaleItem,
    SalePayment,
)
from apps.repair.models import (  # noqa: E402
    RepairCategory,
    RepairOrder,
    RepairPart,
    RepairPriority,
    RepairService,
    RepairStatus,
    RepairType,
)
from apps.settings.models import OrganizationSetting, SettingCategory, SystemSetting  # noqa: E402
from apps.suppliers.models import Supplier, SupplierCategory, SupplierContact  # noqa: E402

DEFAULT_ADMIN_PASSWORD = "ChangeMe123!"
NOW = timezone.now()
TODAY = NOW.date()


def seed(model, lookup, defaults=None):
    obj, created = model.objects.get_or_create(**lookup, defaults=defaults or {})
    label = f"{model.__name__} {list(lookup.values())[0]}"
    print(f"  {'created' if created else 'exists '} {label}")
    return obj, created


@transaction.atomic
def run(admin_password):
    print("== Organization and branches ==")
    org, _ = seed(
        Organization,
        {"code": "FIXPRO"},
        {
            "name": "FixSoftRepair Pro",
            "legal_name": "SARL FixSoft Repair",
            "industry": "gsm_repair",
            "business_activity": "GSM and electronics repair and retail",
            "tax_identification_number": "001654321098765",
            "tax_authority": "DGI Algeria",
            "address": "12 Rue Didouche Mourad, Alger",
            "city": "Alger",
            "country": "Algeria",
            "email": "contact@fixsoftrepair.dz",
            "phone": "+21321445566",
            "currency": "DZD",
        },
    )
    branch_main, _ = seed(
        Branch,
        {"organization": org, "code": "MAIN"},
        {
            "name": "Main Store - Alger Centre",
            "is_main_branch": True,
            "address": "12 Rue Didouche Mourad, Alger",
            "city": "Alger",
            "country": "Algeria",
            "phone": "+21321445566",
            "email": "main@fixsoftrepair.dz",
        },
    )
    branch_south, _ = seed(
        Branch,
        {"organization": org, "code": "BAB-EZZOUAR"},
        {
            "name": "Bab Ezzouar Branch",
            "address": "5 Cité 5 Juillet, Bab Ezzouar",
            "city": "Bab Ezzouar",
            "country": "Algeria",
            "phone": "+21321876543",
            "email": "bab.ezzouar@fixsoftrepair.dz",
        },
    )

    print("== Roles and users ==")
    role_admin, _ = seed(
        Role,
        {"code": "ADMIN"},
        {
            "name": "Administrator",
            "description": "Full access to every module",
            "is_system": True,
            "level": 100,
        },
    )
    role_manager, _ = seed(
        Role,
        {"code": "MANAGER"},
        {
            "name": "Branch Manager",
            "description": "Manages a branch and its team",
            "is_system": True,
            "level": 70,
        },
    )
    role_tech, _ = seed(
        Role,
        {"code": "TECHNICIAN"},
        {
            "name": "Technician",
            "description": "Handles repair orders",
            "is_system": True,
            "level": 40,
        },
    )
    role_cashier, _ = seed(
        Role,
        {"code": "CASHIER"},
        {
            "name": "Cashier",
            "description": "Runs the point of sale",
            "is_system": True,
            "level": 30,
        },
    )

    User = get_user_model()
    users = {}
    user_specs = [
        ("admin@fixflow.local", "admin", "Karim", "Benali", role_admin, True),
        ("manager@fixflow.local", "manager", "Amine", "Haddad", role_manager, False),
        ("technician@fixflow.local", "technician", "Sofiane", "Meziane", role_tech, False),
        ("cashier@fixflow.local", "cashier", "Lina", "Cherif", role_cashier, False),
    ]
    for email, username, first_name, last_name, role, is_super in user_specs:
        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                "username": username,
                "first_name": first_name,
                "last_name": last_name,
                "organization": org,
                "branch": branch_main,
                "is_staff": is_super,
                "is_superuser": is_super,
                "language": "en",
            },
        )
        if created:
            user.set_password(admin_password)
            user.save()
        user.roles.add(role)
        print(f"  {'created' if created else 'exists '} User {email}")
        users[username] = user
    seed(OrganizationMembership, {"organization": org, "user": users["manager"]}, {})
    for username in ("manager", "technician", "cashier"):
        seed(
            BranchUserAccess, {"user": users[username], "branch": branch_main}, {"can_access": True}
        )
    seed(
        BranchUserAccess,
        {"user": users["manager"], "branch": branch_south},
        {"can_access": True, "can_manage": True},
    )

    print("== CRM ==")
    type_individual, _ = seed(
        CustomerType, {"organization": org, "code": "IND"}, {"name": "Individual"}
    )
    type_company, _ = seed(
        CustomerType, {"organization": org, "code": "COR"}, {"name": "Corporate"}
    )
    seed(CustomerSource, {"code": "WALK"}, {"name": "Walk-in"})
    source_referral, _ = seed(CustomerSource, {"code": "REF"}, {"name": "Referral"})
    seed(CustomerSource, {"code": "WEB"}, {"name": "Website"})
    group_retail, _ = seed(
        CustomerGroup,
        {"organization": org, "branch": branch_main, "code": "RETAIL"},
        {
            "name": "Retail",
            "discount_percentage": Decimal("0.00"),
            "credit_limit": Decimal("50000.00"),
        },
    )

    customer_specs = [
        (
            "CLI-0001",
            "Yacine",
            "Bouzid",
            None,
            "yacine.bouzid@example.dz",
            "+213555123401",
            "active",
            "Alger",
        ),
        (
            "CLI-0002",
            "Nadia",
            "Ferhat",
            None,
            "nadia.ferhat@example.dz",
            "+213555123402",
            "vip",
            "Alger",
        ),
        (
            "CLI-0003",
            "Omar",
            "Slimani",
            None,
            "omar.slimani@example.dz",
            "+213555123403",
            "active",
            "Bab Ezzouar",
        ),
        (
            "CLI-0004",
            "Meriem",
            "Belkacem",
            "Beta Telecom SARL",
            "contact@betatelecom.dz",
            "+213770987654",
            "active",
            "Alger",
        ),
        (
            "CLI-0005",
            "Rachid",
            "Toumi",
            None,
            "rachid.toumi@example.dz",
            "+213661456789",
            "prospect",
            "Alger",
        ),
    ]
    customers = {}
    for code, first_name, last_name, company, email, phone, status, city in customer_specs:
        customer, _ = seed(
            Customer,
            {"organization": org, "code": code},
            {
                "organization": org,
                "branch": branch_main,
                "customer_type": type_company if company else type_individual,
                "customer_group": group_retail,
                "source": source_referral,
                "first_name": first_name,
                "last_name": last_name,
                "company_name": company,
                "email": email,
                "mobile": phone,
                "city": city,
                "country": "Algeria",
                "status": status,
            },
        )
        customers[code] = customer

    brand_apple, _ = seed(
        DeviceBrand, {"organization": org, "code": "APPLE"}, {"name": "Apple"}
    )
    brand_samsung, _ = seed(
        DeviceBrand, {"organization": org, "code": "SAMSUNG"}, {"name": "Samsung"}
    )
    brand_xiaomi, _ = seed(
        DeviceBrand, {"organization": org, "code": "XIAOMI"}, {"name": "Xiaomi"}
    )
    cat_phone, _ = seed(
        DeviceCategory, {"code": "PHONE"}, {"name": "Smartphone", "icon": "fa-mobile-alt"}
    )
    cat_laptop, _ = seed(
        DeviceCategory, {"code": "LAPTOP"}, {"name": "Laptop", "icon": "fa-laptop"}
    )
    model_iphone, _ = seed(
        DeviceModel,
        {"organization": org, "brand": brand_apple, "code": "IP13"},
        {
            "name": "iPhone 13",
            "specifications": {"screen": "6.1 OLED", "chip": "A15"},
        },
    )
    model_galaxy, _ = seed(
        DeviceModel,
        {"organization": org, "brand": brand_samsung, "code": "S22"},
        {
            "name": "Galaxy S22",
            "specifications": {"screen": "6.1 AMOLED", "chip": "Snapdragon 8 Gen 1"},
        },
    )
    model_redmi, _ = seed(
        DeviceModel,
        {"organization": org, "brand": brand_xiaomi, "code": "RN12"},
        {
            "name": "Redmi Note 12",
            "specifications": {"screen": "6.67 AMOLED", "chip": "Snapdragon 685"},
        },
    )

    device_specs = [
        ("CLI-0001", "iPhone 13", cat_phone, brand_apple, model_iphone, "356789104512301"),
        ("CLI-0002", "Galaxy S22", cat_phone, brand_samsung, model_galaxy, "351122334455601"),
        ("CLI-0003", "Redmi Note 12", cat_phone, brand_xiaomi, model_redmi, "864512030145601"),
        ("CLI-0004", "Dell Latitude 5520", cat_laptop, brand_apple, None, None),
    ]
    for code, name, category, brand, model, imei in device_specs:
        seed(
            Device,
            {
                "organization": org,
                "branch": branch_main,
                "customer": customers[code],
                "name": name,
            },
            {
                "branch": branch_main,
                "category": category,
                "brand": brand,
                "model": model,
                "serial_number": imei or "",
                "imei_1": imei or "",
                "status": "active",
            },
        )

    print("== Inventory ==")
    seed(
        Warehouse,
        {"organization": org, "code": "WH-MAIN"},
        {
            "branch": branch_main,
            "name": "Main Warehouse",
        },
    )
    unit_pc, _ = seed(UnitOfMeasure, {"code": "PC"}, {"name": "Piece"})
    seed(UnitOfMeasure, {"code": "HR"}, {"name": "Hour"})
    cat_screens, _ = seed(
        ProductCategory,
        {"organization": org, "branch": branch_main, "code": "SCREENS"},
        {
            "branch": branch_main,
            "name": "Screens",
        },
    )
    cat_batteries, _ = seed(
        ProductCategory,
        {"organization": org, "branch": branch_main, "code": "BATTERIES"},
        {
            "branch": branch_main,
            "name": "Batteries",
        },
    )
    cat_accessories, _ = seed(
        ProductCategory,
        {"organization": org, "branch": branch_main, "code": "ACCESSORIES"},
        {
            "branch": branch_main,
            "name": "Accessories",
        },
    )
    seed(ProductBrand, {"code": "GEN"}, {"name": "Generic"})
    product_specs = [
        ("SCR-IP13", "iPhone 13 OLED Screen", "SCREENS", "part", 8, 12000, 19000),
        ("SCR-S22", "Galaxy S22 AMOLED Screen", "SCREENS", "part", 5, 14000, 21000),
        ("BAT-IP13", "iPhone 13 Battery", "BATTERIES", "part", 12, 3500, 6500),
        ("BAT-S22", "Galaxy S22 Battery", "BATTERIES", "part", 9, 3800, 7000),
        ("ACC-CBL-C", "USB-C Charging Cable 1m", "ACCESSORIES", "accessory", 40, 350, 900),
        ("ACC-CHG-20", "20W Fast Charger", "ACCESSORIES", "accessory", 25, 1200, 2500),
    ]
    products = {}
    for code, name, category, product_type, stock, purchase_price, selling_price in product_specs:
        product, _ = seed(
            Product,
            {"organization": org, "branch": branch_main, "code": code},
            {
                "branch": branch_main,
                "name": name,
                "sku": code,
                "category": {
                    "SCREENS": cat_screens,
                    "BATTERIES": cat_batteries,
                    "ACCESSORIES": cat_accessories,
                }[category],
                "product_type": product_type,
                "unit": unit_pc,
                "initial_stock": Decimal(stock),
                "current_stock": Decimal(stock),
                "minimum_stock": Decimal(3),
                "purchase_price": Decimal(purchase_price),
                "cost_price": Decimal(purchase_price),
                "selling_price": Decimal(selling_price),
                "tax_rate": Decimal("19.00"),
            },
        )
        products[code] = product

    service_specs = [
        ("SRV-DIAG", "Diagnostic", "diagnostic", 1000, 30),
        ("SRV-SCR", "Screen Replacement Labor", "labor", 2000, 60),
        ("SRV-BAT", "Battery Replacement Labor", "labor", 1500, 45),
        ("SRV-OS", "OS Reinstall and Cleanup", "labor", 1800, 90),
    ]
    services = {}
    for code, name, service_type, price, duration in service_specs:
        service, _ = seed(
            Service,
            {"organization": org, "branch": branch_main, "code": code},
            {
                "branch": branch_main,
                "name": name,
                "service_type": service_type,
                "price": Decimal(price),
                "cost": Decimal(price) / 2,
                "estimated_duration": duration,
            },
        )
        services[code] = service

    print("== Repair ==")
    status_specs = [
        ("RECEIVED", "Received", 1, True, False),
        ("DIAGNOSING", "Diagnosing", 2, False, False),
        ("AWAITING-PARTS", "Awaiting Parts", 3, False, False),
        ("IN-PROGRESS", "In Progress", 4, False, False),
        ("REPAIRED", "Repaired", 5, False, False),
        ("DELIVERED", "Delivered", 6, False, True),
        ("CANCELLED", "Cancelled", 7, False, True),
    ]
    statuses = {}
    for code, name, sequence, is_initial, is_final in status_specs:
        status, _ = seed(
            RepairStatus,
            {"code": code},
            {
                "name": name,
                "sequence": sequence,
                "is_initial": is_initial,
                "is_final": is_final,
            },
        )
        statuses[code] = status

    priorities = {}
    for code, name, level, hours in [
        ("LOW", "Low", 1, 72),
        ("NORMAL", "Normal", 2, 48),
        ("HIGH", "High", 3, 24),
        ("URGENT", "Urgent", 4, 6),
    ]:
        priority, _ = seed(
            RepairPriority,
            {"code": code},
            {
                "name": name,
                "level": level,
                "estimated_hours": hours,
            },
        )
        priorities[code] = priority

    cat_hardware, _ = seed(RepairCategory, {"code": "HARDWARE"}, {"name": "Hardware"})
    cat_software, _ = seed(RepairCategory, {"code": "SOFTWARE"}, {"name": "Software"})
    type_screen, _ = seed(
        RepairType,
        {"code": "SCREEN-REPL"},
        {
            "name": "Screen Replacement",
            "category": cat_hardware,
            "estimated_cost": Decimal("19000.00"),
        },
    )
    type_battery, _ = seed(
        RepairType,
        {"code": "BATT-REPL"},
        {
            "name": "Battery Replacement",
            "category": cat_hardware,
            "estimated_cost": Decimal("6500.00"),
        },
    )
    type_os, _ = seed(
        RepairType,
        {"code": "OS-REINSTALL"},
        {
            "name": "OS Reinstall",
            "category": cat_software,
            "estimated_cost": Decimal("1800.00"),
        },
    )

    repair_specs = [
        (
            "REP-0001",
            "CLI-0001",
            "IN-PROGRESS",
            "HIGH",
            "SCREEN-REPL",
            "SCR-IP13",
            "SRV-SCR",
            "Cracked screen after drop, touch partially unresponsive.",
        ),
        (
            "REP-0002",
            "CLI-0002",
            "DELIVERED",
            "NORMAL",
            "BATT-REPL",
            "BAT-S22",
            "SRV-BAT",
            "Battery drains within two hours and the phone shuts down at 30%.",
        ),
        (
            "REP-0003",
            "CLI-0003",
            "DIAGNOSING",
            "URGENT",
            "OS-REINSTALL",
            None,
            "SRV-DIAG",
            "Boot loop after failed update, customer data backup requested.",
        ),
    ]
    for (
        order_number,
        cust_code,
        status_code,
        priority_code,
        type_code,
        part_code,
        service_code,
        issue,
    ) in repair_specs:
        device = Device.objects.filter(organization=org, customer=customers[cust_code]).first()
        order, _ = seed(
            RepairOrder,
            {"organization": org, "branch": branch_main, "order_number": order_number},
            {
                "branch": branch_main,
                "customer": customers[cust_code],
                "device": device,
                "device_name": device.name if device else "",
                "device_imei": (device.serial_number or "") if device else "",
                "repair_type": {
                    "SCREEN-REPL": type_screen,
                    "BATT-REPL": type_battery,
                    "OS-REINSTALL": type_os,
                }[type_code],
                "repair_category": cat_hardware if type_code != "OS-REINSTALL" else cat_software,
                "status": statuses[status_code],
                "priority": priorities[priority_code],
                "issue_description": issue,
                "assigned_to": users["technician"],
                "received_date": NOW - timedelta(days=3),
                "promised_date": NOW + timedelta(days=2),
            },
        )
        if part_code:
            product = products[part_code]
            seed(
                RepairPart,
                {"repair_order": order, "part_name": product.name},
                {
                    "part": product,
                    "part_code": product.code,
                    "quantity": Decimal(1),
                    "unit_cost": product.purchase_price,
                    "total_cost": product.purchase_price,
                },
            )
        service = services[service_code]
        seed(
            RepairService,
            {"repair_order": order, "service_name": service.name},
            {
                "service": service,
                "service_code": service.code,
                "quantity": Decimal(1),
                "unit_price": service.price,
                "total_price": service.price,
                "duration_minutes": service.estimated_duration,
                "technician": users["technician"],
            },
        )

    print("== Suppliers ==")
    cat_parts, _ = seed(SupplierCategory, {"code": "PARTS"}, {"name": "Spare Parts"})
    cat_access, _ = seed(SupplierCategory, {"code": "ACCESSORIES"}, {"name": "Accessories"})
    supplier_specs = [
        (
            "FRN-001",
            "GSM Parts Import",
            "SARL GSM Parts Import",
            cat_parts,
            "sales@gsmparts.dz",
            "+21321778899",
            "Alger",
        ),
        (
            "FRN-002",
            "Accessoires Plus",
            "EURL Accessoires Plus",
            cat_access,
            "contact@accessoiresplus.dz",
            "+21331887766",
            "Oran",
        ),
        (
            "FRN-003",
            "TechSource DZ",
            "TechSource Distribution DZ",
            cat_parts,
            "orders@techsource.dz",
            "+21323998877",
            "Alger",
        ),
    ]
    suppliers = {}
    for code, name, company, category, email, phone, city in supplier_specs:
        supplier, _ = seed(
            Supplier,
            {"organization": org, "branch": branch_main, "code": code},
            {
                "branch": branch_main,
                "category": category,
                "name": name,
                "company_name": company,
                "email": email,
                "phone": phone,
                "city": city,
                "country": "Algeria",
                "payment_terms": "net_30",
            },
        )
        suppliers[code] = supplier
    seed(
        SupplierContact,
        {"supplier": suppliers["FRN-001"], "first_name": "Walid"},
        {
            "last_name": "Rahmani",
            "email": "walid@gsmparts.dz",
            "phone": "+213555998877",
            "position": "Sales Manager",
        },
    )
    seed(
        SupplierContact,
        {"supplier": suppliers["FRN-003"], "first_name": "Imane"},
        {
            "last_name": "Larbi",
            "email": "imane@techsource.dz",
            "phone": "+213555112233",
            "position": "Account Manager",
        },
    )

    print("== Point of sale ==")
    method_cash, _ = seed(
        PaymentMethod,
        {"code": "CASH"},
        {
            "name": "Cash",
            "is_cash": True,
            "icon": "fa-money-bill",
        },
    )
    method_card, _ = seed(
        PaymentMethod,
        {"code": "CARD"},
        {
            "name": "Card",
            "is_card": True,
            "icon": "fa-credit-card",
        },
    )
    seed(
        PaymentMethod,
        {"code": "MOBILE"},
        {
            "name": "Mobile Payment",
            "is_mobile": True,
            "icon": "fa-mobile-alt",
        },
    )
    register, _ = seed(
        CashRegister,
        {"organization": org, "code": "REG-1"},
        {
            "branch": branch_main,
            "name": "Counter Register 1",
            "initial_amount": Decimal("20000.00"),
            "current_amount": Decimal("41500.00"),
            "is_open": True,
            "opened_at": NOW - timedelta(hours=6),
            "opened_by": users["cashier"],
        },
    )
    seed(
        POSSettings,
        {"organization": org, "branch": branch_main},
        {
            "default_payment_method": method_cash,
            "default_cash_register": register,
            "receipt_header": "FixSoftRepair Pro - Main Store",
            "receipt_footer": "Thank you for your visit!",
            "default_tax_rate": Decimal("19.00"),
        },
    )

    sale_specs = [
        (
            "VTE-0001",
            "CLI-0001",
            "paid",
            "CASH",
            [("ACC-CBL-C", 2), ("ACC-CHG-20", 1)],
            "CASH",
            1.0,
        ),
        ("VTE-0002", "CLI-0002", "partial", "CARD", [("SCR-S22", 1), ("SRV-DIAG", 1)], "CARD", 0.6),
        ("VTE-0003", None, "draft", "CASH", [("ACC-CBL-C", 1)], None, 0.0),
    ]
    for sale_number, cust_code, status, method_code, items, paid_method, paid_ratio in sale_specs:
        sale, _ = seed(
            Sale,
            {"organization": org, "sale_number": sale_number},
            {
                "branch": branch_main,
                "sale_type": "retail",
                "status": status,
                "customer": customers.get(cust_code),
                "cash_register": register if status != "draft" else None,
                "payment_method": None,
                "sold_by": users["cashier"],
            },
        )
        subtotal = Decimal(0)
        for code, quantity in items:
            if code in products:
                product = products[code]
                unit_price = product.selling_price
                name = product.name
                product_kwargs = {"product": product, "product_code": product.code}
            else:
                service = services[code]
                unit_price = service.price
                name = service.name
                product_kwargs = {"service": service}
            total_price = unit_price * Decimal(quantity)
            subtotal += total_price
            seed(
                SaleItem,
                {"sale": sale, "product_name": name},
                {
                    "quantity": Decimal(quantity),
                    "unit_price": unit_price,
                    "total_price": total_price,
                    "tax_rate": Decimal("19.00"),
                    **product_kwargs,
                },
            )
        tax_amount = (subtotal * Decimal("0.19")).quantize(Decimal("0.01"))
        total_amount = subtotal + tax_amount
        amount_paid = (total_amount * Decimal(paid_ratio)).quantize(Decimal("0.01"))
        sale.subtotal = subtotal
        sale.tax_amount = tax_amount
        sale.total_amount = total_amount
        sale.amount_paid = amount_paid
        sale.balance = total_amount - amount_paid
        sale.payment_status = (
            "paid" if sale.balance == 0 else ("partial" if amount_paid else "pending")
        )
        sale.save()
        if amount_paid:
            seed(
                SalePayment,
                {"sale": sale},
                {
                    "payment_method": {"CASH": method_cash, "CARD": method_card}.get(
                        paid_method, method_cash
                    ),
                    "amount": amount_paid,
                    "status": "completed",
                    "processed_by": users["cashier"],
                },
            )
        print(f"  refreshed Sale {sale_number} totals (total={total_amount}, paid={amount_paid})")

    print("== Financial ==")
    status_draft, _ = seed(InvoiceStatus, {"code": "DRAFT"}, {"name": "Draft", "sequence": 1})
    status_sent, _ = seed(InvoiceStatus, {"code": "SENT"}, {"name": "Sent", "sequence": 2})
    status_paid, _ = seed(
        InvoiceStatus, {"code": "PAID"}, {"name": "Paid", "sequence": 3, "is_final": True}
    )
    seed(
        InvoiceStatus, {"code": "CANCELLED"}, {"name": "Cancelled", "sequence": 4, "is_final": True}
    )
    type_sale, _ = seed(InvoiceType, {"code": "SALE"}, {"name": "Sale Invoice"})
    seed(InvoiceType, {"code": "PURCHASE"}, {"name": "Purchase Invoice"})

    invoice_specs = [
        ("INV-0001", "CLI-0001", "PAID", [("SCR-IP13", 1), ("SRV-SCR", 1)], 1.0),
        ("INV-0002", "CLI-0003", "SENT", [("ACC-CHG-20", 2)], 0.0),
    ]
    for invoice_number, cust_code, status_code, items, paid_ratio in invoice_specs:
        subtotal = Decimal(0)
        invoice, _ = seed(
            Invoice,
            {"organization": org, "branch": branch_main, "invoice_number": invoice_number},
            {
                "branch": branch_main,
                "invoice_type": type_sale,
                "status": {"DRAFT": status_draft, "SENT": status_sent, "PAID": status_paid}[
                    status_code
                ],
                "customer": customers.get(cust_code),
                "due_date": TODAY + timedelta(days=15),
                "created_by": users["manager"],
            },
        )
        for code, quantity in items:
            if code in products:
                product = products[code]
                unit_price = product.selling_price
                description = product.name
                product_kwargs = {"product": product}
            else:
                service = services[code]
                unit_price = service.price
                description = service.name
                product_kwargs = {"service": service}
            total_price = unit_price * Decimal(quantity)
            subtotal += total_price
            seed(
                InvoiceItem,
                {"invoice": invoice, "description": description},
                {
                    "quantity": Decimal(quantity),
                    "unit_price": unit_price,
                    "total_price": total_price,
                    "tax_rate": Decimal("19.00"),
                    "tax_amount": (total_price * Decimal("0.19")).quantize(Decimal("0.01")),
                    **product_kwargs,
                },
            )
        tax_amount = (subtotal * Decimal("0.19")).quantize(Decimal("0.01"))
        total_amount = subtotal + tax_amount
        amount_paid = (total_amount * Decimal(paid_ratio)).quantize(Decimal("0.01"))
        invoice.subtotal = subtotal
        invoice.tax_amount = tax_amount
        invoice.total_amount = total_amount
        invoice.amount_paid = amount_paid
        invoice.balance = total_amount - amount_paid
        invoice.payment_status = (
            "paid" if invoice.balance == 0 else ("partial" if amount_paid else "pending")
        )
        invoice.save()
        print(f"  refreshed Invoice {invoice_number} (total={total_amount}, paid={amount_paid})")

    seed(
        Payment,
        {"organization": org, "branch": branch_main, "payment_number": "PAY-0001"},
        {
            "branch": branch_main,
            "payment_type": "customer",
            "amount": Decimal("23800.00"),
            "customer": customers["CLI-0001"],
            "payment_method": method_cash,
            "reference": "INV-0001",
            "status": "completed",
            "processed_by": users["cashier"],
        },
    )

    cat_rent, _ = seed(
        ExpenseCategory,
        {"organization": org, "branch": branch_main, "code": "RENT"},
        {
            "branch": branch_main,
            "name": "Rent",
        },
    )
    seed(
        ExpenseCategory,
        {"organization": org, "branch": branch_main, "code": "UTILITIES"},
        {
            "branch": branch_main,
            "name": "Utilities",
        },
    )
    seed(
        Expense,
        {"organization": org, "branch": branch_main, "expense_number": "DEP-0001"},
        {
            "branch": branch_main,
            "category": cat_rent,
            "title": "Store rent - current month",
            "amount": Decimal("80000.00"),
            "total_amount": Decimal("80000.00"),
            "expense_date": TODAY - timedelta(days=5),
            "status": "paid",
            "paid_by": users["manager"],
        },
    )
    seed(
        Expense,
        {"organization": org, "branch": branch_main, "expense_number": "DEP-0002"},
        {
            "branch": branch_main,
            "category": cat_rent,
            "title": "Electricity and internet",
            "amount": Decimal("12500.00"),
            "total_amount": Decimal("12500.00"),
            "expense_date": TODAY - timedelta(days=10),
            "status": "approved",
            "submitted_by": users["manager"],
        },
    )

    print("== Accounting ==")
    types = {}
    for code, name, balance in [
        ("ASSET", "Assets", "debit"),
        ("LIABILITY", "Liabilities", "credit"),
        ("EQUITY", "Equity", "credit"),
        ("INCOME", "Income", "credit"),
        ("EXPENSE", "Expenses", "debit"),
    ]:
        account_type, _ = seed(
            AccountType,
            {"code": code},
            {
                "name": name,
                "normal_balance": balance,
            },
        )
        types[code] = account_type
    coa, _ = seed(
        ChartOfAccounts,
        {"organization": org, "branch": branch_main, "code": "PCG-DZ"},
        {
            "branch": branch_main,
            "name": "Standard Chart of Accounts (DZ)",
            "is_default": True,
        },
    )
    account_specs = [
        ("510", "Cash on Hand", "ASSET", {"is_cash": True, "is_asset": True}),
        ("520", "Bank - CEA", "ASSET", {"is_bank": True, "is_asset": True}),
        ("101", "Share Capital", "EQUITY", {"is_equity": True}),
        ("401", "Accounts Payable - Suppliers", "LIABILITY", {"is_liability": True}),
        ("411", "Accounts Receivable - Customers", "ASSET", {"is_asset": True}),
        ("701", "Product Sales", "INCOME", {"is_revenue": True}),
        ("702", "Service Revenue", "INCOME", {"is_revenue": True}),
        ("601", "Parts Purchases", "EXPENSE", {"is_expense": True}),
        ("610", "Rent", "EXPENSE", {"is_expense": True}),
        ("620", "Salaries", "EXPENSE", {"is_expense": True}),
    ]
    for code, name, type_code, flags in account_specs:
        seed(
            Account,
            {"organization": org, "branch": branch_main, "code": code},
            {
                "branch": branch_main,
                "chart_of_accounts": coa,
                "account_type": types[type_code],
                "name": name,
                **flags,
            },
        )

    print("== HR ==")
    dept_tech, _ = seed(
        Department,
        {"organization": org, "branch": branch_main, "code": "TECH"},
        {
            "branch": branch_main,
            "name": "Technical Department",
        },
    )
    dept_sales, _ = seed(
        Department,
        {"organization": org, "branch": branch_main, "code": "SALES"},
        {
            "branch": branch_main,
            "name": "Sales Department",
        },
    )
    pos_tech, _ = seed(
        Position,
        {"organization": org, "branch": branch_main, "code": "TECHNICIAN"},
        {
            "branch": branch_main,
            "name": "Repair Technician",
        },
    )
    pos_cashier, _ = seed(
        Position,
        {"organization": org, "branch": branch_main, "code": "CASHIER"},
        {
            "branch": branch_main,
            "name": "Cashier",
        },
    )
    type_full, _ = seed(EmploymentType, {"code": "FULL-TIME"}, {"name": "Full Time"})
    seed(EmploymentType, {"code": "PART-TIME"}, {"name": "Part Time"})
    seed(LeaveType, {"code": "ANNUAL"}, {"name": "Annual Leave", "maximum_days": 30})
    seed(LeaveType, {"code": "SICK"}, {"name": "Sick Leave", "maximum_days": 15})

    employee_specs = [
        (
            "EMP-001",
            "Sofiane",
            "Meziane",
            "TECHNICIAN",
            "TECH",
            "technician@fixflow.local",
            "1992-04-18",
            "male",
        ),
        (
            "EMP-002",
            "Lina",
            "Cherif",
            "CASHIER",
            "SALES",
            "cashier@fixflow.local",
            "1996-09-02",
            "female",
        ),
        (
            "EMP-003",
            "Amine",
            "Haddad",
            "TECHNICIAN",
            "TECH",
            "manager@fixflow.local",
            "1988-01-25",
            "male",
        ),
    ]
    for (
        number,
        first_name,
        last_name,
        position_code,
        dept_code,
        email,
        birth,
        gender,
    ) in employee_specs:
        seed(
            Employee,
            {"organization": org, "branch": branch_main, "employee_number": number},
            {
                "branch": branch_main,
                "first_name": first_name,
                "last_name": last_name,
                "position": pos_tech if position_code == "TECHNICIAN" else pos_cashier,
                "department": dept_tech if dept_code == "TECH" else dept_sales,
                "employment_type": type_full,
                "email": email,
                "date_of_birth": birth,
                "gender": gender,
                "hire_date": TODAY - timedelta(days=400),
                "city": "Alger",
                "country": "Algeria",
            },
        )

    print("== Settings and notifications ==")
    cat_general, _ = seed(SettingCategory, {"code": "GENERAL"}, {"name": "General"})
    seed(SettingCategory, {"code": "INVOICING"}, {"name": "Invoicing"})
    seed(
        SystemSetting,
        {"key": "company.default_currency"},
        {
            "value": "DZD",
            "value_type": "string",
            "category": cat_general,
            "description": "Default currency for new organizations",
        },
    )
    seed(
        SystemSetting,
        {"key": "invoice.default_tax_rate"},
        {
            "value": "19",
            "value_type": "integer",
            "category": cat_general,
            "description": "Default VAT rate in percent",
        },
    )
    seed(
        OrganizationSetting,
        {"organization": org, "key": "receipt.footer_message"},
        {
            "value": "Merci de votre visite!",
            "category": cat_general,
        },
    )
    seed(
        Notification,
        {"organization": org, "title": "Low stock alert"},
        {
            "branch": branch_main,
            "user": users["manager"],
            "notification_type": "low_stock",
            "message": "Galaxy S22 AMOLED Screen stock is below the minimum threshold.",
        },
    )

    print("\nSeeding complete.")


def main():
    admin_password = os.environ.get("SEED_ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD)
    if admin_password == DEFAULT_ADMIN_PASSWORD:
        print("WARNING: using the default demo password for seeded users; set SEED_ADMIN_PASSWORD.")
    print(f"Seeding with settings module: {os.environ['DJANGO_SETTINGS_MODULE']}")
    run(admin_password)


if __name__ == "__main__":
    main()
