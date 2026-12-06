# FixFlow UI Migration Status

| Phase | Status | Evidence |
|---|---|---|
| 0 — Baseline & inventory | **Done** | `phase-0-baseline.md`, `inventory.json`, `inventory-summary.md`, `scripts/ui_inventory.py`; 390-test baseline executed |
| 1 — Technical/design POC | **Done (pilot behind `?ui=fomantic`)** | Fomantic shell + dashboard + product list + product form + HTMX partial; 16 pilot tests; live smoke test on loopback (FR/AR/EN) |
| 2 — Design tokens & foundation | **Done (v0.1)** | `tokens.css` (light/dark), `fixflow.css` identity layer, self-hosted fonts, responsive shell |
| 3 — Reusable components | **Partially** | `form_field`, `pagination`, `messages`, `breadcrumbs`, `confirm_modal`, `_product_table`; remaining components land with their waves |
| 4 — JS/data/security | **Partial** | idempotent init, HTMX lifecycle, `json_script`, chart destroy-on-theme-change; CSP still pending (Report-Only) |
| 5 — Pilot approval | **Awaiting design review** | dashboard, product list/form, HTMX partial, repair order list, stock adjustment create; QA matrix in `qa-matrix.md` |
| 6 — Migration waves | Not started | — |
| 7 — RTL/a11y/responsive hardening | Partial | RTL verified on pilot; full matrix pending |
| 8 — Bootstrap removal | Not started | — |

## Known follow-ups (blocking broad migration)

1. DataTables + Fomantic styling strategy (ADR-004).
2. Decide gulp-built `fixflow` Fomantic theme vs. continued override layer (ADR-001).
3. ~~Fix repo-wide test collection defect (D-1)~~ **Done** — 20 modules codemodded,
   suite now 448 tests (all passing); 6 surfaced production bugs fixed.
4. ~~Apply `TenantFormKwargsMixin` to remaining inventory forms (D-2)~~ **Done**.
5. Apply the `get_current_language_bidi` RTL fix to the legacy base template (D-4).
