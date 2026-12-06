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

- **D-1 — Test collection bug:** classes declared as
  `class X(TenantTestCaseMixin):` do not inherit `unittest.TestCase`, so the
  unittest loader silently skips them. Modules affected include
  `apps/inventory/tests/test_views.py` and `apps/dashboard` (no tests existed
  before this branch). The 390-test "green" baseline never executed any of these
  view tests. Remediation: add `django.test.TestCase` as a base to each affected
  class (pattern already used in `apps/pos/tests/test_services.py`), then
  triage the newly executed tests. Not done in this phase to keep the migration
  diff reviewable; pilot tests are written correctly
  (`TenantTestCaseMixin, TestCase`).
- **D-2 — Product/service create & update views crash (500):** 14 views in
  `apps/inventory/views.py` inject `organization`/`branch` kwargs that their
  ModelForms do not accept (`TypeError`). Fixed for the pilot path via
  `TenantFormKwargsMixin` in `apps/core/forms.py` applied to `ProductForm`; the
  same mixin must be applied to the remaining inventory forms.
- **D-3 — Product detail / service detail / API stock movements crash (500):**
  `StockMovement` querysets ordered by the non-existent `date` field. Fixed by
  ordering on `created_at` (3 call sites).
