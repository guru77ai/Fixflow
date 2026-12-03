#!/usr/bin/env bash
#
# create_env.sh — interactive generator for the FixFlow .env file.
#
# Usage:
#   ./scripts/create_env.sh [--file PATH] [--force]
#
# The generated file is written with mode 600 and is already covered by
# .gitignore (.env). Secrets are generated locally and never echoed back.
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

ENV_FILE="${PROJECT_ROOT}/.env"
FORCE=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --file)  ENV_FILE="$2"; shift 2 ;;
        --force) FORCE=1; shift ;;
        -h|--help)
            echo "Usage: $0 [--file PATH] [--force]"
            exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
done

if [[ ! -t 0 ]]; then
    echo "Error: this script is interactive and requires a terminal." >&2
    exit 1
fi

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

generate_secret() {
    # 50+ character random secret, independent of OpenSSL availability.
    if command -v openssl >/dev/null 2>&1; then
        openssl rand -base64 48 | tr -d '\n' | tr '/+' 'Aa'
    else
        head -c 48 /dev/urandom | base64 | tr -d '\n' | tr '/+' 'Aa'
    fi
}

prompt() {
    # prompt "Label" "default" -> echoes answer (default when empty)
    local label="$1" default="${2:-}" answer
    if [[ -n "$default" ]]; then
        read -r -p "${label} [${default}]: " answer
        echo "${answer:-$default}"
    else
        read -r -p "${label}: " answer
        echo "$answer"
    fi
}

prompt_secret() {
    # prompt_secret "Label" -> echoes answer, input hidden
    local label="$1" answer
    read -r -s -p "${label} (input hidden): " answer
    printf '\n' >&2
    echo "$answer"
}

confirm() {
    local label="$1" default="${2:-y}" answer
    if [[ "$default" == "y" ]]; then
        read -r -p "${label} [Y/n]: " answer
        [[ ! "$answer" =~ ^(n|N|no|NO)$ ]]
    else
        read -r -p "${label} [y/N]: " answer
        [[ "$answer" =~ ^(y|Y|yes|YES)$ ]]
    fi
}

is_url() {
    [[ "$1" =~ ^https?://[A-Za-z0-9._~-]+(:[0-9]+)?(/.*)?$ ]]
}

is_redis_url() {
    [[ "$1" =~ ^redis(s)?://[^\s]+$ ]]
}

# ---------------------------------------------------------------------------
# Banner / mode
# ---------------------------------------------------------------------------

echo "==============================================="
echo " FixFlow — interactive .env generator"
echo " Target file: ${ENV_FILE}"
echo "==============================================="

if [[ -f "$ENV_FILE" && "$FORCE" -ne 1 ]]; then
    if ! confirm "File exists. Overwrite?" "n"; then
        echo "Aborted; existing file left untouched."
        exit 0
    fi
fi

echo
echo "Select the environment type:"
echo "  1) development  (console email, local cache, no Redis required)"
echo "  2) production   (fail-closed: PostgreSQL + Redis + strong secrets required)"
MODE=""
while [[ ! "$MODE" =~ ^(1|2)$ ]]; do
    read -r -p "Choice [1/2]: " MODE
done
if [[ "$MODE" == "1" ]]; then
    IS_PROD=0
else
    IS_PROD=1
fi

umask 077

# ---------------------------------------------------------------------------
# Django core
# ---------------------------------------------------------------------------

echo
echo "--- Django core ---"

DJANGO_SECRET_KEY="$(generate_secret)"
if [[ "$IS_PROD" -eq 1 ]]; then
    echo "A strong DJANGO_SECRET_KEY has been generated automatically."
else
    if ! confirm "Auto-generate DJANGO_SECRET_KEY? (recommended)" "y"; then
        DJANGO_SECRET_KEY="$(prompt_secret "DJANGO_SECRET_KEY")"
        while [[ ${#DJANGO_SECRET_KEY} -lt 50 ]]; do
            echo "  -> too short (need at least 50 characters)."
            DJANGO_SECRET_KEY="$(prompt_secret "DJANGO_SECRET_KEY")"
        done
    fi
fi

DJANGO_JWT_SIGNING_KEY="$(generate_secret)"
if [[ "$IS_PROD" -eq 1 ]]; then
    echo "JWT signing key: a dedicated key separate from DJANGO_SECRET_KEY is required in production."
    if ! confirm "Auto-generate DJANGO_JWT_SIGNING_KEY? (recommended)" "y"; then
        while true; do
            DJANGO_JWT_SIGNING_KEY="$(prompt_secret "DJANGO_JWT_SIGNING_KEY (must differ from DJANGO_SECRET_KEY)")"
            if [[ -z "$DJANGO_JWT_SIGNING_KEY" ]]; then
                echo "  -> value required in production."
            elif [[ ${#DJANGO_JWT_SIGNING_KEY} -lt 50 ]]; then
                echo "  -> too short (need at least 50 characters)."
            elif [[ "$DJANGO_JWT_SIGNING_KEY" == "$DJANGO_SECRET_KEY" ]]; then
                echo "  -> JWT signing key must NOT reuse DJANGO_SECRET_KEY."
            else
                break
            fi
        done
    fi
fi

DJANGO_DEBUG_DEFAULT="False"; [[ "$IS_PROD" -eq 0 ]] && DJANGO_DEBUG_DEFAULT="True"
DJANGO_DEBUG="$(prompt "DJANGO_DEBUG (True/False)" "$DJANGO_DEBUG_DEFAULT")"

HOSTS_DEFAULT="localhost,127.0.0.1"
[[ "$IS_PROD" -eq 1 ]] && HOSTS_DEFAULT=""
while true; do
    DJANGO_ALLOWED_HOSTS="$(prompt "DJANGO_ALLOWED_HOSTS (comma-separated)" "$HOSTS_DEFAULT")"
    if [[ -n "$DJANGO_ALLOWED_HOSTS" ]]; then break; fi
    echo "  -> at least one host is required."
done

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

echo
echo "--- Database ---"

DB_ENGINE_DEFAULT="django.db.backends.postgresql"
[[ "$IS_PROD" -eq 0 ]] && DB_ENGINE_DEFAULT="django.db.backends.sqlite3"
DB_ENGINE="$(prompt "DATABASE_ENGINE (postgresql/sqlite3)" "$DB_ENGINE_DEFAULT")"

if [[ "$DB_ENGINE" == "django.db.backends.sqlite3" && "$IS_PROD" -eq 1 ]]; then
    echo "  -> WARNING: SQLite is not supported for production; use PostgreSQL."
    if ! confirm "Keep SQLite anyway?" "n"; then
        DB_ENGINE="django.db.backends.postgresql"
    fi
fi

if [[ "$DB_ENGINE" == "django.db.backends.postgresql" ]]; then
    DB_NAME="$(prompt "DATABASE_NAME" "fixsoftrepair")"
    DB_USER="$(prompt "DATABASE_USER" "fixsoftrepair_user")"
    if [[ "$IS_PROD" -eq 1 ]]; then
        while true; do
            DB_PASSWORD="$(prompt_secret "DATABASE_PASSWORD")"
            [[ -n "$DB_PASSWORD" ]] && break
            echo "  -> DATABASE_PASSWORD is required in production."
        done
    else
        DB_PASSWORD="$(prompt "DATABASE_PASSWORD" "")"
    fi
    DB_HOST="$(prompt "DATABASE_HOST" "localhost")"
    DB_PORT="$(prompt "DATABASE_PORT" "5432")"
fi

# ---------------------------------------------------------------------------
# Security: CORS / CSRF
# ---------------------------------------------------------------------------

echo
echo "--- Security (CORS / CSRF) ---"

if [[ "$IS_PROD" -eq 1 ]]; then
    while true; do
        CORS_ALLOWED_ORIGINS="$(prompt "CORS_ALLOWED_ORIGINS (comma-separated, e.g. https://app.example.com)")"
        valid=1
        IFS=',' read -r -a _origins <<< "$CORS_ALLOWED_ORIGINS"
        for o in "${_origins[@]}"; do
            [[ -z "$o" ]] && continue
            if ! is_url "$o"; then
                echo "  -> invalid origin: ${o} (expected scheme://host)"; valid=0
            fi
        done
        [[ "$valid" -eq 1 && -n "$CORS_ALLOWED_ORIGINS" ]] && break
    done
    while true; do
        CSRF_TRUSTED_ORIGINS="$(prompt "CSRF_TRUSTED_ORIGINS (comma-separated)" "$CORS_ALLOWED_ORIGINS")"
        [[ -n "$CSRF_TRUSTED_ORIGINS" ]] && break
    done
else
    CORS_ALLOWED_ORIGINS="$(prompt "CORS_ALLOWED_ORIGINS" "http://localhost:8000,http://127.0.0.1:8000")"
    CSRF_TRUSTED_ORIGINS="$(prompt "CSRF_TRUSTED_ORIGINS" "http://localhost:8000,http://127.0.0.1:8000")"
fi

# ---------------------------------------------------------------------------
# Redis / cache
# ---------------------------------------------------------------------------

echo
echo "--- Cache / Redis ---"

if [[ "$IS_PROD" -eq 1 ]]; then
    echo "Redis is REQUIRED in production: throttling and login lockout need a shared cache."
    while true; do
        REDIS_URL="$(prompt "REDIS_URL (e.g. redis://127.0.0.1:6379/0)")"
        if is_redis_url "$REDIS_URL"; then break; fi
        echo "  -> invalid Redis URL (expected redis://host:port/db)."
    done
else
    REDIS_URL="$(prompt "REDIS_URL (optional in development; empty = local memory cache)" "")"
fi

# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------

echo
echo "--- Email ---"

if [[ "$IS_PROD" -eq 1 ]]; then
    EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend"
else
    EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"
fi

EMAIL_HOST="$(prompt "EMAIL_HOST" "smtp.gmail.com")"
EMAIL_PORT="$(prompt "EMAIL_PORT" "587")"
EMAIL_HOST_USER="$(prompt "EMAIL_HOST_USER" "")"
EMAIL_HOST_PASSWORD="$(prompt_secret "EMAIL_HOST_PASSWORD (empty = keep unset)")"
DEFAULT_FROM_EMAIL="$(prompt "DEFAULT_FROM_EMAIL" "noreply@fixsoftrepair.com")"

# ---------------------------------------------------------------------------
# Logging / misc
# ---------------------------------------------------------------------------

echo
echo "--- Logging & application settings ---"

DJANGO_LOG_DIR="$(prompt "DJANGO_LOG_DIR (optional rotating file logs; empty = stdout only)" "")"
DEFAULT_CURRENCY="$(prompt "DEFAULT_CURRENCY" "DZD")"
DEFAULT_TIMEZONE="$(prompt "DEFAULT_TIMEZONE" "Africa/Algiers")"
DEFAULT_LANGUAGE="$(prompt "DEFAULT_LANGUAGE (fr/ar/en)" "fr")"
ALLOW_PUBLIC_REGISTRATION="$(prompt "ALLOW_PUBLIC_REGISTRATION (keep False for B2B)" "False")"

# ---------------------------------------------------------------------------
# Write the file
# ---------------------------------------------------------------------------

{
    echo "# FixFlow environment configuration"
    echo "# Generated by scripts/create_env.sh on $(date -u '+%Y-%m-%d %H:%M UTC')"
    echo "# Mode: $([[ $IS_PROD -eq 1 ]] && echo production || echo development)"
    echo "# NEVER commit this file. It is covered by .gitignore."
    echo ""
    echo "# --- Django core ---"
    echo "DJANGO_ENV=$([[ $IS_PROD -eq 1 ]] && echo production || echo development)"
    echo "DJANGO_SECRET_KEY=${DJANGO_SECRET_KEY}"
    echo "DJANGO_JWT_SIGNING_KEY=${DJANGO_JWT_SIGNING_KEY}"
    echo "DJANGO_DEBUG=${DJANGO_DEBUG}"
    echo "DJANGO_ALLOWED_HOSTS=${DJANGO_ALLOWED_HOSTS}"
    echo ""
    echo "# --- Database ---"
    echo "DATABASE_ENGINE=${DB_ENGINE}"
    if [[ "$DB_ENGINE" == "django.db.backends.postgresql" ]]; then
        echo "DATABASE_NAME=${DB_NAME}"
        echo "DATABASE_USER=${DB_USER}"
        echo "DATABASE_PASSWORD=${DB_PASSWORD}"
        echo "DATABASE_HOST=${DB_HOST}"
        echo "DATABASE_PORT=${DB_PORT}"
    fi
    echo ""
    echo "# --- Security ---"
    echo "CORS_ALLOWED_ORIGINS=${CORS_ALLOWED_ORIGINS}"
    echo "CSRF_TRUSTED_ORIGINS=${CSRF_TRUSTED_ORIGINS}"
    echo ""
    echo "# --- Cache / Redis ---"
    if [[ -n "$REDIS_URL" ]]; then
        echo "REDIS_URL=${REDIS_URL}"
    else
        echo "# REDIS_URL not set (development only; production requires it)"
    fi
    echo ""
    echo "# --- Email ---"
    echo "EMAIL_BACKEND=${EMAIL_BACKEND}"
    echo "EMAIL_HOST=${EMAIL_HOST}"
    echo "EMAIL_PORT=${EMAIL_PORT}"
    echo "EMAIL_USE_TLS=True"
    echo "EMAIL_HOST_USER=${EMAIL_HOST_USER}"
    echo "EMAIL_HOST_PASSWORD=${EMAIL_HOST_PASSWORD}"
    echo "DEFAULT_FROM_EMAIL=${DEFAULT_FROM_EMAIL}"
    echo ""
    echo "# --- Logging ---"
    if [[ -n "$DJANGO_LOG_DIR" ]]; then
        echo "DJANGO_LOG_DIR=${DJANGO_LOG_DIR}"
    else
        echo "# DJANGO_LOG_DIR not set (logs go to stdout only)"
    fi
    echo ""
    echo "# --- Application ---"
    echo "DEFAULT_CURRENCY=${DEFAULT_CURRENCY}"
    echo "DEFAULT_TIMEZONE=${DEFAULT_TIMEZONE}"
    echo "DEFAULT_LANGUAGE=${DEFAULT_LANGUAGE}"
    echo "ALLOW_PUBLIC_REGISTRATION=${ALLOW_PUBLIC_REGISTRATION}"
} > "$ENV_FILE"

chmod 600 "$ENV_FILE"

# ---------------------------------------------------------------------------
# Summary (no secret values)
# ---------------------------------------------------------------------------

echo
echo "Wrote ${ENV_FILE} (mode 600)."
echo
echo "Summary:"
echo "  mode:              $([[ $IS_PROD -eq 1 ]] && echo production || echo development)"
echo "  DJANGO_DEBUG:      ${DJANGO_DEBUG}"
echo "  allowed hosts:     ${DJANGO_ALLOWED_HOSTS}"
echo "  database engine:   ${DB_ENGINE}"
if [[ "$DB_ENGINE" == "django.db.backends.postgresql" ]]; then
echo "  database:          ${DB_NAME}@${DB_HOST}:${DB_PORT}"
fi
echo "  CORS origins:      ${CORS_ALLOWED_ORIGINS}"
echo "  Redis:             ${REDIS_URL:-<not set>}"
echo "  email backend:     ${EMAIL_BACKEND}"
echo "  log dir:           ${DJANGO_LOG_DIR:-<stdout only>}"
echo
if [[ "$IS_PROD" -eq 1 ]]; then
    echo "Next steps (production):"
    echo "  1. Verify: DJANGO_ENV=production .venv/bin/python manage.py check --deploy --settings=config.settings.production"
    echo "  2. Migrate: .venv/bin/python manage.py migrate --settings=config.settings.production"
    echo "  3. Rotate DJANGO_JWT_SIGNING_KEY only with the documented procedure (invalidates all tokens)."
fi
echo
echo "Reminder: this file contains live secrets — do not commit or share it."
