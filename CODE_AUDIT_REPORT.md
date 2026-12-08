# Code Audit Report — FixSoftRepair Pro

Re-audit date: **2026-12-08**. Initial audit: commit `66e79a6`; this re-audit verifies every
finding against current `main` (`a482d41`, includes PR #10 UI migration — 247 files changed).
Perspective: Django architecture, application security, database integrity, frontend.

Verification performed locally (on `main`):

- `python manage.py check` — clean (0 issues).
- `python manage.py test` — **390 tests, OK (1 skipped)** on SQLite.
- `pip-audit -r requirements.txt` — no known vulnerabilities.
- No `raw()` SQL, no `extra()`, no `|safe` in templates, no `{% autoescape off %}` outside the standard password-reset email.

---

## Verified strengths

- **Settings hardening**: no hardcoded secret (production fails closed without `DJANGO_SECRET_KEY`, `DJANGO_JWT_SIGNING_KEY`, `DATABASE_PASSWORD`, `REDIS_URL` — config/settings/production.py:12-19, 66-76). Separate JWT signing key, HSTS preload, SSL redirect, secure cookies, `ManifestStaticFilesStorage`.
- **Tenant isolation**: single source of truth in `apps/core/tenant.py`; HTML views and DRF both resolve org/branch server-side and fail closed (`TenantContextPermission`, `TenantScopedMixin.filter_by_tenant`/`validate_tenant` deny null ownership). Client-supplied org/branch overrides are rejected on create and update (apps/core/api_mixins.py:223-293).
- **POS API pipeline is genuinely hardened**: server-side numbering with unique-constraint retry, server-recalculated totals, idempotent stock-out, `select_for_update` on stock (apps/pos/services.py).
- **Upload validation** (apps/core/file_validation.py): magic bytes, Pillow decode, decompression-bomb and archive-ratio limits, basename sanitization — fail-closed.
- **Backups**: platform-operator only, realpath containment before serving (apps/backups/views.py:28-39, 87-105).
- **Auth**: email-or-username backend, progressive lockout + per-user/per-IP rate limits, JWT blacklist on rotation.
- **CI**: system checks, migration drift, full suite on SQLite and PostgreSQL 16, dependency audit.
- **UI migration (PR #10)**: self-hosted fonts, new `static/js/fixflow/` utilities, CSRF now handled with `{% csrf_token %}` form tags instead of inline-JS interpolation.

---

## Findings — status after re-audit

### HIGH-1 — HTML POS path bypasses the server-authoritative sale pipeline — **STANDS (unchanged)**

`apps/pos/services.py:1-13` documents that totals are recalculated server-side and stock moves only through the service. The HTML flow does not use that pipeline:

- `SaleForm` exposes `subtotal`, `discount`, `tax_amount`, `total_amount`, `amount_paid`, `balance`, `payment_status` **and** `status` directly to the client (apps/pos/forms.py:14-38).
- `SaleCreateView.form_valid` saves whatever the form contains (apps/pos/views.py:85-89; PR #10 only reformatted this file). A request with `status=confirmed` or `paid` and arbitrary totals creates a "paid" sale with **no stock deduction, no StockMovement, no receipt, and no cash-register/branch validation** — the exact integrity gaps the API pipeline was built to prevent.
- Compounding it, `update_customer_purchases` (apps/pos/signals.py:10-16) adds the client-controlled `total_amount` to `customer.total_purchases` with a non-atomic read-modify-write (`+=` then `save(update_fields=...)`), so the statistic is both forgeable and lost-update prone under concurrency.

Fix direction: route the HTML create/update through `SaleService` (or reduce `SaleForm` to draft-only fields and recompute totals server-side); switch the signal to `F('total_purchases') + ...` or compute it as an aggregate.

### HIGH-2 — Global CRM catalogs are writable by any authenticated user of any tenant — **RESOLVED (Phase 4, org-scope catalogs)**

`CustomerType`, `DeviceBrand`, `DeviceModel` are now organization-scoped (organization FK, per-org `unique_together` on name/code, migrations 0003-0005 with a data backfill that replicates the former global rows per organization and repoints every `Customer`, `Device`, and `RepairOrder` reference). HTML catalog views require organization context and fail closed; DRF catalog viewsets filter by `request.organization`; selectors, forms (including per-org uniqueness validation and org-scoped brand/model/customer-type querysets), serializers (cross-tenant FK validation on `Customer`/`Device` writes), admin, and fixtures are all org-scoped. Regression coverage in `apps/crm/tests/test_orgscope_catalogs.py`.

Scope note (accepted): `CustomerSource`, `CustomerGroup`, and `DeviceCategory` remain platform-global; they have no CRUD views and only feed optional classification fields.

### MEDIUM-1 — Financial services contained the vulnerabilities the rest of the codebase fixed — **RESOLVED (Phase 5)**

Correction to the original finding: `InvoiceService.create_invoice` was not fully dead — the POS invoicing path (`SaleService.create_sale` with `is_invoice=True`) calls it. Remediation: `ExpenseService` and `PaymentService` (truly unreferenced) were deleted; `InvoiceService` was hardened to the POS pattern — organization-scoped customer/supplier lookups with explicit `ValidationError`s, required/existence validation for `invoice_type`/`status`/`payment_method` instead of raw FK ids reaching the database, and race-safe numbering via a retry-on-`IntegrityError` loop inside an atomic block. Star imports in `apps/financial/views.py` were replaced with explicit imports. Regression coverage in `apps/financial/tests/test_services.py`, including the POS→invoice integration path.

Original finding (for the record): `InvoiceService.create_invoice` trusted client-supplied money values, used cross-tenant `Customer.objects.get(id=...)` / `Supplier.objects.get(id=...)`, accepted raw `invoice_type_id`/`status_id`/`approved_by_id`, and `generate_invoice_number` used the racy read-then-increment pattern. `ExpenseService`/`PaymentService` were unreferenced duplicates with the same defects, and `apps/financial/views.py` did `from .models import *` / `from .forms import *`.

### MEDIUM-2 — Third-party CDN scripts without SRI, and no CSP anywhere — **RESOLVED (Phase 6)**

All eight third-party CDN assets in `templates/fomantic/base.html` (Bootstrap Icons, jQuery, HTMX, Alpine.js, Chart.js, DataTables CSS/JS/Responsive) now carry `integrity="sha384-..."` and `crossorigin="anonymous"` with hashes computed from the pinned URLs. A `SecurityHeadersMiddleware` (apps/core/middleware.py, registered last in `MIDDLEWARE`) adds an enforcing `Content-Security-Policy` to every response: `default-src 'self'`, an explicit script/style allowlist limited to the four pinned CDN hosts, `font-src`/`img-src`/`connect-src` restrictions, and `frame-ancestors`/`base-uri`/`form-action` lockdown. `'unsafe-inline'` remains for scripts/styles until the codebase's many inline blocks are migrated to nonces (tracked as follow-up hardening); the policy still blocks every non-allowlisted third-party origin. Regression coverage in `apps/core/tests/test_security_headers.py`.

Original finding (for the record): the rewritten base template loaded Bootstrap Icons, Alpine.js, Chart.js, jQuery and DataTables from `cdn.jsdelivr.net` / `code.jquery.com` / `unpkg.com` / `cdn.datatables.net` with no `integrity`/`crossorigin` attributes, DataTables i18n URLs interpolated `{{ request.LANGUAGE_CODE }}` into third-party CDN paths, and no `Content-Security-Policy` existed anywhere in settings.

Fix direction: pin SRI hashes for all CDN assets (or self-host under `/static/` — the migration already self-hosts fonts, so this is consistent), then introduce a nonce-based CSP incrementally.

### MEDIUM-3 — Global `unique=True` on tenant-scoped financial numbers — **RESOLVED (Phase 7)**

`Invoice.invoice_number`, `Payment.payment_number`, and `Expense.expense_number` are now unique per organization (`unique_together = [['organization', '<number>']]`, plain indexed columns, migration `0003_alter_expense_expense_number_and_more`), keeping tenant databases independently consistent for future per-tenant restore/merge and eliminating the cross-tenant pre-registration denial-of-service. The numbering services' retry-on-`IntegrityError` loops (Phase 5 / POS pattern) remain race-safe because the per-org constraint still catches collisions. Regression coverage in `apps/financial/tests/test_models.py` (`TestPerOrgFinancialNumbers`).

### LOW-1 — Statistics selectors issue one query per stat — **RESOLVED (Phase 8)**

`CustomerSelector.get_customer_statistics` now uses one grouped `values('status').annotate()` query plus two aggregate queries (9 → 3), and `DeviceSelector.get_device_statistics` uses three grouped queries (4 → 3). Regression coverage in `apps/crm/tests/test_selectors.py` enforces both bounds with `assertNumQueries(3)` and validates the aggregated numbers. Note: dashboard templates reference stats keys that never existed (e.g. `stats.total_customers`); that pre-existing display mismatch is a separate cosmetic issue, out of scope here.

### LOW-2 — `csrf_token` interpolated into inline JavaScript — **RESOLVED by PR #10**

The new `templates/fomantic/` templates use `{% csrf_token %}` form tags; the inline-JS interpolation is gone from the base template.

### LOW-3 — Minor hygiene — **RESOLVED (Phase 9)**

- DataTables i18n: the 14 list templates no longer interpolate `{{ request.LANGUAGE_CODE }}` directly into the CDN URL (which 404s for Django's `fr`/`ar` codes); they now include `templates/fomantic/_datatables_language.html`, mapping `fr`→`fr-FR.json`, `ar`→`ar.json`, anything else→`en-GB.json` (all verified live on the CDN). The enforcing CSP's `connect-src` was extended with `https://cdn.datatables.net` — the Phase 6 policy would otherwise block this XHR.
- Remaining star imports in `apps/financial/forms.py` / `apps/financial/selectors.py` removed (both were unused placeholder stubs).
- `.env.example` no longer documents the deprecated `SECURE_BROWSER_XSS_FILTER` header.
- `SaleForm` cash-register queryset (`Q(branch=branch) | Q(branch__isnull=True)`, org-filtered) re-verified against `SaleService` enforcement — they are consistent, no change needed.
- Deferred: renaming the `apps/settings` app to `apps.appsettings` is a cross-cutting refactor with no runtime risk today; left as a follow-up.

---

## Prioritized remediation order

1. ~~HIGH-1 (money/stock integrity on the POS HTML path)~~ — DONE (Phase 3, `SaleService`).
2. ~~HIGH-2 (tenant-scoped or admin-gated CRM catalogs)~~ — DONE (Phase 4).
3. ~~MEDIUM-1 (delete or rewrite dead financial services)~~ — DONE (Phase 5).
4. ~~MEDIUM-2 (SRI + CSP)~~ — DONE (Phase 6).
5. ~~MEDIUM-3 (per-org uniqueness on financial numbers)~~ — DONE (Phase 7).
6. ~~LOW-1 (statistics query counts)~~ — DONE (Phase 8).
7. ~~LOW-3 (minor hygiene: DataTables i18n mapping, dead star imports, stale env docs)~~ — DONE (Phase 9). All audit items are now resolved; only the app-rename follow-up remains deferred.

No tracked-issue identifiers were found for these items; individual remediation PRs should reference this report.
