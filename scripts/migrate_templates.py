#!/usr/bin/env python3
"""
Phase 6 template codemod: mechanically convert legacy Bootstrap-class
templates to the Fomantic-UI + FixFlow design system.

Applies only safe, mechanical patterns:
- {% extends "base/base.html" %} -> {% extends "fomantic/base.html" %}
- Class-token mappings (buttons, cards, grid, forms, tables, badges,
  spacing, text, modals, tabs, dropdowns, pagination, alerts).
- data-bs-* plugin attributes -> data-ff-* attributes handled by
  static/js/fixflow/fixflow.js adapters.
- Forms get the Fomantic "ui form" class so inputs/labels are themed.

Structural review still happens per wave; this tool never reorders or
rewrites markup beyond class/attribute tokens.
"""
import re
import sys
import pathlib

VARIANTS = {
    'btn-primary': ['primary'],
    'btn-secondary': ['basic'],
    'btn-outline-primary': ['basic'],
    'btn-outline-secondary': ['basic'],
    'btn-success': ['positive'],
    'btn-outline-success': ['positive', 'basic'],
    'btn-danger': ['negative'],
    'btn-outline-danger': ['negative', 'basic'],
    'btn-warning': ['basic'],
    'btn-outline-warning': ['basic'],
    'btn-info': ['basic'],
    'btn-outline-info': ['basic'],
    'btn-light': ['basic'],
    'btn-dark': ['basic'],
    'btn-link': ['basic'],
    'btn-sm': ['tiny'],
    'btn-lg': ['large'],
    'btn-block': ['fluid'],
}

SINGLETON = {
    # buttons
    'btn-icon': '',
    'btn-close': 'ff-close',
    'btn-group': 'ff-btn-group',
    'btn-toolbar': 'ff-btn-group',
    # cards
    'card': 'ui segment',           # handled contextually below
    'card-body': '',
    'card-header': 'ff-seg-head',
    'card-title': 'ff-seg-title',
    'card-tools': 'ff-seg-tools',
    'card-footer': 'ff-seg-foot',
    'card-text': 'ff-muted',
    'stat-card': 'ff-kpi',
    'stat-icon': 'ff-kpi-icon',
    'stat-label': 'ff-kpi-label',
    'stat-value': 'ff-kpi-value',
    # grid
    'row': 'ff-row',
    'container-fluid': 'ff-container',
    'container': 'ff-container',
    'g-3': '', 'g-2': '', 'g-4': '', 'gy-3': '', 'gx-3': '',
    'row-cols-1': '', 'row-cols-md-2': '', 'row-cols-md-3': '', 'row-cols-md-4': '',
    # forms
    'form-control': '', 'form-control-sm': '', 'form-control-lg': '',
    'form-select': '', 'form-select-sm': '', 'form-select-lg': '',
    'form-label': '',
    'form-group': 'field',
    'form-text': 'ff-help',
    'form-check': 'ff-check',
    'form-check-input': '',
    'form-check-label': '',
    'form-switch': 'ff-check',
    'input-group': 'ff-input-group',
    'input-group-text': 'ff-input-addon',
    # tables
    'table': 'ui table',
    'table-hover': '', 'table-striped': '', 'table-bordered': '',
    'table-borderless': '', 'table-light': '', 'table-sm': 'compact',
    'table-responsive': 'ff-table-wrap',
    'thead-light': '', 'thead-dark': '',
    # badges -> status pills
    'badge': 'ff-status',
    'bg-success': 'success', 'bg-danger': 'danger', 'bg-warning': 'warning',
    'bg-info': 'info', 'bg-primary': 'info', 'bg-secondary': 'neutral',
    'bg-light': 'neutral', 'bg-dark': 'neutral',
    'text-bg-success': 'success', 'text-bg-danger': 'danger',
    'text-bg-warning': 'warning', 'text-bg-info': 'info',
    'text-bg-primary': 'info', 'text-bg-secondary': 'neutral',
    'rounded-pill': '',
    # text / weight
    'text-muted': 'ff-muted',
    'text-danger': 'ff-text-danger',
    'text-success': 'ff-text-success',
    'text-warning': 'ff-text-warning',
    'text-info': 'ff-text-info',
    'text-primary': 'ff-text-info',
    'text-secondary': 'ff-muted',
    'text-dark': 'ff-text-primary',
    'text-white': 'ff-text-inverse',
    'text-center': 'ff-text-center',
    'text-end': 'ff-text-end',
    'text-start': '',
    'fw-bold': 'ff-bold',
    'fw-semibold': 'ff-semibold',
    'fw-normal': '',
    'fst-italic': '',
    'small': 'ff-small',
    'lead': '',
    # display / flex
    'd-flex': 'ff-flex',
    'd-block': 'ff-block',
    'd-inline': 'ff-inline-block',
    'd-inline-block': 'ff-inline-block',
    'd-grid': 'ff-d-grid',
    'd-none': 'ff-hidden',
    'd-sm-none': 'ff-hidden',
    'd-md-none': 'ff-hidden',
    'd-md-block': 'ff-block',
    'd-md-flex': 'ff-flex',
    'd-lg-flex': 'ff-flex',
    'd-print-none': '',
    'align-items-center': 'ff-items-center',
    'align-items-end': 'ff-items-end',
    'align-items-start': 'ff-items-start',
    'justify-content-between': 'ff-between',
    'justify-content-center': 'ff-justify-center',
    'justify-content-end': 'ff-justify-end',
    'flex-column': 'ff-col-dir',
    'flex-row': '',
    'flex-wrap': 'ff-wrap',
    'flex-grow-1': 'ff-grow',
    # spacing handled generically below
    # surfaces / borders / shadow
    'bg-white': 'ff-surface',
    'bg-transparent': '',
    'border': 'ff-border',
    'border-0': '',
    'border-start': 'ff-border',
    'border-end': 'ff-border',
    'border-top': 'ff-border',
    'border-bottom': 'ff-border',
    'border-danger': 'ff-border',
    'rounded': 'ff-rounded',
    'rounded-circle': 'ff-rounded-circle',
    'rounded-3': 'ff-rounded',
    'rounded-top': 'ff-rounded',
    'shadow': 'ff-shadow',
    'shadow-sm': 'ff-shadow-sm',
    'shadow-none': '',
    # sizing
    'w-100': 'ff-w-full',
    'w-auto': 'ff-w-auto',
    'h-100': 'ff-h-full',
    'h-auto': 'ff-h-auto',
    'mw-100': '',
    'vh-100': '',
    # position / overflow / float
    'position-relative': 'ff-pos-relative',
    'position-absolute': 'ff-pos-absolute',
    'position-static': '',
    'position-sticky': 'ff-pos-relative',
    'sticky-top': 'ff-pos-relative',
    'float-end': 'ff-float-end',
    'float-start': '',
    'overflow-auto': 'ff-overflow-auto',
    'overflow-hidden': '',
    'opacity-50': '', 'opacity-75': '',
    'fixed-top': 'ff-pos-absolute',
    # states
    'disabled': 'disabled',
    'collapsed': '',
    # tabs
    'nav': 'ff-tabs',
    'nav-tabs': '',
    'nav-item': '',
    'nav-link': 'ff-tab-link',
    'tab-pane': 'ff-tab-pane',
    'fade': '',
    'show': '',
    # modals (Fomantic structure)
    'modal': 'ui modal',
    'modal-dialog': '',
    'modal-lg': '',
    'modal-sm': '',
    'modal-xl': '',
    'modal-dialog-centered': '',
    'modal-content': '',
    'modal-header': 'header',
    'modal-title': '',
    'modal-body': 'content',
    'modal-footer': 'actions',
    'modal-open': '',
    'modal-backdrop': '',
    # dropdowns
    'dropdown-menu': 'ff-menu',
    'dropdown-menu-end': 'ff-menu',
    'dropdown-item': 'ff-menu-item',
    'dropdown-divider': 'ff-menu-divider',
    'dropdown-toggle': '',
    'dropdown-menu-show': 'ff-menu ff-open',
    # alerts -> messages
    'alert': 'ui message',
    'alert-danger': 'negative',
    'alert-warning': 'warning',
    'alert-info': 'info',
    'alert-success': 'positive',
    'alert-primary': 'info',
    'alert-secondary': 'neutral',
    'alert-dismissible': '',
    'alert-dismissible-fade': '',
    # spinners
    'spinner-border': 'ui active spinner',
    'spinner-border-sm': 'tiny',
    'spinner-grow': 'ui active spinner',
    'spinner-grow-sm': 'tiny',
    # pagination
    'pagination': 'ff-pag',
    'pagination-sm': 'ff-pag',
    'page-item': 'ff-pag-item',
    'page-link': 'ff-pag-link',
    # misc
    'visually-hidden-focusable': 'visually-hidden',
    'img-fluid': 'ff-fluid-img',
    'img-thumbnail': 'ff-fluid-img',
    # residual legacy tokens (post-wave scan)
    'bg-opacity-10': '', 'bg-opacity-25': '', 'bg-opacity-50': '', 'bg-opacity-75': '',
    'btn-group-sm': '', 'btn-group-lg': '',
    'flex-shrink-0': 'ff-shrink-0', 'flex-grow-0': '',
    'text-decoration-none': 'ff-no-underline',
    'text-decoration-underline': '',
    'd-inline-flex': 'ff-inline-flex',
    'fs-1': 'ff-fs-xl', 'fs-2': 'ff-fs-lg', 'fs-3': 'ff-fs-md',
    'fs-4': 'ff-fs-base', 'fs-5': 'ff-fs-sm', 'fs-6': 'ff-fs-xs',
    'card-header-tabs': '',
    'dropdown-menu-start': 'ff-menu',
    'breadcrumb': 'ff-crumbs',
    'breadcrumb-item': 'ff-crumbs-item',
    'text-md-start': 'ff-text-start', 'text-md-end': 'ff-text-end',
    'text-sm-start': 'ff-text-start', 'text-sm-end': 'ff-text-end',
    'dropdown': 'ff-dd',
    'nav-pills': '', 'nav-fill': '',
    'progress': 'ff-progress', 'progress-bar': 'ff-progress-bar',
}

SPACING = re.compile(r'^(m|mt|mb|ms|me|mx|my|p|pt|pb|ps|pe|px|py)-([0-5])$')
COL = re.compile(r'^col(?:-(?:sm|md|lg|xl|xxl))?(?:-([1-9][0-2]?))?$')


def convert_class(value, is_form=False):
    tokens = value.split()
    out = []

    if 'btn' in tokens and 'btn' != tokens[0]:
        pass
    if 'btn' in tokens:
        variants = []
        seen = set()
        for t in tokens:
            if t == 'btn':
                continue
            if t in VARIANTS:
                for v in VARIANTS[t]:
                    if v not in seen:
                        seen.add(v)
                        variants.append(v)
            elif t in ('btn-icon', 'btn-close', 'btn-group', 'btn-toolbar'):
                out.append(SINGLETON[t])
            # unknown btn-* -> drop
        parts = ['ui'] + variants + ['button']
        return ' '.join(parts + [o for o in out if o])

    if 'card' in tokens:
        mapped = [SINGLETON[t] for t in tokens if t in SINGLETON and t != 'card']
        extras = [t for t in tokens if t != 'card' and t not in SINGLETON]
        rest = convert_class(' '.join(extras)) if extras else ''
        return ' '.join(['ui segment'] + mapped + rest.split())

    if 'modal' in tokens and 'ui' not in tokens:
        rest = []
        for t in tokens:
            if t == 'modal':
                continue
            if t in SINGLETON and SINGLETON[t]:
                rest.append(SINGLETON[t])
        return ' '.join(['ui modal'] + rest)

    if 'ui' in tokens and 'modal' in tokens:
        rest = []
        for t in tokens:
            if t in ('modal', 'ui'):
                continue
            if t in SINGLETON and SINGLETON[t]:
                rest.append(SINGLETON[t])
            elif t in ('fade', 'show', 'modal-dialog', 'modal-content'):
                continue
            else:
                rest.append(t)
        return ' '.join(['ui modal'] + rest)

    new_tokens = []
    for t in tokens:
        if t in SINGLETON:
            mapped = SINGLETON[t]
            if mapped:
                new_tokens.extend(mapped.split())
            continue
        m = SPACING.match(t)
        if m:
            new_tokens.append(f'ff-{m.group(1)}-{m.group(2)}')
            continue
        m = COL.match(t)
        if m:
            new_tokens.append(f'ff-col-{m.group(1) or 12}')
            continue
        if t in ('gap-1', 'gap-2', 'gap-3', 'gap-4'):
            new_tokens.append('ff-' + t)
            continue
        if t in ('gap-0', 'gap-5', 'g-0', 'g-1', 'g-5'):
            continue
        if t in ('mx-auto', 'my-auto', 'mt-auto', 'mb-auto', 'me-auto', 'ms-auto'):
            new_tokens.append('ff-' + t)
            continue
        new_tokens.append(t)

    seen = set()
    deduped = []
    for t in new_tokens:
        if t not in seen:
            seen.add(t)
            deduped.append(t)
    result = ' '.join(deduped)
    if is_form and 'ui form' not in result and 'ff-filter' not in result:
        result = 'ui form ' + result
    return result


CLASS_RE = re.compile(r'class="([^"]*)"')
FORM_TAG_RE = re.compile(r'<form\b([^>]*)>')


def convert_html(text):
    text = re.sub(
        r"""{% extends ['"]base/base\.html['"] %}""",
        "{% extends 'fomantic/base.html' %}",
        text,
    )

    # data-bs-* plugin attributes -> data-ff-* adapters
    text = text.replace('data-bs-toggle="dropdown"', 'data-ff="dropdown"')
    text = text.replace('data-bs-toggle="modal"', 'data-ff="modal"')
    text = text.replace('data-bs-toggle="tab"', 'data-ff="tab"')
    text = re.sub(r'\s*data-bs-toggle="tooltip"', '', text)
    text = text.replace('data-bs-target=', 'data-ff-target=')
    text = text.replace('data-bs-dismiss="modal"', 'data-ff-dismiss="modal"')
    text = text.replace('data-bs-dismiss="alert"', 'data-ff-dismiss="alert"')
    text = re.sub(r'\s*data-bs-[a-z]+="[^"]*"', '', text)

    # class token conversion
    def class_sub(match):
        value = convert_class(match.group(1))
        if value:
            return f'class="{value}"'
        return ''

    text = CLASS_RE.sub(class_sub, text)

    # ensure <form> tags carry the Fomantic form class
    def form_sub(match):
        attrs = match.group(1)
        if 'ui form' in attrs or 'ff-filter' in attrs:
            return match.group(0)
        if 'class="' in attrs:
            attrs = re.sub(r'class="', 'class="ui form ', attrs, count=1)
            return f'<form{attrs}>'
        return f'<form class="ui form"{attrs}>'

    text = FORM_TAG_RE.sub(form_sub, text)

    return text


def main():
    roots = sys.argv[1:] or ['templates']
    base = pathlib.Path(__file__).resolve().parent.parent
    changed = 0
    for root in roots:
        for path in sorted((base / root).rglob('*.html')):
            rel = path.relative_to(base)
            if 'fomantic' in rel.parts:
                continue
            original = path.read_text()
            converted = convert_html(original)
            if converted != original:
                path.write_text(converted)
                changed += 1
                print(f'converted: {rel}')
    print(f'{changed} template(s) updated')


if __name__ == '__main__':
    main()
