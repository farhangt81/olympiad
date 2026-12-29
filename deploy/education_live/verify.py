"""Run inside the education container. Read only, reporting no record contents or credentials."""
import hashlib
import secrets
from datetime import timedelta

import django

django.setup()

from django.conf import settings
from django.db import connection, transaction
from django.test import Client, override_settings
from django.utils import timezone


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify_permissions():
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT current_database(), current_user, current_setting('transaction_read_only'),
                has_column_privilege('auth_user', 'password', 'SELECT'),
                has_column_privilege('auth_user', 'username', 'SELECT'),
                has_column_privilege('accounts_profile', 'national_code', 'SELECT'),
                has_column_privilege('accounts_profile', 'mobile_number', 'SELECT'),
                has_any_column_privilege('django_session', 'SELECT'),
                has_any_column_privilege('notices_notice', 'SELECT'),
                has_database_privilege(current_database(), 'CREATE,TEMP'),
                has_schema_privilege('public', 'CREATE')
        """)
        require(cursor.fetchone() == ("olympiad", "olympiad_education_reader", "on") + (False,) * 8,
                "Unexpected database, role, access to private data or creation privileges.")
        cursor.execute("""
            SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
              AND (has_table_privilege(c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES')
                OR has_any_column_privilege(c.oid, 'INSERT,UPDATE,REFERENCES'))
        """)
        require(cursor.fetchone() == (0,), "Unexpected write grants.")
    print("Verified reader and denied access to login, contact, private notice and session data.")


def verify_routes():
    # Test authentication in this process only. The serving worker can remain fully disabled.
    client = Client(HTTP_HOST=settings.SITE_HOST)
    token = secrets.token_urlsafe(32)
    today = timezone.localdate()
    prefix = "/api/integrations/v1/"
    require(client.get("/health/", secure=True).status_code == 200, "Health check failed.")
    with override_settings(EDUCATION_API_TOKEN_SHA256=hashlib.sha256(token.encode()).hexdigest()):
        require(client.get(prefix + "students/", secure=True).status_code == 401, "Expected 401.")
        client.defaults["HTTP_AUTHORIZATION"] = "Bearer " + token
        for route in ("courses", "olympiads", "teachers", "students", "enrollments",
                      "calendar", "sessions", "materials", "important-files"):
            params = {"page_size": 5}
            if route == "calendar":
                params.update({"from": str(today - timedelta(days=7)), "to": str(today + timedelta(days=28))})
            response = client.get(prefix + route + "/", params, secure=True)
            require(response.status_code == 200 and "no-store" in response["Cache-Control"], route)
            rows = response.json()["results"]
            require(isinstance(rows, list) and len(rows) <= 5, route)
            if route == "students":
                require(all(set(row) == {"id", "is_active"} for row in rows), "Student fields changed.")
            print(route, "OK")


verify_permissions()
with transaction.atomic():
    verify_routes()
