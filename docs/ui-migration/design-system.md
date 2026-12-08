# FixFlow Design System

Version 0.1 (pilot). Tokens live in `static/css/fixflow/tokens.css`; the Fomantic
identity layer is `static/css/fixflow/fixflow.css`. Raw palette values may appear
only in `tokens.css`.

## Brand palette

| Token | Value | Use |
|---|---|---|
| `--ff-navy-950/900/800/700` | `#101D32 / #15243A / #1D304B / #27405F` | Dark shell, sidebar, elevated dark surfaces |
| `--ff-blue-600/500` | `#2677F5 / #438BFF` | Primary action, links, focus |
| `--ff-orange-500` | `#F28A32` | Restrained accent (badges, KPI icon) — never warning/danger semantics |
| `--ff-neutral-50…900` | `#F7F9FC → #172235` | Light surfaces, borders, text |

## Semantic roles (theme-aware)

Both themes define the same role names; components consume only roles:

- Surfaces: `--ff-surface-page|card|muted|hover|shell`
- Text: `--ff-text-primary|secondary|muted|on-shell|on-shell-muted`
- Borders: `--ff-border-subtle|strong`
- Action: `--ff-action-primary(+hover)|action-on-primary|action-accent|focus-ring`
- Status: `--ff-status-success|warning|danger|info|neutral` with matching `-bg`

Dark theme (`:root[data-theme="dark"]`) flips navy surfaces with accessible
foreground pairs; `color-scheme` is set per theme for native widgets.

## Typography

- `Manrope` (self-hosted, variable 400–800) for Latin UI text.
- `Noto Sans Arabic` (self-hosted, 400–700) for Arabic; automatically applied when
  `dir="rtl"`.
- Scale: `--ff-text-xs 12px` (helper), `sm 13px` (dense tables), `md 14px` (body/forms),
  `lg 16px` (section titles), `xl 20px` (page titles), `2xl 24px` (KPI numerals,
  tabular-nums). Michroma is not used.

## Shape, elevation, motion

- Radii: `--ff-radius-sm 6px` (inputs/buttons), `md 10px` (cards), `lg 14px` (modals).
- Borders are the default surface separator; shadows reserved for dropdowns
  (`shadow-3`), modals, and toasts.
- Durations `--ff-duration-fast 120ms` / `base 180ms` with a single easing curve;
  fully disabled under `prefers-reduced-motion`.

## Status pills

`.ff-status.success|warning|danger|info|neutral|accent` — tinted background + colored
text + leading dot (dot omitted in RTL to avoid mirroring noise). Never rely on color
alone: the dot plus text carries state.

## Application shell

- `ff-sidebar` (fixed, navy, sectioned nav, active item `aria-current="page"`,
  orange count badges). Under 992px it becomes an off-canvas drawer with backdrop.
- `ff-topbar` (theme menu, language menu, account menu — Fomantic dropdowns,
  keyboard operable, `aria-haspopup`).
- `ff-breadcrumbs` → `ff-page-header` (title, subtitle, actions) → `ff-content`.
- Django messages render as persistent inline notices (`components/messages.html`);
  transient feedback uses Fomantic toasts.

## Components (templates/fomantic/components/)

`sidebar`, `topnav`, `breadcrumbs`, `messages`, `footer`, `confirm_modal`,
`pagination`, `form_field`, `_product_table` (HTMX partial). Empty states
(`.ff-empty`), skeletons (`.ff-skeleton`), and loading dimming (`.ff-htmx-loading`)
are first-class patterns.

## Accessibility contract

- Visible focus: `:focus-visible` ring on every interactive element.
- Labels: explicit `for`/`id`; required marker `*` plus `aria-hidden` (text explains
  the convention in the form subtitle).
- Errors: `.ff-field-errors` with `role="alert"`; fields get `error` class.
- Icon-only buttons carry `aria-label`.
- Modals: shared confirm modal uses `role="dialog"`, `aria-modal`,
  `aria-labelledby`, focus trapped by Fomantic, Escape closes.
- Charts: canvas carries `role="img"` + `aria-label`; an accessible text fallback
  replaces the canvas when a series is empty.
