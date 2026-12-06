# QA Matrix — pilot evidence

Executed: full suite `python manage.py test` → **Ran 406 tests, OK (skipped=1)**
(390 baseline + 16 pilot). `manage.py check` clean; `makemigrations --check` clean;
flake8 clean on changed files (max-line-length=100, E203/W503 ignored).

## Automated pilot tests (16)

- Dashboard pilot renders Fomantic shell, no Bootstrap, `json_script` chart payload,
  default page unchanged, login required (5).
- Product list pilot renders shell; default page unchanged; HTMX partial: auth,
  renders rows, search filter, category filter, tenant scoping (other-org data
  excluded), empty state (8).
- Product create form: renders with CSRF; validation errors shown (`ff-error-text`);
  successful create persists product (3).

## Manual smoke (loopback dev server, authenticated)

| Check | Result |
|---|---|
| `/fr/?ui=fomantic` dashboard | 200, tokens+Fomantic loaded, no Bootstrap |
| `/fr/inventory/products/?ui=fomantic` | 200 |
| `/fr/inventory/products/create/?ui=fomantic` | 200 |
| `/fr/inventory/products/table-partial/` | 200, fragment only (826 B, no shell) |
| `/ar/?ui=fomantic` | 200, `dir="rtl"` |
| `/en/?ui=fomantic`, `/fr/?ui=fomantic` | 200, `dir="ltr"` |
| Static assets (`semantic.min.css/js`, tokens, fixflow.css/js, dashboard-charts.js, Lato/Manrope/Noto woff2, logo) | all 200 with correct MIME |
| `collectstatic` + font URL resolution from collected CSS | OK |

## Light/dark themes

- Theme switch via topbar menu; persistence `localStorage['fixflow-theme']`
  (`light|dark|system`); pre-paint script prevents FOUC; dark tested by token review
  and smoke check of `data-theme` attribute swap.

## Not yet executed (pending, not claimed)

- Browser console error capture and pixel screenshots (no browser automation in
  environment; recommend Playwright-based setup for the wave gates).
- Screen-reader pass; full WCAG 2.2 AA audit.
- DataTables integration tests (deferred, ADR-004).
- CSP Report-Only deployment (Phase 4/8).
