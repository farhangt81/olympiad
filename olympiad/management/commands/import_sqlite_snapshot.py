import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timezone
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction


GENERATED = {"django_migrations", "django_content_type", "auth_permission"}


class SnapshotError(Exception):
    """An import failure whose message contains no source row values."""


def convert(value, kind):
    if value is None:
        return None
    if kind == "bool":
        if value not in (0, 1):
            raise SnapshotError("Invalid SQLite boolean")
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
    from psycopg import sql

    tables = [row[0] for row in source.execute(
        "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]
    if set(tables) != set(connection.introspection.table_names(cursor)):
        raise SnapshotError("Source and target table inventories differ")
    cursor.execute("SET LOCAL lock_timeout = '5s'")
    cursor.execute(sql.SQL("LOCK TABLE {} IN ACCESS EXCLUSIVE MODE").format(
        sql.SQL(", ").join(map(sql.Identifier, tables))))
    if source.execute("PRAGMA foreign_key_check").fetchone():
        raise SnapshotError("SQLite source has foreign-key violations")
    migration_sql = "SELECT app, name FROM django_migrations"
    cursor.execute(migration_sql)
    if set(cursor.fetchall()) != set(source.execute(migration_sql)):
        raise SnapshotError("Source and target migration histories differ")

    cursor.execute("SET CONSTRAINTS ALL DEFERRED")
    for table in sorted(set(tables) - GENERATED):
        cursor.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(sql.Identifier(table)))
        if cursor.fetchone():
            raise SnapshotError(f"Target contains data in {table}. Use a fresh database.")

    cursor.execute("""
        SELECT table_name, column_name, character_maximum_length
        FROM information_schema.columns
        WHERE table_schema = current_schema() AND character_maximum_length IS NOT NULL
    """)
    lengths = {(table, column): limit for table, column, limit in cursor.fetchall()}
    sequence_floors = {}
    if source.execute("SELECT 1 FROM sqlite_schema WHERE name='sqlite_sequence'").fetchone():
        sequence_floors = dict(source.execute("SELECT name, seq FROM sqlite_sequence"))
    records = {}
    for table in tables:
        info = source.execute("SELECT name, type, pk FROM pragma_table_info(?) ORDER BY cid", [table]).fetchall()
        columns = [field[0] for field in info]
        kinds = [field[1].lower() for field in info]
        primary_key, = [field[0] for field in info if field[2]]
        target_columns = {column.name for column in connection.introspection.get_table_description(cursor, table)}
        if set(columns) != target_columns:
            raise SnapshotError(f"Column inventory differs for {table}")

        quoted_table = sql.Identifier(table)
        quoted_columns = sql.SQL(", ").join(map(sql.Identifier, columns))
        projection = ", ".join('"' + column.replace('"', '""') + '"' for column in columns)
        sqlite_table = '"' + table.replace('"', '""') + '"'
        rows = [tuple(convert(value, kind) for value, kind in zip(row, kinds))
                for row in source.execute(f"SELECT {projection} FROM {sqlite_table}")]
        for index, column in enumerate(columns):
            limit = lengths.get((table, column))
            if limit is None:
                continue
            oversized = sum(isinstance(row[index], str) and len(row[index]) > limit for row in rows)
            if oversized:
                raise SnapshotError(f"{table}.{column} exceeds the PostgreSQL length limit ({limit}) in {oversized} rows")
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
            raise SnapshotError(f"PostgreSQL values differ from SQLite in {table}")

        cursor.execute("""
            SELECT ns.nspname, seq.relname
            FROM pg_class AS seq
            JOIN pg_namespace AS ns ON ns.oid = seq.relnamespace
            WHERE seq.oid = pg_get_serial_sequence(%s, %s)::regclass
        """, [table, key])
        sequence = cursor.fetchone()
        if sequence:
            max_id = max((row[key_index] for row in actual), default=0)
            next_id = max(0, max_id, sequence_floors.get(table, 0)) + 1
            name = sql.Identifier(*sequence)
            # RESTART is transactional. A failed transfer also rolls back the sequence changes.
            cursor.execute(sql.SQL("ALTER SEQUENCE {} RESTART WITH {}").format(name, sql.Literal(next_id)))
            cursor.execute(sql.SQL("SELECT last_value, is_called FROM {}").format(name))
            if cursor.fetchone() != (next_id, False):
                raise SnapshotError(f"Next sequence value differs for {table}")

    return len(tables), sum(len(rows) for _, _, _, rows in records.values())


class Command(BaseCommand):
    help = "Copy a migrated SQLite snapshot into a freshly migrated PostgreSQL database and verify each row."
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument("snapshot", type=Path)

    def handle(self, *args, snapshot, **options):
        if connection.vendor != "postgresql":
            raise CommandError("The target must be a fresh PostgreSQL database.")
        try:
            with closing(sqlite3.connect(snapshot.resolve().as_uri() + "?mode=ro", uri=True)) as source:
                source.execute("BEGIN")
                if source.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise SnapshotError("SQLite integrity check failed")
                with transaction.atomic(), connection.cursor() as cursor:
                    tables, rows = restore(source, cursor)
        except SnapshotError as exc:
            raise CommandError(f"Import failed and rolled back. {exc}") from None
        except Exception as exc:
            # Driver errors can contain private row values.
            code = getattr(getattr(exc, "__cause__", None), "sqlstate", None)
            detail = f"SQLSTATE {code}" if code else type(exc).__name__
            raise CommandError(f"Import failed and rolled back. {detail}.") from None
        self.stdout.write(self.style.SUCCESS(
            f"Verified {rows:,} rows across {tables} PostgreSQL tables. "
            "Foreign keys validated and next sequence values verified."
        ))
