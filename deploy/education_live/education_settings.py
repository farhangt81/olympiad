"""API-only process on the production database network."""
from olympiad.production import *


db = DATABASES["default"]
if (SITE_HOST != "talayiha.school" or db["NAME"] != "olympiad"
        or db["USER"] != "olympiad_education_reader" or db["HOST"] != "olympiad-pg-live-db-1"):
    raise ImproperlyConfigured("Unexpected education API database or site.")
if PARSPACK_FTP_HOST or PARSPACK_FTP_USER or PARSPACK_FTP_PASS or PARSPACK_FTP_PASS_FILE:
    raise ImproperlyConfigured("Storage credentials are not used by the education API.")

# The classic base predates integration settings. Keep its browser URLconf out of this process.
ROOT_URLCONF = "education_urls"
EDUCATION_API_TOKEN_SHA256 = config("EDUCATION_API_TOKEN_SHA256", default="")
EDUCATION_API_ID_KEY = config("EDUCATION_API_ID_KEY")
REACT_PORTAL_ENABLED = False
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
APPEND_SLASH = False
