# Test settings — uses SQLite for running tests without MySQL
# Usage: python manage.py test --settings=arco_hub.test_settings

from .settings import *  # noqa: F401, F403

ALLOWED_HOSTS = ['*']

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

# Disable password validators for faster tests
AUTH_PASSWORD_VALIDATORS = []
