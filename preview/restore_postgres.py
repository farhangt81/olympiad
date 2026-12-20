"""Compatibility entry point for restoring a migrated preview snapshot."""
from django.core.management import call_command
from django.core.management.base import CommandError

try:
    call_command("import_sqlite_snapshot", "/restore.sqlite3")
except CommandError as error:
    raise SystemExit(str(error)) from None
