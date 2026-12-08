# FixFlow UI Migration Status

| Phase | Status | Evidence |
|---|---|---|
| 0 — Baseline & inventory | **Done** | `phase-0-baseline.md`, `inventory.json`, `inventory-summary.md`, `scripts/ui_inventory.py`; 390-test baseline executed |
| 1 — Technical/design POC | **Done (pilot behind `?ui=fomantic`)** | Fomantic shell + dashboard + product list + product form + HTMX partial; 16 pilot tests; live smoke test on loopback (FR/AR/EN) |
| 2 — Design tokens & foundation | **Done (v0.1)** | `tokens.css` (light/dark), `fixflow.css` identity layer, self-hosted fonts, responsive shell |
| 3 — Reusable components | **Partially** | `form_field`, `pagination`, `messages`, `breadcrumbs`, `confirm_modal`, `_product_table`; remaining components land with their waves |
| 4 — JS/data/security | **Partial** | idempotent init, HTMX lifecycle, `json_script`, chart destroy-on-theme-change; CSP still pending (Report-Only) |
| 5 — Pilot approval | **Done (user approved, all remaining steps authorized)** | dashboard, product list/form, HTMX partial, repair order list, stock adjustment create; QA matrix in `qa-matrix.md` |
| 6 — Migration waves | **Done** | 5 waves, all 148 legacy templates on `fomantic/base.html`; 466-test suite green after every wave; codemod `scripts/migrate_templates.py` for mechanical patterns only |
| 7 — RTL/a11y/responsive hardening | **Done (within environment limits)** | logical-property `ff-*` utilities; AR `dir="rtl"` verified live on 12+ pages × 3 languages; no browser automation available — see limitations in `qa-matrix.md` |
| 8 — Bootstrap removal | **Done** | `base/base.html`, 4 dead shell partials, `styles.css`, `rtl.css`, `main.js` deleted; `PilotTemplateMixin`/`?ui=fomantic` flag removed; zero-Bootstrap scan clean (Bootstrap Icons CDN retained, see ADR-008) |

## Known follow-ups (post-migration)

1. ~~DataTables + Fomantic styling strategy (ADR-004)~~ **Resolved** — framework-neutral
   `jquery.dataTables.min.css` in the Fomantic shell; per-template Bootstrap-`dom` layouts removed.
2. Decide gulp-built `fixflow` Fomantic theme vs. continued override layer (ADR-001).
3. ~~Fix repo-wide test collection defect (D-1)~~ **Done** — 20 modules codemodded,
   suite now 466 tests (all passing); 10 surfaced production bugs fixed (D-1–D-10).
4. ~~Apply `TenantFormKwargsMixin` to remaining inventory forms (D-2)~~ **Done**.
5. ~~Apply the `get_current_language_bidi` RTL fix to the legacy base template (D-4)~~
   **Done** — legacy `base/base.html` deleted in Phase 8; `fomantic/base.html` sets `dir`
   from `{% get_current_language_bidi %}`.
6. Bootstrap Icons CDN retained (ADR-008) — 635 `bi-*` usages; controlled icon migration
   (self-hosted icon font or inline SVG) is the main remaining frontend follow-up.
7. CSP Report-Only rollout pending (ADR-009); no browser automation in the migration
   environment, so violations must be collected from a deployed environment.
8. `hx-boost` intentionally left disabled (ADR-003); re-enable only after a tested
   head-asset strategy across the whole application.
