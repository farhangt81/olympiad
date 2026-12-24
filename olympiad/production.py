"""Settings for Gunicorn behind the dedicated HTTPS proxy."""
from decouple import config
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import DomainNameValidator

from .postgres_settings import *

DEBUG = False
SITE_HOST = config("SITE_HOST")
if SITE_HOST != "localhost":
    try:
        DomainNameValidator(accept_idna=False)(SITE_HOST)
    except ValidationError as error:
        raise ImproperlyConfigured("SITE_HOST must be a single hostname without a scheme or port.") from error
ALLOWED_HOSTS = [SITE_HOST]
CSRF_TRUSTED_ORIGINS = [f"https://{SITE_HOST}"]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 3600
# HSTS is deliberately limited to this host. Preload and subdomain coverage
# require a separate decision by the owner of the entire domain.
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]
REACT_PORTAL_ENABLED = config("DJANGO_REACT_PORTAL", default=False, cast=bool)

# A misconfigured local preview must never write to the live download directory.
if SITE_HOST == "localhost" and (PARSPACK_FTP_PASS_FILE or PARSPACK_FTP_PASS) and not PARSPACK_REHEARSAL:
    raise ImproperlyConfigured("Enable the isolated Parspack rehearsal directory for local previews.")
if SITE_HOST == "talayiha.school" and PARSPACK_REHEARSAL:
    raise ImproperlyConfigured("Do not use the rehearsal upload directory in production.")
