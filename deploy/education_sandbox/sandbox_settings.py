"""Restricted URL surface and database identity for synthetic developer testing."""
from olympiad.production import *

if (DATABASES["default"]["NAME"] != "education_sandbox" or
        DATABASES["default"]["USER"] != "education_reader" or
        DATABASES["default"]["HOST"] != "sandbox-db"):
    raise ImproperlyConfigured("The developer sandbox requires its dedicated read-only database.")
if PARSPACK_FTP_PASS or PARSPACK_FTP_PASS_FILE or PARSPACK_FTP_HOST or PARSPACK_FTP_USER:
    raise ImproperlyConfigured("The developer sandbox cannot use external storage credentials.")

ROOT_URLCONF = "sandbox_urls"
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
REACT_PORTAL_ENABLED = False
