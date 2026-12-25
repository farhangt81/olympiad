"""Only mounted in the independent staff review containers."""
from olympiad.production import *

if SITE_HOST.lower().rstrip(".") in {"talayiha.school", "www.talayiha.school"}:
    raise ImproperlyConfigured("Use a separate review hostname.")
db = DATABASES["default"]
if (db["HOST"], db["NAME"], db["USER"]) != ("preview-db", "olympiad_preview", "preview_app"):
    raise ImproperlyConfigured("The staff preview requires its own database.")
if PARSPACK_FTP_HOST or PARSPACK_FTP_USER or PARSPACK_FTP_PASS or PARSPACK_FTP_PASS_FILE:
    raise ImproperlyConfigured("Never configure Parspack credentials in the staff preview.")

STAFF_PREVIEW = True
INSTALLED_APPS = [*INSTALLED_APPS, "staff_preview.apps.StaffPreview"]
ROOT_URLCONF = "staff_preview.urls"
SESSION_COOKIE_NAME = "__Host-olympiad_preview"
CSRF_COOKIE_NAME = "__Host-olympiad_preview_csrf"
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
MEDIA_ROOT = Path("/data/uploads")
MEDIA_URL = "/preview-media/"
TEMPLATES[0]["OPTIONS"]["context_processors"].append("staff_preview.apps.banner")
TEMPLATES[0]["DIRS"].insert(0, BASE_DIR / "staff_preview" / "templates")
