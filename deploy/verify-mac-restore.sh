#!/bin/bash
# Verify one pulled archive in a fresh container on the local Mac. No database network.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
file=${1:?Supply the backup basename including .dump.cms}
[[ "$file" =~ ^olympiad-[0-9]{8}T[0-9]{6}Z\.dump\.cms$ ]] || exit 2
archives="$HOME/Library/Application Support/olympiad-backups/archives"
keys="$HOME/.ssh/olympiad-vps/pg-backup"
openssl=${OPENSSL_BIN:-/opt/homebrew/bin/openssl}
test -x "$openssl" && test -r "$keys/recovery.key" && test -r "$keys/recipient.pem"
test -z "${DOCKER_HOST:-}" || { echo 'Use a local Docker Engine.'; exit 1; }
[[ "$(docker context inspect --format '{{.Endpoints.docker.Host}}')" == unix://* ]] || exit 1
# Decrypt in memory. Fail before pg_restore sees a byte if authentication failed.
python3 -B - "$archives" "$file" "$openssl" "$keys" <<'PY'
import hashlib, pathlib, subprocess, sys
archives, name, openssl, keys = sys.argv[1:]
keys = pathlib.Path(keys)
archive = pathlib.Path(archives) / name
side = archive.with_name(name + ".sha256")
if archive.is_symlink() or side.is_symlink() or not archive.is_file():
    raise SystemExit("Unsafe or missing backup")
digest = hashlib.sha256()
with archive.open("rb") as f:
    for block in iter(lambda: f.read(1024 * 512), b""):
        digest.update(block)
if side.read_text() != f"{digest.hexdigest()}  {name}\n":
    raise SystemExit("Backup checksum mismatch")
plain = subprocess.check_output([openssl, "cms", "-decrypt", "-binary", "-inform", "DER", "-in", archive,
                                 "-recip", keys/"recipient.pem", "-inkey", keys/"recovery.key"])
if not plain.startswith(b"PGDMP"):
    raise SystemExit("Unexpected backup format")
pg = subprocess.check_output([
    "docker","run","--detach","--rm","--network","none","--pull","never",
    "--tmpfs","/var/lib/postgresql/data:rw,nosuid,size=1g","--log-driver","none",
    "-e","POSTGRES_DB=olympiad","postgres:17","bash","-ec",
    'export POSTGRES_PASSWORD="$(head -c 36 /dev/urandom | base64)"; exec docker-entrypoint.sh postgres'
], text=True).strip()
try:
    cmd = ["docker","exec","-i","--user","postgres",pg]
    subprocess.run(cmd + ["bash","-ec",
        'for i in {1..60}; do if pg_isready -q -h 127.0.0.1 -U postgres -d olympiad; then exit 0; fi; sleep 1; done; exit 1'
    ],check=True)
    db = ["-U","postgres","-d","olympiad"]
    sql = cmd + ["psql","-X","-qAt","-v","ON_ERROR_STOP=1"] + db
    # A database dump references cluster roles in ownership and grants.
    subprocess.run(sql + ["-c", "CREATE ROLE olympiad_app NOLOGIN",
                          "-c", "CREATE ROLE olympiad_education_reader NOLOGIN"], check=True)
    restore = subprocess.run(cmd + ["pg_restore","--exit-on-error","--single-transaction"]+db,
                             input=plain, stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if restore.returncode:
        raise SystemExit("Restore failed in the disposable cluster")
    with open("postgres-fingerprint.sql","rb") as f:
        summary = subprocess.check_output(sql,stdin=f)
    if not summary or b"django_migrations|" not in summary:
        raise SystemExit("Missing Django schema")
    print("Isolated restore passed. Table and sequence digest", hashlib.sha256(summary).hexdigest())
finally:
    subprocess.run(["docker","rm","--force",pg],stdout=subprocess.DEVNULL,check=True)
PY
