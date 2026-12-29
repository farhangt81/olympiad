#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# -lt 2 || $1 != *.dump ]]; then
    printf 'Usage: bash deploy/check-postgres-restore.sh NEW_ARCHIVE.dump COMPOSE_OPTIONS...\n' >&2
    exit 2
fi

archive=$1
shift
compose=(docker compose "$@")
if [[ ${OLYMPIAD_DOCKER_SUDO:-0} == 1 ]]; then
    compose=(sudo /usr/bin/docker compose "$@")
fi
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
report_dir=$(mktemp -d)
restore_database="restore_check_$(od -An -N8 -tx1 /dev/urandom | tr -d ' \n')"
restore_created=false

db() {
    "${compose[@]}" exec -T db "$@"
}

cleanup() {
    local status=$?
    if [[ $restore_created == true ]] && ! db dropdb -U postgres "$restore_database"; then
        printf 'Could not remove scratch database %s.\n' "$restore_database" >&2
        status=1
    fi
    rm -f -- "$report_dir/source" "$report_dir/restored"
    rmdir -- "$report_dir"
    return "$status"
}
trap cleanup EXIT

fingerprint() {
    db psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d "$1" < "$script_dir/postgres-fingerprint.sql"
}

fingerprint olympiad > "$report_dir/source"
# Create a new archive exclusively. Never overwrite an existing backup.
(set -o noclobber; db pg_dump -U postgres -d olympiad -Fc > "$archive")
db createdb -U postgres --template=template0 --owner=olympiad_app "$restore_database"
restore_created=true
# Keep the live reader out of this copy even when the archive restores its table grants.
db psql -X -q -v ON_ERROR_STOP=1 -U postgres -d postgres -v scratch="$restore_database" <<'SQL'
REVOKE CONNECT ON DATABASE :"scratch" FROM PUBLIC;
SQL
db pg_restore -U postgres -d "$restore_database" --exit-on-error --single-transaction < "$archive"
fingerprint "$restore_database" > "$report_dir/restored"
if ! cmp -s "$report_dir/source" "$report_dir/restored"; then
    printf 'Restored rows or sequences differ. If staging was accepting writes, pause them and retry with a new archive.\n' >&2
    exit 1
fi

"${compose[@]}" run --rm --no-deps -T -e POSTGRES_DB="$restore_database" web python manage.py migrate --check
printf 'Restore verified. Row counts, row fingerprints, sequence state and Django migrations matched. Archive retained at %s.\n' "$archive"
