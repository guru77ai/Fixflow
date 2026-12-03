"""
Production settings for FixSoftRepair Pro project.
"""
import os
from pathlib import Path
from .base import *

# Override DEBUG
DEBUG = False

# Override SECRET_KEY - must be set in environment
SECRET_KEY = os.environ['DJANGO_SECRET_KEY']

# JWT signing key must be separate from the Django secret key in production.
JWT_SIGNING_KEY = os.environ['DJANGO_JWT_SIGNING_KEY']

# Override ALLOWED_HOSTS
ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', '').split(',')

# Database - PostgreSQL recommended for production
# Configure via environment variables
DB_ENGINE = os.environ.get('DATABASE_ENGINE', 'django.db.backends.postgresql')
DB_NAME = os.environ.get('DATABASE_NAME', 'fixsoftrepair')
DB_USER = os.environ.get('DATABASE_USER', 'postgres')
DB_PASSWORD = os.environ.get('DATABASE_PASSWORD', '')
DB_HOST = os.environ.get('DATABASE_HOST', 'localhost')
DB_PORT = os.environ.get('DATABASE_PORT', '5432')

if not DB_PASSWORD:
    raise ValueError("DATABASE_PASSWORD must be set in environment for production")

DATABASES = {
    'default': {
        'ENGINE': DB_ENGINE,
        'NAME': DB_NAME,
        'USER': DB_USER,
        'PASSWORD': DB_PASSWORD,
        'HOST': DB_HOST,
        'PORT': DB_PORT,
    }
}

# Security settings for production
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000  # 1 year
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'same-origin'

# CORS settings for production
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get('CORS_ALLOWED_ORIGINS', '').split(',')
    if origin.strip()
]
CORS_ALLOW_CREDENTIALS = True

# Shared cache — REQUIRED in production. Per-process caches (locmem) break
# rate limiting, lockout, and idempotency mechanisms as soon as more than one
# worker is running. Redis is the supported shared backend.
REDIS_URL = os.environ.get('REDIS_URL')
if not REDIS_URL:
    raise ValueError(
        "REDIS_URL must be set in environment for production: "
        "rate limiting and lockout require a shared cache across workers."
    )

CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': REDIS_URL,
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
        },
        'KEY_PREFIX': 'fixflow',
    }
}

# Static files in production
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES['staticfiles'] = {
    'BACKEND': 'django.contrib.staticfiles.storage.ManifestStaticFilesStorage',
}

# Media files in production
MEDIA_ROOT = BASE_DIR / 'media'

# Logging for production
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'filters': {
        'correlation_id': {
            '()': 'apps.core.log.CorrelationFilter',
        },
    },
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} [{correlation_id}] {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'filters': ['correlation_id'],
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
        'apps': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'apps.security': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}

# Optional rotating file logging when a log directory is provided.
if os.environ.get('DJANGO_LOG_DIR'):
    _log_dir = Path(os.environ['DJANGO_LOG_DIR'])
    _log_dir.mkdir(parents=True, exist_ok=True)
    LOGGING['handlers']['file'] = {
        'level': 'INFO',
        'class': 'logging.handlers.RotatingFileHandler',
        'filename': str(_log_dir / 'django.log'),
        'maxBytes': 10 * 1024 * 1024,
        'backupCount': 10,
        'filters': ['correlation_id'],
        'formatter': 'verbose',
    }
    LOGGING['handlers']['error_file'] = {
        'level': 'ERROR',
        'class': 'logging.handlers.RotatingFileHandler',
        'filename': str(_log_dir / 'django_errors.log'),
        'maxBytes': 10 * 1024 * 1024,
        'backupCount': 10,
        'filters': ['correlation_id'],
        'formatter': 'verbose',
    }
    LOGGING['loggers']['django']['handlers'] = ['console', 'file']
    LOGGING['loggers']['django.request']['handlers'] = ['console', 'error_file']
    LOGGING['loggers']['apps']['handlers'] = ['console', 'file']
    LOGGING['loggers']['apps.security']['handlers'] = ['console', 'file']
