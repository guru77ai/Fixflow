# FixFlow — Production Deployment Guide

This document describes how to deploy FixFlow (Django 5.2, DRF, PostgreSQL,
Redis) in production, all required environment variables, and the operational
backup/restore drill.

## 1. Requirements

| Component    | Requirement                                             |
|--------------|---------------------------------------------------------|
| Python       | 3.12                                                    |
| Database     | PostgreSQL 14+ (default engine; do not use SQLite)      |
| Cache        | Redis 6+ (required — rate limiting and lockout are shared-cache) |
| App server   | gunicorn (pinned in `requirements.txt`)                 |
| Reverse proxy| nginx or equivalent, TLS termination, `X-Forwarded-*`   |
| Static files | `collectstatic` target served by the reverse proxy      |
| Media        | Private storage; user uploads must not be publicly served |
| Email        | SMTP host for password reset / notifications            |

Install runtime dependencies only:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Development tooling (`requirements-dev.txt`) must not be installed on
production hosts.

## 2. Environment variables

Production settings are selected explicitly: `DJANGO_ENV=production` and
`--settings=config.settings.production`. The settings module **fails closed**
(startup raises `ValueError`) when a required variable is missing.

### Required

| Variable                | Purpose |
|-------------------------|---------|
| `DJANGO_ENV`            | Set to `production`. Selects fail-closed settings. |
| `DJANGO_SECRET_KEY`     | Django secret. Generate: `head -c64 /dev/urandom | base64 | head -c64`. Rotate per incident procedure. |
| `DJANGO_JWT_SIGNING_KEY`| Dedicated JWT signing key, **separate** from `DJANGO_SECRET_KEY`. Rotating it invalidates all issued tokens. |
| `DATABASE_PASSWORD`     | PostgreSQL password. Startup fails without it. |
| `DJANGO_ALLOWED_HOSTS`  | Comma-separated hostnames, e.g. `app.example.com`. |
| `CORS_ALLOWED_ORIGINS`  | Comma-separated scheme+origin list, e.g. `https://app.example.com`. Empty entries are filtered; do not use wildcards. |
| `REDIS_URL`             | e.g. `redis://127.0.0.1:6379/0`. Rate limiting and account lockout require a shared cache across workers; startup fails without it. |

### Optional / recommended

| Variable                | Default               | Purpose |
|-------------------------|-----------------------|---------|
| `DATABASE_ENGINE`       | `django.db.backends.postgresql` | Leave default for PostgreSQL. |
| `DATABASE_NAME`         | `fixsoftrepair`       | Database name. |
| `DATABASE_USER`         | `postgres`            | Database role. |
| `DATABASE_HOST` / `DATABASE_PORT` | `localhost` / `5432` | Database address. |
| `DJANGO_DEBUG`          | `False`               | Must remain `False` in production. |
| `CSRF_TRUSTED_ORIGINS`  | localhost defaults    | Comma-separated origins for CSRF (HTTPS scheme in production). |
| `DJANGO_LOG_DIR`        | unset (stdout only)   | Enables rotating file logs (`django.log`, `django_error.log`) in this directory. |
| `ALLOW_PUBLIC_REGISTRATION` | `False`           | Keep disabled for B2B multi-tenant deployments. |
| `EMAIL_HOST` / `EMAIL_PORT` / `EMAIL_USE_TLS` | `smtp.gmail.com` / `587` / `True` | SMTP relay. |
| `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` | empty | SMTP credentials. |
| `DEFAULT_FROM_EMAIL`    | `noreply@fixsoftrepair.com` | From address for password reset. |

Secrets must come from the environment or a secret manager — never from
committed files.

To generate a complete `.env` interactively (secrets auto-generated, input
validation, production fail-closed prompts, file written with mode 600):

```bash
./scripts/create_env.sh            # writes ./.env
./scripts/create_env.sh --file /etc/fixflow/.env --force
```

The app loads `.env` automatically via python-dotenv (`config/settings/base.py`,
`override=False`), so variables already present in the real environment (systemd,
container, shell) always take precedence.

Verify with:

```bash
DJANGO_ENV=production \
DJANGO_SECRET_KEY=... DJANGO_JWT_SIGNING_KEY=... \
DATABASE_PASSWORD=... DJANGO_ALLOWED_HOSTS=app.example.com \
CORS_ALLOWED_ORIGINS=https://app.example.com REDIS_URL=redis://127.0.0.1:6379/0 \
.venv/bin/python manage.py check --deploy --settings=config.settings.production
```

`manage.py check --deploy` may report W001/W002 warnings about the
`CommaSeparatedInteger`/manifest staticfiles storage — these are schema
warnings with graceful fallbacks and are accepted.

## 3. Database and migrations

```bash
.venv/bin/python manage.py migrate --settings=config.settings.production
.venv/bin/python manage.py collectstatic --noinput --settings=config.settings.production
```

All migrations are reversible and preserve tenant data. Run
`makemigrations --check` in CI to detect model/migration drift.

## 4. Gunicorn

```bash
.venv/bin/gunicorn config.wsgi:application \
  --settings=config.settings.production \
  --bind 127.0.0.1:8000 \
  --workers $((2 * $(nproc) + 1)) \
  --timeout 60 \
  --access-logfile - --error-logfile -
```

- Bind to loopback only; expose via the reverse proxy with TLS.
- Logs go to stdout/stderr (container-friendly). Set `DJANGO_LOG_DIR` to also
  write rotating files.
- Each response carries an `X-Request-ID` header; the same correlation ID is
  embedded in every log line for the request, and an inbound `X-Request-ID`
  (max 64 chars) is honored.

## 5. Redis

Redis backs DRF throttling, progressive login lockout, and the default cache.
It must be shared by all gunicorn workers. Per-process caches (LocMemCache)
are only present in development settings.

## 6. Reverse proxy

- Terminate TLS; redirect HTTP → HTTPS. HSTS is enabled in production
  settings and requires a correct HTTPS deployment.
- Serve `/static/` from the `collectstatic` output.
- Do **not** serve `/media/` publicly: downloads go through the
  authorization-checked view at `/documents/<uuid>/download/` with
  `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`.
- Pass `X-Forwarded-Proto` and `X-Forwarded-Host` (configure
  `SECURE_PROXY_SSL_HEADER` and proxy settings accordingly).
- Health probe: `GET /health/` returns `200 {"status": "ok"}` or
  `503 {"status": "unavailable"}` when the database is unreachable. It leaks
  no infrastructure details and requires no authentication.

## 7. Background jobs

There are no Celery workers in the current codebase; scheduled operations are
management commands run from cron/systemd timers. Any future worker must
resolve and validate tenant context explicitly (see `apps/core/tenant.py`)
rather than trusting serialized identifiers.

## 8. Backups and restore drill

Backups are privileged, audited operations restricted to authorized
administrators (see `apps/backups/`). All create/verify/restore/delete
operations are recorded in the audit log, including failures.

Operational drill (run in staging at least quarterly):

1. Create a backup via the authorized admin flow and verify its integrity
   (`verify` operation reports success).
2. Download it through the authorization-checked endpoint only.
3. Restore into a fresh staging database against the same schema version.
4. Run the test suite or smoke checks against the restored data.
5. Confirm restore time fits the recovery objective; document results.

Database-level backups (e.g. `pg_dump` nightly + WAL archiving) remain the
responsibility of the operator; application-level backups do not replace them.
Retention: define a policy (e.g. 30 days of database dumps, 3 monthly
archives) and enforce it on the storage side.

## 9. Dependency and static security scanning

```bash
.venv/bin/pip install pip-audit flake8
.venv/bin/python -m pip_audit -r requirements.txt
.venv/bin/python -m flake8 apps config --max-line-length=100
```

Run both in CI and fail on new known vulnerabilities. All pinned runtime and
dev dependencies passed `pip-audit` as of the Phase 6 remediation.

## 10. Rollback

- Migrations are reversible: `manage.py migrate <app> <previous-migration>`.
  Review the migration's `Reverse` operations before rollback; data-preserving
  renames are handled with `SeparateDatabaseAndState`/`RenameField` and never
  drop tenant data.
- Keep the previous application image/release and the previous
  `requirements.txt` install available for a one-command rollback.
- Rotating `DJANGO_JWT_SIGNING_KEY` invalidates sessions/tokens; during
  rollback, restore the prior key to re-enable existing tokens.

## 11. Translations

The UI ships with French, Arabic, and English catalogs under `locale/`. The
project does not rely on Django's `makemessages` (gettext binaries are not part
of the deployment toolchain); use the committed pure-Python extractor instead:

```bash
.venv/bin/python scripts/update_translations.py -l fr ar en
```

This re-scans all Python (`gettext*`/`ngettext*` calls) and templates
(`{% trans %}` string literals), merges new msgids into the existing `.po`
files without overwriting existing translations, rewrites the `#: file:lineno`
occurrence comments, and compiles the `.mo` files. Commit the refreshed
`.po`/`.mo` together with the code change that introduced the strings.

Notes:

- `LANGUAGE_CODE` is `fr`; configured languages are `fr`, `ar`, `en`.
- Untranslated strings fall back to the English msgid, so an incomplete
  catalog never renders placeholder text.
- `{% trans variable %}` usages cannot be extracted statically; they resolve
  through the msgid fallback at runtime.

## 12. Upload validation policy (security remediation round 2)

All user uploads are validated server-side before persistence. The shared
policy lives in `apps/core/file_validation.py`; ModelForms apply it through
`apps/core.forms.UploadPolicyMixin`, and API uploads call it directly
(`apps/documents/services.py`).

Per-purpose profiles:

| Purpose | Extensions | Extra rules |
|---------|-----------|-------------|
| Images (`ImageField`) | `.jpg .jpeg .png .gif .bmp .webp` | ≤5 MB, full Pillow decode, ≤24 megapixels |
| Documents (`FileField`) | `.pdf .doc .docx .txt .csv .xls .xlsx .ods .jpg .jpeg .png .gif .bmp .webp .zip .gz` | ≤10 MB, magic-byte signature, structure checks below |
| Blocked always | `.html .htm .svg .xhtml .js .mjs .css .xml .exe .dll .so .bat .cmd .sh .ps1 .py .php .jsp .asp .aspx .wsf .vbs` | rejected regardless of claimed type |

Content-structure rules (Phase 8): text/CSV must decode as UTF-8 with a low
control-character ratio; legacy Office (`.doc/.xls`) requires the OLE2
signature; OOXML/ODF archives must contain their required members
(`[Content_Types].xml` + `word/` or `xl/`, or `mimetype` + `content.xml`);
ZIP containers are limited to 500 entries, 200 MB uncompressed, and a 200:1
compression ratio; gzip streams are decompressed with a hard size bound and
a 1000:1 ratio limit. Client-declared MIME types and filenames are never
trusted; stored names are randomized under a tenant prefix
(`apps/core/storage.py`).

Request-size guards in `config/settings/base.py`:
`DATA_UPLOAD_MAX_MEMORY_SIZE` (2 MB in memory), `FILE_UPLOAD_MAX_MEMORY_SIZE`
(2 MB), `DATA_UPLOAD_MAX_NUMBER_FIELDS` (1000). The reverse proxy must also
cap request bodies (`client_max_body_size 12m` recommended).

## 13. Document authorization policy (security remediation round 2)

Document visibility (invoices, receipts, contracts, versions) is governed by
one policy, `apps/documents/access.py`, used by list, detail, versions,
upload, and download:

- Organization documents require an active membership in an active
  organization and the request's resolved tenant must match.
- Organization administrators see all organization documents;
  branch-scoped members see organization-level documents plus documents of
  their actively granted branches.
- Documents without an organization are denied for everyone except
  platform operators (default deny).
- Downloads are served only through authorization-checked views
  (`/api/v1/documents/<id>/download/`, `/api/v1/documents/versions/<id>/download/`,
  `/suppliers/<supplier>/documents/<id>/download/`) as forced, non-sniffable
  attachments; the public media URL is never a serving path.

## 14. Platform vs tenant permissions

- **Platform operators** (`apps.core.tenant.is_platform_operator`): manage
  global system settings (`apps/settings`), platform backups, and platform
  audit paths. Organization owners/administrators never gain these
  implicitly.
- **Organization administrators** (`tenant.can_manage_branches`,
  `tenant.is_organization_owner_or_admin`): manage the branch structure and
  organization settings of their own organization only.
- **Organization members**: tenant-scoped access to business modules
  through `TenantContextPermission` + `TenantScopedMixin`; branch visibility
  requires an active `BranchUserAccess` grant unless the role grants
  organization-wide visibility.
- All lifecycle checks (active membership, active organization, active
  branch, active grant) run through `apps/core/tenant.py`; no module may use
  a weaker membership predicate.

CI runs the full suite against PostgreSQL 16 (the production engine) in the
`postgres` job, including `migrate --plan`, applied migrations, migration
drift, and all tests; the SQLite job remains as a fast lane. Local
PostgreSQL run:

```bash
DATABASE_ENGINE=django.db.backends.postgresql \
DATABASE_NAME=fixflow DATABASE_USER=postgres DATABASE_PASSWORD=... \
python manage.py test
```
