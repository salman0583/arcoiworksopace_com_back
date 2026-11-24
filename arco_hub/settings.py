import os
from pathlib import Path
from datetime import timedelta
from decouple import Config, RepositoryEnv, config as default_config

BASE_DIR = Path(__file__).resolve().parent.parent

def _load_env_to_os(env_file: Path):
    if not env_file.exists():
        return
    try:
        with open(env_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                os.environ[k.strip()] = v.strip().strip("'\"")
    except Exception:
        pass

# Explicitly resolve .env file (backend/.env takes highest priority, then root .env)
_backend_env = BASE_DIR / '.env'
_root_env = BASE_DIR.parent / '.env'

if _backend_env.exists():
    _load_env_to_os(_backend_env)
    config = Config(RepositoryEnv(str(_backend_env)))
elif _root_env.exists():
    _load_env_to_os(_root_env)
    config = Config(RepositoryEnv(str(_root_env)))
else:
    config = default_config

SECRET_KEY = config('SECRET_KEY', default='django-insecure-default-key-please-change')
DEBUG = config('DEBUG', default=False, cast=bool)
OTP_TEST_MODE = config('OTP_TEST_MODE', default=False, cast=bool)
DEMO_MODE = config('DEMO_MODE', default=False, cast=bool)
DEMO_RESTRICTIONS_ENABLED = config('DEMO_RESTRICTIONS_ENABLED', default=False, cast=bool)

_raw_allowed_hosts = config('ALLOWED_HOSTS', default='').strip()
if _raw_allowed_hosts:
    ALLOWED_HOSTS = [h.strip() for h in _raw_allowed_hosts.split(',') if h.strip()]
elif DEBUG:
    ALLOWED_HOSTS = ['*']
else:
    ALLOWED_HOSTS = ['localhost', '127.0.0.1']

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'django_filters',
    'apps.accounts.apps.AccountsConfig',
    'apps.employees.apps.EmployeesConfig',
    'apps.assets.apps.AssetsConfig',
    'apps.tickets.apps.TicketsConfig',
    'apps.core.apps.CoreConfig',
    'apps.software.apps.SoftwareConfig',
    'apps.vendors.apps.VendorsConfig',
    'apps.procurement.apps.ProcurementConfig',
    'apps.service_requests.apps.ServiceRequestsConfig',
    'apps.rewards.apps.RewardsConfig',
    'apps.expenses.apps.ExpensesConfig',
]








MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'apps.core.middleware.DemoModeRestrictionMiddleware',
]

ROOT_URLCONF = 'arco_hub.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'arco_hub.wsgi.application'

# ── Commercial Database Isolation & Fail-Closed Guard ─────────────────────────
_raw_db_name = config('DATABASE_NAME', default='').strip()
_raw_db_user = config('DATABASE_USER', default='').strip()

FORBIDDEN_PROD_DATABASES = {'arco_it_hub', 'arco_workplace_prod', 'production', 'master', 'prod', 'arco_hub'}

if not _raw_db_name:
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured(
        "DATABASE CONFIGURATION HALT: 'DATABASE_NAME' is not defined in the environment. "
        "The commercial edition requires an explicit database name to prevent accidental fallback."
    )

if _raw_db_name.lower() in FORBIDDEN_PROD_DATABASES:
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured(
        f"DATABASE ISOLATION VIOLATION: Database name '{_raw_db_name}' matches a protected production database. "
        "The commercial edition is strictly forbidden from connecting to internal company databases."
    )

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': _raw_db_name,
        'USER': _raw_db_user or 'arco_envato_user',
        'PASSWORD': config('DATABASE_PASSWORD', default=''),
        'HOST': config('DATABASE_HOST', default='127.0.0.1'),
        'PORT': config('DATABASE_PORT', default='3306'),
        'OPTIONS': {
            'charset': 'utf8mb4',
            'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    }
}



AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'
STATIC_ROOT = BASE_DIR / 'staticfiles'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTH_USER_MODEL = 'accounts.User'

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': '100/minute',
        'user': '1000/minute',
        'login': '15/minute',
        'otp_verify': '10/minute',
        'otp_resend': '5/minute',
        'forgot_password': '8/minute',
        'password_reset': '8/minute',
    },
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60),
    'REFRESH_TOKEN_LIFETIME': timedelta(hours=10),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
}

# ── EMAIL CONFIGURATION ──────────────────────────────────────────────────────
_raw_email_backend = config('EMAIL_BACKEND', default='').strip()
EMAIL_HOST = config('EMAIL_HOST', default='smtp.example.com').strip()
EMAIL_PORT = config('EMAIL_PORT', default=587, cast=int)
EMAIL_HOST_USER = config('EMAIL_HOST_USER', default='').strip()
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD', default='').strip()
EMAIL_USE_TLS = config('EMAIL_USE_TLS', default=True, cast=bool)
EMAIL_USE_SSL = config('EMAIL_USE_SSL', default=False, cast=bool)
EMAIL_TIMEOUT = config('EMAIL_TIMEOUT', default=5, cast=int)
DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default='Workplace Support <noreply@example.com>').strip()
if '@' not in DEFAULT_FROM_EMAIL and EMAIL_HOST_USER:
    DEFAULT_FROM_EMAIL = f"{DEFAULT_FROM_EMAIL} <{EMAIL_HOST_USER}>"

# Smart backend selection:
# 0. When DEMO_MODE is True, strictly lock to console backend to prevent accidental email dispatch
# 1. Explicitly configured EMAIL_BACKEND takes priority in production
# 2. If SMTP credentials are provided (user, password, non-default host), use SMTP
# 3. Otherwise, use console EmailBackend for development/testing
if DEMO_MODE:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
elif _raw_email_backend:
    EMAIL_BACKEND = _raw_email_backend
elif EMAIL_HOST_USER and EMAIL_HOST_PASSWORD and EMAIL_HOST not in ('smtp.example.com', ''):
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'


# ── REIMBURSEMENT APPROVAL WORKFLOW ──────────────────────────────────────────
REIMBURSEMENT_APPROVER_EMAIL = config('REIMBURSEMENT_APPROVER_EMAIL', default='admin@example.com').strip()
REIMBURSEMENT_APPROVER_NAME = config('REIMBURSEMENT_APPROVER_NAME', default='System Administrator').strip()



CORS_ALLOWED_ORIGINS = [
    o.strip() for o in config(
        'CORS_ALLOWED_ORIGINS',
        default=(
            'http://localhost:5173,https://localhost:5173,'
            'http://127.0.0.1:5173,https://127.0.0.1:5173,'
            'http://localhost:5174,https://localhost:5174,'
            'http://127.0.0.1:5174,https://127.0.0.1:5174,'
            'http://localhost:3000,https://localhost:3000'
        )
    ).split(',') if o.strip()
]
CORS_ALLOWED_ORIGIN_REGEXES = [
    r"^https?://localhost(:\d+)?$",
    r"^https?://127\.0\.0\.1(:\d+)?$",
    r"^https?://192\.168\.\d{1,3}\.\d{1,3}(:\d+)?$",
    r"^https?://10\.\d{1,3}\.\d{1,3}\.\d{1,3}(:\d+)?$",
    r"^https?://172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}(:\d+)?$",
]
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOW_CREDENTIALS = True

CSRF_TRUSTED_ORIGINS = [
    'http://localhost:5173',
    'https://localhost:5173',
    'http://127.0.0.1:5173',
    'https://127.0.0.1:5173',
    'http://localhost:5174',
    'https://localhost:5174',
    'http://127.0.0.1:5174',
    'https://127.0.0.1:5174',
    'http://localhost:8000',
    'https://localhost:8000',
    'http://127.0.0.1:8000',
    'https://127.0.0.1:8000',
]
if DEBUG:
    import socket
    try:
        hostname = socket.gethostname()
        local_ips = socket.gethostbyname_ex(hostname)[2]
        for ip in local_ips:
            for port in (5173, 5174, 8000):
                for scheme in ('http', 'https'):
                    origin = f"{scheme}://{ip}:{port}"
                    if origin not in CSRF_TRUSTED_ORIGINS:
                        CSRF_TRUSTED_ORIGINS.append(origin)
                    if origin not in CORS_ALLOWED_ORIGINS:
                        CORS_ALLOWED_ORIGINS.append(origin)
    except Exception:
        pass

# ── LOGGING ──────────────────────────────────────────────────────────────────
LOGS_DIR = BASE_DIR / 'logs'
LOGS_DIR.mkdir(parents=True, exist_ok=True)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[{asctime}] {levelname} [{name}:{lineno}] {message}',
            'style': '{',
        },
        'server': {
            'format': '[{asctime}] {message}',
            'style': '{',
        },
        'simple': {
            'format': '[{levelname}] {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'server_console': {
            'class': 'logging.StreamHandler',
            'formatter': 'server',
        },
        'file': {
            'class': 'logging.FileHandler',
            'filename': LOGS_DIR / config('LOG_FILE_NAME', default='workplace.log'),
            'formatter': 'verbose',
            'encoding': 'utf-8',
        },
    },
    'root': {
        'handlers': ['console', 'file'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.server': {
            'handlers': ['server_console', 'file'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console', 'file'],
            'level': 'WARNING',
            'propagate': False,
        },
        'apps': {
            'handlers': ['console', 'file'],
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': False,
        },
    },
}

