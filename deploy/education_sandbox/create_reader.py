"""Run once in the short-lived setup container, never in the published API."""
import os

from django.db import connection, transaction
from psycopg import sql


if (os.environ.get("EDUCATION_SANDBOX_SEED") != "synthetic-only"
        or connection.settings_dict["HOST"] != "sandbox-db"):
    raise RuntimeError("Sandbox initialization required.")

with transaction.atomic(), connection.cursor() as cursor:
    cursor.execute("SELECT current_database(), current_user")
    if cursor.fetchone() != ("education_sandbox", "postgres"):
        raise RuntimeError("Unexpected sandbox database or setup role.")
    cursor.execute(sql.SQL("CREATE ROLE education_reader LOGIN PASSWORD {}").format(
        sql.Literal(os.environ["SANDBOX_READER_PASSWORD"])
    ))
    cursor.execute("ALTER ROLE education_reader SET default_transaction_read_only = on")
    cursor.execute("REVOKE ALL ON DATABASE education_sandbox FROM PUBLIC")
    cursor.execute("GRANT CONNECT ON DATABASE education_sandbox TO education_reader")
    cursor.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    cursor.execute("GRANT USAGE ON SCHEMA public TO education_reader")
    cursor.execute("GRANT SELECT (id, is_active) ON auth_user TO education_reader")
    cursor.execute("GRANT SELECT (user_id, course_id, olympiad_id) ON accounts_profile TO education_reader")
    cursor.execute("""
        GRANT SELECT ON django_migrations, accounts_teacher, academics_course, academics_olympiad,
            academics_session, academics_importantfile, notices_coursenotice, notices_coursenoticeexception,
            notices_coursenoticeoverride, notices_coursenoticemove TO education_reader
    """)
