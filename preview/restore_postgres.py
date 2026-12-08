"""One-time local restore from a migrated SQLite copy into an unused Django database."""
import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timezone
from pathlib import Path

from django.db import connection, transaction
from psycopg import sql


GENERATED = {"django_migrations", "django_content_type", "auth_permission"}
PREVIEW_WIDER_FIELDS = {
    "accounts_profile": {"national_code": 11, "mobile_number": 12, "parent_mobile_number": 12},
    "notices_notice": {"user_national_code": 11},
}


def convert(value, kind):
    if value is None:
        return None
    if kind == "bool":
        if value not in (0, 1):
            raise ValueError("Invalid SQLite boolean")
        return bool(value)
    if kind == "date":
        return date.fromisoformat(value)
    if kind == "time":
        return time.fromisoformat(value)
    if kind == "datetime":
        timestamp = datetime.fromisoformat(value)
        return timestamp.replace(tzinfo=timezone.utc) if timestamp.tzinfo is None else timestamp
    return value


def restore(source, cursor):
    tables = [row[0] for row in source.execute(
        "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]
    if set(tables) != set(connection.introspection.table_names(cursor)):
        raise ValueError("Source and target table inventories differ")
    if source.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("SQLite source has foreign-key violations")
    migration_sql = "SELECT app, name FROM django_migrations"
    cursor.execute(migration_sql)
    if set(cursor.fetchall()) != set(source.execute(migration_sql)):
        raise ValueError("Source and target migration histories differ")

    cursor.execute("SET CONSTRAINTS ALL DEFERRED")
    for table in sorted(set(tables) - GENERATED):
        cursor.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(sql.Identifier(table)))
        if cursor.fetchone():
            raise ValueError(f"Target contains data in {table}. Use a fresh database.")

    # SQLite accepted these legacy values beyond the model's declared limits.
    # Keep every value intact in this local database.
    for table, fields in PREVIEW_WIDER_FIELDS.items():
        for field, length in fields.items():
            cursor.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN {} TYPE varchar({})").format(
                sql.Identifier(table), sql.Identifier(field), sql.Literal(length)))

    records = {}
    for table in tables:
        info = source.execute("SELECT name, type, pk FROM pragma_table_info(?) ORDER BY cid", [table]).fetchall()
        columns = [field[0] for field in info]
        kinds = [field[1].lower() for field in info]
        primary_key, = [field[0] for field in info if field[2]]
        target_columns = {column.name for column in connection.introspection.get_table_description(cursor, table)}
        if set(columns) != target_columns:
            raise ValueError(f"Column inventory differs for {table}")

        quoted_table = sql.Identifier(table)
        quoted_columns = sql.SQL(", ").join(map(sql.Identifier, columns))
        projection = ", ".join('"' + column.replace('"', '""') + '"' for column in columns)
        sqlite_table = '"' + table.replace('"', '""') + '"'
        rows = [tuple(convert(value, kind) for value, kind in zip(row, kinds))
                for row in source.execute(f"SELECT {projection} FROM {sqlite_table}")]
        cursor.execute(sql.SQL("DELETE FROM {}").format(quoted_table))
        insert = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            quoted_table, quoted_columns, sql.SQL(", ").join(sql.Placeholder() for _ in columns))
        if rows:
            cursor.executemany(insert, rows)
        records[table] = (quoted_columns, primary_key, columns.index(primary_key), rows)

    cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    for table, (columns, key, key_index, expected) in records.items():
        quoted_table = sql.Identifier(table)
        cursor.execute(sql.SQL("SELECT {} FROM {}").format(columns, quoted_table))
        actual = cursor.fetchall()
        if len(actual) != len(expected) or {row[key_index]: row for row in actual} != {row[key_index]: row for row in expected}:
            raise ValueError(f"PostgreSQL values differ from SQLite in {table}")

        cursor.execute("SELECT pg_get_serial_sequence(%s, %s)", [table, key])
        sequence, = cursor.fetchone()
        if sequence:
            max_id = max((row[key_index] for row in actual), default=0)
            cursor.execute("SELECT setval(%s::regclass, %s, %s)", [sequence, max(1, max_id), max_id > 0])

    return len(tables), sum(len(rows) for _, _, _, rows in records.values())


try:
    with closing(sqlite3.connect(Path("/restore.sqlite3").as_uri() + "?mode=ro", uri=True)) as source:
        with transaction.atomic(), connection.cursor() as cursor:
            tables, rows = restore(source, cursor)
except Exception as error:
    code = getattr(getattr(error, "__cause__", None), "sqlstate", None)
    if code:
        raise SystemExit(f"PostgreSQL restore rolled back. SQLSTATE {code}.")
    if isinstance(error, ValueError):
        raise SystemExit(f"PostgreSQL restore rolled back. {error}")
    raise SystemExit(f"PostgreSQL restore rolled back. {type(error).__name__}.")
print(f"Verified {tables} PostgreSQL tables and {rows} rows against SQLite. Foreign keys validated and sequences reset.")
