# Phase 0 — UI Migration Baseline Report

Generated for the FixFlow Bootstrap → Fomantic-UI migration. All figures below were
re-verified against the current `main` branch (`66e79a6`) using
`scripts/ui_inventory.py` (machine-readable output: `inventory.json`,
`inventory-summary.md`). No old audit numbers were reused.

## 1. Stack and environment

| Item | Value |
|---|---|
| Python | 3.12 |
| Django | 5.2.20 (LTS) |
| DRF / SimpleJWT / django-filter / drf-spectacular | 3.18.3 / 5.5.1 / 26.2 / 0.30.0 |
| Database | SQLite in development; PostgreSQL in CI/deployment |
| Cache | Redis via django-redis |
| Static pipeline | `django.contrib.staticfiles` + WhiteNoise-style plain `static/`; no ManifestStorage configured |
| Templates | Project-level `templates/` dir, Django template engine |
| Apps | 22 local apps (accounts, organizations, branches, crm, repair, inventory, suppliers, pos, financial, accounting, hr, reports, dashboard, notifications, settings, audit_logs, backups, documents, barcode, zakat, licensing, core) |

## 2. Template inventory (re-run, current codebase)

- **153 HTML templates** under `templates/`.
- **147 templates extend `base/base.html`**; the remaining 6 are partials/includes
  (`templates/components/*`, `templates/base/breadcrumbs.html`, `templates/base/footer.html`).
- Single-inheritance layout: `base.html` → page templates. No `{% block %}` depth beyond
  `title`, `page_header`, `content`, `extra_css`, `extra_js`.
- Shared components already exist in `templates/components/`: `sidebar.html` (285 lines,
  Alpine-driven), `topnav.html` (174), `breadcrumbs.html` (22), `footer.html` (22).

## 3. Bootstrap usage (current counts)

- Bootstrap 5.3.2 CSS **and** JS bundle loaded from CDN in `base.html` with SRI hashes.
- Bootstrap Icons 1.11.2 from CDN: **514 `bi bi-*` occurrences** across templates.
- **154 `fas fa-*` (Font Awesome) occurrences that reference an icon set which is never
  loaded anywhere** — these render as empty/blank icons today. Candidate for the
  controlled icon migration.
- Bootstrap JS API usage: `data-bs-toggle` ×43, `data-bs-target` ×28,
  `data-bs-dismiss` ×7, `data-bs-theme` ×1 (theme switcher hook in `base.html`).
- Most-used classes (top 30 in `inventory-summary.md`): `btn` 465, `form-label` 458,
  `col-md-6` 382, `row` 376, `card` 354, `card-body` 353, `mb-4` 325, `text-muted` 255,
  `d-flex` 235, `card-header` 217, `me-2` 206, `badge` 153, `btn-primary` 119.
- Heavy reliance on Bootstrap grid + utilities across all list/form/detail templates.
- Custom `static/css/styles.css` (1068 lines) overrides `--bs-*` variables and adds
  sidebar/topnav/theme styling; `static/css/rtl.css` (350 lines) patches RTL when
  Arabic is active.

## 4. JavaScript stack

| Library | Version | Source | Notes |
|---|---|---|---|
| jQuery | 3.7.1 | code.jquery.com CDN | Loaded after Bootstrap bundle; single instance |
| DataTables | 1.13.6 + Responsive 2.5.0 | CDN, bootstrap5 styling | Also vendored at `static/js/datatables.min.js` / `static/css/datatables.min.css` used by list pages |
| HTMX | 1.9.10 | unpkg CDN | `hx-boost="true"` on `<body>` in `base.html` |
| Alpine.js | 3.13.3 | CDN, deferred | Sidebar/`x-data` state in shell components |
| Chart.js | 4.4.1 | CDN | Dashboards |

- `static/js/main.js` (627 lines): global init, DataTables defaults, theme handling.
- 26 templates contain inline `<script>` blocks (see `inventory.json` →
  `templates.inline_scripts`); language switcher and per-table init are inline in
  templates.
- Inline `style="` attributes appear in a small number of templates (listed in
  `inventory.json`).

## 5. Theming and i18n

- Light/dark via `data-bs-theme` on `<html>`; pre-paint script in `<head>` reads
  `localStorage.theme` (avoids FOUC) — pattern to preserve with Fomantic.
- Languages: French, English, Arabic. `LocaleMiddleware` active; `dir` attribute set
  from `request.LANGUAGE_BIDI`; `rtl.css` loaded conditionally. `{% trans %}` used
  broadly; `locale/` directory present.
- Language switching posts to `set_language` via an inline JS form builder with CSRF.

## 6. Security-relevant frontend findings

- No `|safe` filter usage detected in templates; no `mark_safe` in `apps/` for HTML
  rendering of user content (audit rerun: 0 hits).
- 26 templates with inline `<script>` blocks — CSP Report-Only will flag them.
- All third-party assets currently come from public CDNs (jsdelivr, unpkg,
  datatables.net, code.jquery.com) — self-hosting is required for the target design
  and for CSP enforcement.
- CSRF: standard middleware; forms include `{% csrf_token %}`. Language switcher
  builds a POST form in JS with the CSRF token — acceptable, keep pattern.
- Multi-tenant isolation handled server-side (`TenantContextMiddleware`, app-level
  querysets). Frontend migration must not touch these paths.

## 7. Test baseline (executed, not assumed)

```
DJANGO_SECRET_KEY=ci-only-not-a-production-secret-0123456789abcdef \
  python manage.py test -v 0
→ Ran 390 tests ... OK (skipped=1)   [46.5 s]
python manage.py check
→ System check identified no issues (0 silenced).
```

CI (`ci.yml`) additionally runs `makemigrations --check --dry-run`, pip-audit, flake8
on changed files, and the same suite on PostgreSQL 16.

## 8. High-risk areas for migration

1. **`hx-boost="true"` on `<body>`** — during mixed Bootstrap/Fomantic operation,
   boosted navigation will not swap `<head>` assets. Must be disabled while pages
   straddle both frameworks (see Phase 8 rule).
2. **DataTables bootstrap5 styling adapter** — 10+ list templates initialize
   DataTables inline; adapter compatibility with Fomantic must be proven in the POC.
3. **Alpine + HTMX + Fomantic lifecycle interplay** in sidebar/topnav.
4. **RTL patch file** (`rtl.css`) is Bootstrap-specific; needs a logical-property
   rewrite, not a port.
5. **154 dead Font Awesome references** — will be resolved to the final icon set.
6. **CDN dependencies** — all must be vendored/self-hosted before CSP work.

## 9. Gate statement

Per the migration plan, no mass template conversion begins until the Phase 1 POC and
the FixFlow design system (Phase 2) are approved. The next step is the technical and
visual proof of concept on a dedicated feature branch.

## 10. Addendum — defects discovered during Phase 1/2 execution

- `request.LANGUAGE_BIDI` does not exist on `HttpRequest` in Django 5.2: Arabic pages
  currently render `dir="ltr"` application-wide (legacy `base.html`). Verified live.
- View-test collection defect: `TenantTestCaseMixin` subclasses without a
  `TestCase` base are silently skipped by the test runner; the 390-test baseline
  excludes all such view tests. See `architecture-decisions.md` (D-1).
- Inventory create/update views crash with `TypeError` on GET (form kwargs) — D-2.
- Product/service detail and stock-movement API crash on a non-existent `date`
  field ordering — D-3 (fixed in this branch).
