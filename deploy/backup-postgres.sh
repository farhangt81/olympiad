#!/bin/bash
# Installed root-owned. Only the public recovery certificate belongs on the VPS.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin LC_ALL=C
readonly out=/var/backups/olympiad-postgres
readonly cert=/etc/olympiad-backup/recipient.pem
readonly run=/run/olympiad-pg-backup
export DOCKER_CONFIG="$run"
docker_local() { /usr/bin/docker --host unix:///var/run/docker.sock "$@"; }
fail() { printf 'PostgreSQL backup failed: %s\n' "$*" >&2; exit 1; }

exec 9>"$run/lock"
flock -n 9 || fail 'another job is running'
test -d "$out" && test ! -L "$out" || fail 'check destination'
openssl x509 -in "$cert" -noout -checkend 0 >/dev/null || fail 'check recipient certificate'

db=$(docker_local ps -q --filter label=com.docker.compose.project=olympiad-pg-live --filter label=com.docker.compose.service=db)
[[ "$db" =~ ^[0-9a-f]{12,64}$ ]] || fail 'expected exactly one running production database'
volume=$(docker_local inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}' "$db")
[[ "$volume" == olympiad-pg-live_postgres-data ]] || fail 'wrong database volume'

stamp=$(date -u +%Y%m%dT%H%M%SZ)
name="olympiad-$stamp.dump.cms"
work=$(mktemp -d "$run/source.XXXXXXXX")
publish=$(mktemp -d "$out/.incomplete.XXXXXXXX")
cleanup() {
    rm -f -- "$work/olympiad.dump" "$publish/$name" "$publish/$name.sha256"
    rmdir -- "$work" "$publish"
}
trap cleanup EXIT
# The plaintext archive stays in /run (tmpfs). No credentials in arguments.
docker_local exec --user postgres "$db" pg_dump --no-password -U postgres -d olympiad \
    --format=custom --lock-wait-timeout=15s > "$work/olympiad.dump"
test -s "$work/olympiad.dump" || fail 'empty dump'
docker_local exec -i --user postgres "$db" pg_restore --exit-on-error --file=/dev/null < "$work/olympiad.dump"
openssl cms -encrypt -binary -outform DER -aes-256-gcm -in "$work/olympiad.dump" \
    -out "$publish/$name" -recip "$cert" -keyopt rsa_padding_mode:oaep -keyopt rsa_oaep_md:sha256
test -s "$publish/$name" || fail 'empty ciphertext'
(cd "$publish" && sha256sum "$name" > "$name.sha256")
chgrp ubuntu "$publish/$name" "$publish/$name.sha256"
chmod 0640 "$publish/$name" "$publish/$name.sha256"
# Atomic publication without replacing a previous successful backup. The checksum is the ready marker.
ln "$publish/$name" "$out/$name"
ln "$publish/$name.sha256" "$out/$name.sha256"
printf 'Encrypted and verified PostgreSQL dump %s\n' "$name"
# Prune only complete pairs made by this job after a new successful backup.
# Keep at least the last seven even after a long interruption.
python3 -I -B - "$out" <<'PY'
from pathlib import Path
import re, sys, time
directory = Path(sys.argv[1])
pairs = sorted((p for p in directory.iterdir()
                if re.fullmatch(r"olympiad-[0-9]{8}T[0-9]{6}Z\.dump\.cms", p.name)
                and p.is_file() and not p.is_symlink() and Path(str(p)+".sha256").is_file()))
for archive in pairs[:-7]:
    if archive.stat().st_mtime < time.time() - 30 * 86400:
        Path(str(archive)+".sha256").unlink()
        archive.unlink()
PY
