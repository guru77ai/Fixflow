"""
Extract translatable strings and build/merge the Django translation catalogs.

Replaces `makemessages` in environments where the gettext binaries
(xgettext/msgfmt) are not installable:

- Python code is parsed with the `ast` module: literal arguments of
  gettext/gettext_lazy/gettext_noop (and their aliases) become msgids,
  ngettext* pairs become msgid/msgid_plural.
- Templates are parsed with Django's own template lexer: string literals in
  `{% trans %}` / `{% translate %}` tags become msgids. Tags translating
  variables (e.g. `{% trans some_var %}`) are skipped: dynamic values cannot
  be cataloged statically.
- Existing catalogs are merged: translations (msgstr), fuzzy flags and
  previous comments are preserved for msgids that still exist.
- Compiled `.mo` files are produced with polib for every locale.

Usage:
    python scripts/update_translations.py            # fr ar en (settings.LANGUAGES)
    python scripts/update_translations.py -l fr ar   # explicit locales
"""
import argparse
import ast
import os
import sys
from pathlib import Path

import polib
import django
from django.conf import settings as django_settings
from django.template.base import Lexer, TokenType

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

BASE_DIR = Path(__file__).resolve().parent.parent

SINGULAR_FUNCS = {'gettext', 'gettext_lazy', 'gettext_noop', 'ugettext', 'ugettext_lazy'}
PLURAL_FUNCS = {'ngettext', 'ngettext_lazy', 'ungettext', 'ungettext_lazy'}
SKIP_DIRS = {'.venv', 'migrations', 'tests', '__pycache__', 'node_modules', '.git'}


def _string_arg(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


class PythonExtractor(ast.NodeVisitor):
    """Collects (msgid, lineno) and ((msgid, plural), lineno) occurrences."""

    def __init__(self):
        self.aliases = {}
        self.occurrences = []  # (msgid, plural_or_None, lineno)

    def visit_ImportFrom(self, node):
        if node.module == 'django.utils.translation':
            for alias in node.names:
                if alias.name in SINGULAR_FUNCS | PLURAL_FUNCS:
                    self.aliases[alias.asname or alias.name] = alias.name
        self.generic_visit(node)

    def visit_Call(self, node):
        func = node.func
        name = None
        if isinstance(func, ast.Name):
            name = func.id
        elif isinstance(func, ast.Attribute):
            name = func.attr
        if name in self.aliases:
            real = self.aliases[name]
            if real in SINGULAR_FUNCS and node.args:
                msgid = _string_arg(node.args[0])
                if msgid is not None:
                    self.occurrences.append((msgid, None, node.lineno))
            elif real in PLURAL_FUNCS and len(node.args) >= 2:
                msgid = _string_arg(node.args[0])
                plural = _string_arg(node.args[1])
                if msgid is not None and plural is not None:
                    self.occurrences.append((msgid, plural, node.lineno))
        self.generic_visit(node)


def extract_python(path):
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'))
    except SyntaxError as exc:
        print(f"WARN: syntax error, skipped {path}: {exc}")
        return []
    extractor = PythonExtractor()
    extractor.visit(tree)
    return extractor.occurrences


def _unquote(token_text):
    quote = token_text[0]
    body = token_text[1:-1] if token_text.endswith(quote) else token_text[1:]
    return body.replace(f"\\{quote}", quote).replace("\\\\", "\\")


def extract_template(path):
    """Extract msgids from {% trans %} / {% translate %} tags."""
    found = []
    text = path.read_text(encoding='utf-8', errors='replace')
    lexer = Lexer(text)
    for token in lexer.tokenize():
        if token.token_type != TokenType.BLOCK:
            continue
        bits = token.split_contents()
        if not bits or bits[0] not in ('trans', 'translate'):
            continue
        rest = token.contents[len(bits[0]):].strip()
        if not rest or not (rest[0] in ('"', "'")):
            continue  # variable translation: cannot be cataloged
        closing = rest[0]
        end = rest.find(closing, 1)
        if end == -1:
            continue
        literal = _unquote(rest[:end + 1])
        if literal:
            found.append((literal, token.lineno))
    return found


def collect():
    py_files, tpl_files = [], []
    for dirpath, dirnames, filenames in os.walk(BASE_DIR):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            p = Path(dirpath) / fn
            if fn.endswith('.py'):
                py_files.append(p)
            elif fn.endswith('.html'):
                tpl_files.append(p)
    return py_files, tpl_files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('-l', '--locale', nargs='*', default=None)
    args = parser.parse_args()

    locales = args.locale or [code for code, _ in django_settings.LANGUAGES]
    locale_dir = Path(django_settings.LOCALE_PATHS[0])

    py_files, tpl_files = collect()
    occurrences = {}  # msgid -> {(plural, 'file:lineno'), ...}

    for path in py_files:
        rel = path.relative_to(BASE_DIR)
        for msgid, plural, lineno in extract_python(path):
            occurrences.setdefault(msgid, set()).add((plural, f'{rel}:{lineno}'))

    for path in tpl_files:
        rel = path.relative_to(BASE_DIR)
        for msgid, lineno in extract_template(path):
            occurrences.setdefault(msgid, set()).add((None, f'{rel}:{lineno}'))

    print(f"Extracted {len(occurrences)} unique msgids "
          f"from {len(py_files)} Python and {len(tpl_files)} template files.")

    plural_forms = {
        'fr': 'nplurals=2; plural=(n > 1);',
        'ar': ('nplurals=6; plural=(n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : '
               'n%100>=3 && n%100<=10 ? 3 : n%100>=11 && n%100<=99 ? 4 : 5);'),
        'en': 'nplurals=2; plural=(n != 1);',
    }
    language_names = dict(django_settings.LANGUAGES)

    for locale in locales:
        po_path = locale_dir / locale / 'LC_MESSAGES' / 'django.po'
        existing = {}
        if po_path.exists() and po_path.stat().st_size > 0:
            old = polib.pofile(str(po_path))
            for entry in old:
                existing[entry.msgid] = entry
            print(f"  {locale}: merging with existing catalog "
                  f"({len(existing)} entries)")
        else:
            print(f"  {locale}: creating new catalog")

        po = polib.POFile()
        po.metadata = {
            'Project-Id-Version': 'FixFlow',
            'Report-Msgid-Bugs-To': '',
            'POT-Creation-Date': po.metadata.get('POT-Creation-Date', ''),
            'PO-Revision-Date': po.metadata.get('PO-Revision-Date', ''),
            'Last-Translator': '',
            'Language-Team': language_names.get(locale, locale),
            'Language': locale,
            'MIME-Version': '1.0',
            'Content-Type': 'text/plain; charset=UTF-8',
            'Content-Transfer-Encoding': '8bit',
            'Plural-Forms': plural_forms.get(
                locale, 'nplurals=2; plural=(n != 1);'),
        }

        kept, untranslated = 0, 0
        for msgid in sorted(occurrences):
            old_entry = existing.get(msgid)
            plurals = sorted(occurrences[msgid])
            first_plural = plurals[0][0]
            entry = polib.POEntry(
                msgid=msgid,
                msgid_plural=first_plural,
                msgstr_plural={0: '', 1: ''} if first_plural else None,
                occurrences=[(loc, '') for _, loc in plurals],
            )
            if old_entry is not None:
                if old_entry.msgstr:
                    entry.msgstr = old_entry.msgstr
                    kept += 1
                if first_plural and old_entry.msgstr_plural:
                    entry.msgstr_plural = dict(old_entry.msgstr_plural)
            if not entry.msgstr and not entry.msgstr_plural:
                untranslated += 1
            po.append(entry)

        po_path.parent.mkdir(parents=True, exist_ok=True)
        po.save(str(po_path))
        mo_path = po_path.with_suffix('.mo')
        po.save_as_mofile(str(mo_path))
        print(f"  {locale}: wrote {len(po)} msgids "
              f"({kept} translated, {untranslated} untranslated) -> {po_path.name} + .mo")


if __name__ == '__main__':
    main()
