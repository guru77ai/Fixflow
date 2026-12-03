"""
Phase 7 release-gate tests: URL and template coverage.

These tests prove that:
1. Every named, argument-less route in the URLconf can be reversed.
2. An anonymous GET on every argument-less route never returns a 5xx
   (server errors must be explicit failures with known causes, never
   undiscovered crashes).
3. Every statically-written ``{% url 'name' %}`` reference in templates and
   every literal ``reverse('name')``/``reverse_lazy('name')`` in Python code
   refers to a name that actually exists in the URLconf.
"""
import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import get_resolver, reverse


def _iter_routes(resolver, namespace=''):
    for pattern in resolver.url_patterns:
        if hasattr(pattern, 'url_patterns'):
            ns = namespace
            if pattern.namespace:
                ns = f'{namespace}:{pattern.namespace}' if namespace else pattern.namespace
            yield from _iter_routes(pattern, ns)
        else:
            full_name = None
            if pattern.name:
                full_name = f'{namespace}:{pattern.name}' if namespace else pattern.name
            has_args = pattern.pattern.regex.groups > 0
            yield full_name, has_args


def _all_url_names(resolver, namespace=''):
    names = set()
    for pattern in resolver.url_patterns:
        if hasattr(pattern, 'url_patterns'):
            ns = namespace
            if pattern.namespace:
                ns = f'{namespace}:{pattern.namespace}' if namespace else pattern.namespace
            names |= _all_url_names(pattern, ns)
        elif pattern.name:
            names.add(f'{namespace}:{pattern.name}' if namespace else pattern.name)
    return names


def _template_dirs():
    dirs = [Path(settings.BASE_DIR) / 'templates']
    for app_config in settings.INSTALLED_APPS:
        candidate = Path(settings.BASE_DIR) / app_config.replace('.', '/') / 'templates'
        if candidate.is_dir():
            dirs.append(candidate)
    return [d for d in dirs if d.is_dir()]


class UrlResolutionTests(TestCase):
    def test_every_argument_less_named_route_reverses(self):
        failures = []
        for full_name, has_args in _iter_routes(get_resolver()):
            if full_name is None or has_args:
                continue
            try:
                reverse(full_name)
            except Exception as exc:
                failures.append(f'{full_name}: {exc}')
        self.assertEqual(failures, [])

    def test_argument_less_routes_never_return_server_error(self):
        server_errors = []
        for full_name, has_args in _iter_routes(get_resolver()):
            if full_name is None or has_args:
                continue
            try:
                response = self.client.get(reverse(full_name))
            except Exception as exc:
                server_errors.append(f'{full_name}: raised {type(exc).__name__}: {exc}')
                continue
            if response.status_code >= 500:
                server_errors.append(f'{full_name}: HTTP {response.status_code}')
        self.assertEqual(server_errors, [])


class StaticUrlReferenceTests(TestCase):
    URL_TAG_RE = re.compile(r"""\{%\s*url\s+['"]([\w:.-]+)['"]""")
    REVERSE_RE = re.compile(
        r"""(?:reverse|reverse_lazy)\(\s*['"]([\w:.-]+)['"]"""
    )

    def test_all_template_url_tags_reference_existing_names(self):
        known = _all_url_names(get_resolver())
        missing = []
        for directory in _template_dirs():
            for path in directory.rglob('*.html'):
                content = path.read_text(encoding='utf-8', errors='ignore')
                for match in self.URL_TAG_RE.findall(content):
                    if match not in known:
                        missing.append(f'{path.relative_to(settings.BASE_DIR)}: {match}')
        self.assertEqual(missing, [])

    def test_all_literal_reverse_calls_reference_existing_names(self):
        known = _all_url_names(get_resolver())
        missing = []
        for directory in (Path(settings.BASE_DIR) / 'apps', Path(settings.BASE_DIR) / 'config'):
            for path in directory.rglob('*.py'):
                if 'migrations' in path.parts or 'tests' in path.parts:
                    continue
                content = path.read_text(encoding='utf-8', errors='ignore')
                for match in self.REVERSE_RE.findall(content):
                    if match not in known:
                        missing.append(f'{path.relative_to(settings.BASE_DIR)}: {match}')
        self.assertEqual(missing, [])
