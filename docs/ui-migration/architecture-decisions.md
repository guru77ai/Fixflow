# FixFlow UI Migration — Architecture Decisions

Status: Phase 1/2 (POC + foundations) implemented on branch `vibe/ui-migration-5b4c50`.

## ADR-001 — Fomantic-UI distribution: prebuilt dist, self-hosted

**Decision:** Vendor the official prebuilt Fomantic-UI 2.9.3 distribution
(`semantic.min.css`, `semantic.min.js`, `themes/default/assets/fonts/*`) under
`static/fomantic/` and load it self-hosted. Pin the version by keeping the vendored
files in-repo.

**Rationale:** The prebuilt dist avoids introducing a Node/gulp build into the Django
pipeline for the pilot, and self-hosting removes CDN dependencies (required for CSP
later and for offline/prod reliability).

**Trade-off / follow-up:** The prebuilt CSS has no CSS custom properties, so the
FixFlow palette cannot be injected at build time. The current FixFlow identity layer
(`static/css/fixflow/fixflow.css`) overrides component styles explicitly. If pilot
approval requires deeper theming (component-level variables, only-used components),
the follow-up is a controlled Fomantic gulp build with a `fixflow` theme, producing a
smaller, token-driven bundle. This is the recommended production hardening step and
does not change template code (same filenames).

## ADR-002 — Pilot rollout via `?ui=fomantic` query parameter

**Decision:** Pilot pages (dashboard, product list, product create/edit) serve the
Fomantic template set only when the request contains `?ui=fomantic`
(`PilotTemplateMixin` in `apps/inventory/views.py`, template selection in
`apps/dashboard/views.py`).

**Rationale:** Guarantees rule "never load Bootstrap and Fomantic CSS on the same
page" — the two frameworks never mix on a rendered page — while keeping every
existing page and workflow untouched and reversible. The flag also enables automated
side-by-side regression tests (asserting which framework each template loads).

**Removal:** Delete `PilotTemplateMixin` and the query-param branches when the last
template migrates (Phase 8).

## ADR-003 — `hx-boost` disabled on the pilot shell

**Decision:** The Fomantic base template does not set `hx-boost`. HTMX is used for
targeted partial updates (e.g. `inventory:product_table_partial`).

**Rationale:** Boosted navigation swaps only `<body>`; a mixed-framework application
would load Bootstrap pages through a Fomantic shell (or vice versa) without the
matching head assets. Per the migration plan, boost stays off until all pages share
one asset foundation.

## ADR-004 — DataTables deferred

**Decision:** The pilot list page uses a server-rendered Fomantic table with an HTMX
partial for search/filter/pagination instead of DataTables. DataTables (jQuery,
1.13.6, bootstrap5 styling) remains untouched on all non-pilot pages.

**Rationale:** The DataTables bootstrap5 styling adapter cannot be "renamed" to
Fomantic; an adapter/POC for `dataTables.semanticUI` needs its own validation pass.
Deferring avoids blocking the shell/design prototype. Decision on the adapter vs. a
custom integration is explicitly deferred to the pilot-approval gate.

**Consequence:** The pilot table loses client-side sorting for now; server-side
filtering covers the workflow.

## ADR-005 — jQuery remains the single DOM/component runtime

**Decision:** Keep one jQuery 3.7.1 instance; Fomantic initializes through it;
`static/js/fixflow/fixflow.js` provides idempotent initialization
(`FixFlow.init()`), theme persistence, HTMX lifecycle handling, and a shared
confirmation modal. Alpine.js remains deferred and shell-only.

**Lifecycle contract:** All Fomantic components initialize through
`FixFlow.init(root)`, guard on the component's module data (e.g.
`$el.data('module-dropdown')`) so re-initialization is a no-op, and HTMX
`afterSwap`/`afterSettle` events re-run init on the inserted fragment. Charts are
tracked in `FixFlow.charts.instances` and destroyed on theme change / re-render.

## ADR-006 — Data transfer to JavaScript via `json_script`

**Decision:** Dashboard chart data is embedded with Django's `json_script` filter
(`ff-sales-data`, `ff-repairs-data`) and parsed client-side. No template-embedded
JS object literals.

## ADR-007 — RTL correctness

**Decision:** `dir` is derived from `{% get_current_language_bidi %}`. CSS uses
logical properties (`inset-inline`, `margin-inline`, `border-block-end`, …) in the
shell/theme layer.

**Defect found:** The legacy `templates/base/base.html` computes `dir` from
`request.LANGUAGE_BIDI`, an attribute that does not exist on `HttpRequest` in
Django 5.2 — Arabic pages currently render `dir="ltr"` application-wide. The pilot
fixes this in `fomantic/base.html`; the same one-line fix must be applied to the
legacy base template in the wave that migrates it.

## Found defects (pre-existing, discovered by the pilot)

These are production bugs uncovered because view tests never ran (see D-1):

- **D-1 — Test collection bug (FIXED):** classes declared as
  `class X(TenantTestCaseMixin):` do not inherit `unittest.TestCase`, so the
  unittest loader silently skips them. 20 test modules were affected
  (`apps/inventory`, `apps/pos`, `apps/crm`, `apps/repair`, `apps/suppliers`,
  `apps/hr`, `apps/financial`, `apps/accounting`, `apps/documents`,
  `apps/backups`, `apps/core`). The 390-test "green" baseline never executed any
  of these view tests. Fixed by a mechanical codemod adding `TestCase` as a base
  plus import where missing; the suite grew from 406 to 448 collected tests. The
  newly executed tests surfaced six real production bugs (see D-2, D-3, D-5,
  D-6, D-7, D-8); all fixed and the full 448-test suite now passes.
- **D-2 — Product/service create & update views crash (500) (FIXED):** 14 views
  in `apps/inventory/views.py` inject `organization`/`branch` kwargs that their
  ModelForms do not accept (`TypeError`). Fixed via `TenantFormKwargsMixin` in
  `apps/core/forms.py`, now applied to all affected inventory forms
  (`ProductForm`, `WarehouseForm`, `ProductCategoryForm`, `ProductBrandForm`,
  `ServiceForm`, `ServiceCategoryForm`).
- **D-3 — Product detail / service detail / API stock movements crash (500) (FIXED):**
  `StockMovement` querysets ordered by the non-existent `date` field. Fixed by
  ordering on `created_at` (3 call sites).
- **D-5 — Supplier create view crash (500) (FIXED):** `supplier_form.html` used
  the `as_crispy_field` filter, but `django-crispy-forms` was never an installed
  dependency — any render of the form 500'd with `TemplateSyntaxError`. Fixed by
  a `templates/components/form_field.html` partial that replaces the filter and
  is now used by all 10 previously-crispy templates (suppliers, 4 repair forms,
  POS sale form, product/warehouse/organization/user forms).
- **D-6 — Supplier category list crash (500) (FIXED):**
  `SupplierCategoryListView.get_queryset` filtered on an `organization` field
  that the model does not have (`FieldError`); it is a global taxonomy. Fixed by
  ordering on `code` without tenant filtering.
- **D-7 — POS sale detail crash (500) (FIXED):** `SaleDetailView.get_context_data`
  accessed the reverse one-to-one `sale.receipt`, which raises
  `RelatedObjectDoesNotExist` for any sale without a receipt record (receipts
  are created separately). Fixed with `getattr(sale, 'receipt', None)`.
- **D-8 — Warehouse create crash (500) (FIXED):** same `organization` kwarg
  defect class as D-2 on `WarehouseForm`; fixed by the same mixin.
- **D-9 — Legacy repair-order filter dropdowns always empty (FIXED):**
  `templates/repair/repairorder_list.html` iterated `status_choices` /
  `priority_choices` context variables that the view never provided, so the
  status and priority filters rendered with no options. Fixed by iterating the
  `statuses` / `priorities` querysets the view already supplies.
- **D-10 — Stock adjustment creation never implemented (FIXED):** the create
  view, form, and URL existed only as commented-out stubs; adjustments could
  not be recorded from the UI. Implemented `StockAdjustmentForm` +
  `StockAdjustmentItemForm`, a transactional `StockAdjustmentCreateView` that
  records the header/item, updates product stock, and writes a
  `StockMovement` audit record, plus the `stock-adjustments/create/` route
  (pilot template behind `?ui=fomantic`, legacy-shell default template).

## ADR-008 — Bootstrap Icons CDN retained; separate icon migration planned

**Status:** Accepted (temporary).

635 `bi-*` icon usages across 148+ templates (148 pre-existing `fas fa-*`
usages referenced a Font Awesome font that was never loaded — broken on
`main` too — and were converted to Bootstrap Icons in Phase 8) make a
further icon migration
high-risk and low-value. Bootstrap Icons is CSS-only (no JS, no `data-bs-*`
coupling), so it does not violate the "no Bootstrap JS / no mixed framework
CSS" rule. It is the only remaining CDN reference to the Bootstrap ecosystem.
The Bootstrap CSS/JS CDN references, the legacy `base/base.html` shell, the
dead `components/{sidebar,topnav,footer,breadcrumbs}.html` partials, and the
`static/css/styles.css` / `static/css/rtl.css` / `static/js/main.js` legacy
assets were all deleted in Phase 8. A follow-up should self-host the icon
font (or move to inline SVG) and drop the CDN.

## ADR-009 — Codemod-assisted wave migration with `data-ff-*` behavior adapters

**Status:** Accepted and executed (Phases 6–8).

- `scripts/migrate_templates.py` performs token-level class mapping
  (buttons/cards/grid/forms/tables/badges/alerts/modals/tabs/pagination/spacing),
  rewrites `data-bs-*` attributes to `data-ff-*`, and swaps `extends` to
  `fomantic/base.html`. It was only used for safe mechanical patterns; complex
  layouts (pilot screens, charts, DataTables configs, inline scripts) were
  reviewed by hand. The old `base/base.html` shell was reverted out of the
  codemod and deleted whole in Phase 8.
- Legacy `data-bs-toggle="dropdown|modal|tab"` and `data-bs-dismiss` markup is
  served by idempotent adapters in `static/js/fixflow/fixflow.js`
  (`FIXFLOW.bindLegacyBehaviors`), which drives Fomantic modal/dropdown
  components and `ff-tabs` panes. No Bootstrap JavaScript is loaded anywhere.

## ADR-010 — `hx-boost` remains disabled after the migration

**Status:** Accepted.

All pages now share one asset foundation (`fomantic/base.html`), which removes
the original mixed-head risk. However, the project relies on per-page
`extra_js` blocks (DataTables, Chart.js, page scripts) that are not
re-executed reliably by boosted navigation without a head-management strategy.
Re-enable `hx-boost` only after implementing per-page asset diffing and testing
navigation across DataTables/chart pages.
