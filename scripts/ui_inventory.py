#!/usr/bin/env python3
"""FixFlow UI migration inventory scanner (Phase 0).

Scans templates and static assets and produces machine-readable inventories
plus a short human-readable summary:

    python scripts/ui_inventory.py
    # writes docs/ui-migration/inventory.json
    # writes docs/ui-migration/inventory-summary.md

Read-only: it never modifies repository files.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES = BASE_DIR / "templates"
STATIC = BASE_DIR / "static"
OUT_DIR = BASE_DIR / "docs" / "ui-migration"

BOOTSTRAP_CLASS_RE = re.compile(r"""class=["']([^"']*)["']""")
BOOTSTRAP_TOKENS = re.compile(
    r"\b(col|col-\w+|row|row-cols-\w+|container|container-fluid|"
    r"btn|btn-\w+|card|card-\w+|badge|alert|alert-\w+|modal|modal-\w+|"
    r"form-control|form-select|form-label|form-group|form-check|form-switch|"
    r"table|table-\w+|nav|navbar|nav-tabs|nav-pills|breadcrumb|pagination|"
    r"d-\w+|justify-content-\w+|align-items-\w+|align-self-\w+|flex-\w+|"
    r"[msp][xytblbre]?-\d+|g-\d+|gap-\d+|shadow(-\w+)?|fw-\w+|fs-\d+|"
    r"text-\w+|bg-\w+|border-\w+|rounded(-\w+)?|w-\d+|h-\d+|"
    r"offcanvas|dropdown|dropdown-\w+|toast|spinner-\w+|progress|progress-\w+|"
    r"input-group|accordion|carousel|tooltip|popover)\b"
)
ICON_RE = re.compile(r"\b(fas|far|fab|bi)\s+fa-[a-z0-9-]+|bi bi-[a-z0-9-]+")
DATA_BS_RE = re.compile(r"data-bs-[a-z-]+")
INLINE_STYLE_RE = re.compile(r'style="')
INLINE_SCRIPT_RE = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>", re.I)
SAFE_FILTER_RE = re.compile(r"\|\s*safe\b")
EXTENDS_RE = re.compile(r"""{%\s*extends\s+["']([^"']+)["']""")
URL_RE = re.compile(r"https?://[^\s\"'>)]+")
STATIC_REF_RE = re.compile(r"""(?:static\s+['\"]|href=|src=)['\"]?([^'\"\s>]+)""")


def iter_html(root: Path):
    if not root.exists():
        return
    for p in sorted(root.rglob("*.html")):
        yield p


def iter_static():
    for p in sorted(STATIC.rglob("*")):
        if p.suffix in {".css", ".js"} and p.is_file():
            yield p


def scan():
    report: dict = {
        "templates": {
            "count": 0,
            "extends": Counter(),
            "bootstrap_classes": Counter(),
            "class_usage_by_template": {},
            "icons": Counter(),
            "data_bs_attrs": Counter(),
            "inline_styles": {},
            "inline_scripts": {},
            "safe_filter": [],
            "urls": Counter(),
        },
        "static": {"files": {}, "urls": Counter()},
        "generated_by": "scripts/ui_inventory.py (Phase 0 baseline)",
    }

    for path in iter_html(TEMPLATES):
        rel = str(path.relative_to(BASE_DIR))
        report["templates"]["count"] += 1
        text = path.read_text(encoding="utf-8", errors="replace")

        for m in EXTENDS_RE.finditer(text):
            report["templates"]["extends"][m.group(1)] += 1

        classes = Counter()
        for m in BOOTSTRAP_CLASS_RE.finditer(text):
            for token in m.group(1).split():
                if BOOTSTRAP_TOKENS.match(token):
                    classes[token] += 1
        if classes:
            report["templates"]["bootstrap_classes"].update(classes)
            report["templates"]["class_usage_by_template"][rel] = sum(classes.values())

        for m in ICON_RE.finditer(text):
            report["templates"]["icons"][m.group(0).split()[0]] += 1
        for m in DATA_BS_RE.finditer(text):
            report["templates"]["data_bs_attrs"][m.group(0)] += 1

        if INLINE_STYLE_RE.search(text):
            report["templates"]["inline_styles"][rel] = len(
                INLINE_STYLE_RE.findall(text)
            )
        if INLINE_SCRIPT_RE.search(text):
            report["templates"]["inline_scripts"][rel] = len(
                INLINE_SCRIPT_RE.findall(text)
            )
        if SAFE_FILTER_RE.search(text):
            report["templates"]["safe_filter"].append(rel)

        for m in URL_RE.finditer(text):
            url = m.group(0)
            pkg = re.match(r"https?://cdn\.jsdelivr\.net/npm/([^@/]+)", url)
            report["templates"]["urls"][pkg.group(1) if pkg else url.split("/")[2]] += 1

    for path in iter_static():
        rel = str(path.relative_to(BASE_DIR))
        text = path.read_text(encoding="utf-8", errors="replace")
        report["static"]["files"][rel] = len(text.splitlines())
        for m in URL_RE.finditer(text):
            url = m.group(0)
            report["static"]["urls"][url.split("/")[2] if "//" in url else url] += 1

    return report


def summarize(report: dict) -> str:
    t = report["templates"]
    lines = [
        "# FixFlow UI Inventory Summary (auto-generated)",
        "",
        f"Templates scanned: **{t['count']}**",
        "",
        "## Template inheritance",
    ]
    for k, v in t["extends"].most_common():
        lines.append(f"- `{k}`: {v} templates")
    lines += ["", "## Top Bootstrap utility/component classes"]
    for k, v in t["bootstrap_classes"].most_common(30):
        lines.append(f"- `{k}`: {v}")
    lines += ["", "## Icon sets referenced"]
    for k, v in t["icons"].most_common():
        lines.append(f"- `{k} ...`: {v} occurrences")
    lines += ["", "## Bootstrap JS data attributes"]
    for k, v in t["data_bs_attrs"].most_common():
        lines.append(f"- `{k}`: {v}")
    lines += ["", "## Third-party origins (templates)"]
    for k, v in t["urls"].most_common(20):
        lines.append(f"- `{k}`: {v}")
    lines += ["", "## Templates with inline <style>-style attributes (count)"]
    for k, v in sorted(t["inline_styles"].items()):
        lines.append(f"- `{k}`: {v}")
    lines += ["", "## Templates with inline <script> blocks (count)"]
    for k, v in sorted(t["inline_scripts"].items()):
        lines.append(f"- `{k}`: {v}")
    lines += ["", "## Templates using the `|safe` filter"]
    for k in t["safe_filter"]:
        lines.append(f"- `{k}`")
    lines += ["", "## Static assets (line counts)"]
    for k, v in sorted(report["static"]["files"].items()):
        lines.append(f"- `{k}`: {v} lines")
    lines.append("")
    return "\n".join(lines)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = scan()

    def default(o):
        if isinstance(o, Counter):
            return dict(o.most_common())
        raise TypeError

    (OUT_DIR / "inventory.json").write_text(
        json.dumps(report, indent=2, default=default), encoding="utf-8"
    )
    (OUT_DIR / "inventory-summary.md").write_text(summarize(report), encoding="utf-8")
    print(f"Wrote {OUT_DIR/'inventory.json'} and {OUT_DIR/'inventory-summary.md'}")
    print(f"Templates: {report['templates']['count']}")


if __name__ == "__main__":
    main()
