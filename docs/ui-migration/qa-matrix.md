# QA Matrix — pilot evidence

Executed: full suite `python manage.py test` → **Ran 466 tests, OK (skipped=1)**
(448 previous + 10 stock-adjustment flow + 8 repair-order pilot).
`manage.py check` clean; `makemigrations --check` clean; flake8 clean on changed
files (max-line-length=100, E203/W503 ignored).

The D-1 fix surfaced and fixed 6 pre-existing production bugs (D-2, D-3, D-5,
D-6, D-7, D-8 in `architecture-decisions.md`): inventory/warehouse form kwarg
crashes, supplier crispy-form crash, supplier-category tenant filter crash, POS
sale-detail missing-receipt crash, and non-existent `date` field ordering.

## Automated pilot tests (16)

- Dashboard pilot renders Fomantic shell, no Bootstrap, `json_script` chart payload,
  default page unchanged, login required (5).
- Product list pilot renders shell; default page unchanged; HTMX partial: auth,
  renders rows, search filter, category filter, tenant scoping (other-org data
  excluded), empty state (8).
- Product create form: renders with CSRF; validation errors shown (`ff-error-text`);
  successful create persists product (3).

## Pilot phase 5 additions

- Stock adjustment create flow (`inventory:stockadjustment_create`, previously a
  commented-out stub): header + single-item correction, transactional save,
  product stock update, `StockMovement` audit record (`adjustment_plus` /
  `adjustment_minus`), unit cost defaulting to product cost, branch-scoped
  product queryset. 10 automated tests.
- Repair order list pilot (`repair:repairorder_list`): KPI row,
  search/status/priority filters, status pills, overdue/urgent flags,
  pagination, tenant-scoped. 8 automated tests.
- D-9 fixed: legacy `repair/repairorder_list.html` status/priority filter
  dropdowns iterated nonexistent `status_choices`/`priority_choices` context
  (always empty); now iterate `statuses`/`priorities`.

## Phase 6 — migration waves (5 waves, 148 templates)

Executed after every wave: full suite `python manage.py test` → 466 OK,
`manage.py check` clean, flake8 clean on changed Python files. Codemod
(`scripts/migrate_templates.py`) used only for mechanical token mapping;
pilot patterns reviewed by hand. A second codemod pass removed residual
tokens (`bg-opacity-10`, `btn-group-sm`, `fs-1..6`, `breadcrumb*`, `progress*`,
`dropdown-menu-start`, `card-header-tabs`, `text-md-*`, …).

## Phase 8 — final Bootstrap scan (executed 2026-12-06)

Strict word-boundary scan over `templates/`, `static/css/fixflow/`,
`static/js/fixflow/` for `bootstrap|data-bs-*|btn-*|card-*|modal-*|
dropdown-item|navbar|form-control|form-select|col-(md|lg|sm)-n|badge bg-|
alert-*|nav-tabs|toast-container|text-muted|fw-bold|img-fluid|was-validated`:

- **0 Bootstrap framework references** in templates or FixFlow static.
- Only match class: `bootstrap-icons` CDN in `fomantic/base.html` (intentional,
  ADR-008; CSS-only icon font, no JS coupling).
- Removed in Phase 8: `templates/base/base.html`, 4 dead shell partials
  (`components/{sidebar,topnav,footer,breadcrumbs}.html`),
  `static/css/styles.css`, `static/css/rtl.css`, `static/js/main.js` (legacy
  Bootstrap-JS runtime, unreferenced).
- Migration flag removed: `PilotTemplateMixin` deleted; dashboard, product
  list/create/update, stock-adjustment create and repair-order list now render
  their Fomantic templates directly; 5 legacy twin templates deleted; the
  `?ui=fomantic` parameter is no longer read anywhere.
- Residual conversions: barcode label preview JS rebuilt with `ff-*`
  utilities; `was-validated` → `ff-validated` + FixFlow `:invalid` styling in
  9 form templates; dead `.card-header`/`.filter-card` inline CSS removed;
  DataTables Bootstrap-style `dom` layout removed (framework-neutral layout).
- Pre-existing broken Font Awesome classes fixed: 148 `fas fa-*` usages in 33
  templates referenced a Font Awesome font that was never loaded (broken on
  `main` too). Converted to Bootstrap Icons equivalents; all 119 distinct
  `bi-*` classes used in templates verified present in
  `bootstrap-icons@1.11.2`.

## Manual smoke (loopback dev server, authenticated, Phase 8 final)

| Check | Result |
|---|---|
| Login (email + CSRF) → dashboard redirect | OK (en/fr) |
| Dashboard `/en/`, `/fr/`, `/ar/` | 200, Fomantic shell, no Bootstrap CSS |
| Product list / product create | 200 ×3 languages, Fomantic shell |
| Repair order list | 200 ×3 languages, Fomantic shell |
| Stock adjustment create | 200 ×3 languages, Fomantic shell |
| Customer list | 200 ×3 languages, Fomantic shell |
| Org/branch select, audit logs, suppliers, POS, reports | 200 ×3 languages, Fomantic shell |
| `dir="rtl"` present on every `/ar/` page, absent on `/en/` `/fr/` | OK (39/39 checks) |
| `bootstrap.min.css` in any response | none |
| `collectstatic` exit 0; `semantic.min.css/js`, fonts, tokens in `staticfiles/` | OK |

## Light/dark themes

- Theme switch via topbar menu; persistence `localStorage['fixflow-theme']`
  (`light|dark|system`); pre-paint script prevents FOUC; dark tested by token review
  and smoke check of `data-theme` attribute swap.

## Not executed (environment limits, not claimed)

- Browser console error capture and pixel screenshots (no browser automation in
  environment; recommend Playwright-based setup for a final visual gate).
- Screen-reader pass; full WCAG 2.2 AA audit (semantic structure, labels,
  focus styles and non-color status cues implemented; contrast validated only
  against token math, not a full audit).
- Responsive width matrix (360/430/768/1280 px) — CSS uses logical properties
  and a responsive shell, but no device/emulator verification ran.
- CSP Report-Only deployment (needs a deployed environment to collect
  violations; see known follow-ups in `migration-status.md`).
- `hx-boost` re-enable (deliberately off, ADR-010).
