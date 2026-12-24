#!/usr/bin/env bash
# Before maintenance only. Run from a dedicated Git checkout on the VPS.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
fail() { echo "$*" >&2; exit 1; }
for key in DOCKER_HOST DOCKER_CONTEXT COMPOSE_PROFILES COMPOSE_FILE WEB_PORT HTTP_BIND HTTPS_BIND RELEASE SITE_HOST DJANGO_ENV_FILE APP_DB_PASSWORD POSTGRES_ADMIN_PASSWORD; do
  [[ -z "${!key+x}" ]] || fail "Unset $key in this shell before continuing."
done
# Restrict elevation to the Docker client. Snapshot files stay owned by the operator.
docker_cli=(docker)
if ! docker info --format '{{.ServerVersion}}' >/dev/null 2>&1; then
  [[ -x /usr/bin/docker ]] || fail "No working local Docker Engine found."
  docker_cli=(sudo /usr/bin/docker)
  export OLYMPIAD_DOCKER_SUDO=1
  "${docker_cli[@]}" info --format '{{.ServerVersion}}' >/dev/null
fi
release=$(git rev-parse --verify HEAD)
git diff --quiet HEAD -- || fail "Review tracked changes before using this release."
school_stack() {
  local target=$1
  shift
  case "$target" in rehearsal|live) ;; *) return 2 ;; esac
  "${docker_cli[@]}" compose -p "olympiad-pg-$target" --env-file ".local/$target/stack.env" \
    -f compose.production.yaml -f .local/nginx.yaml "$@"
}
check_stack() {
  school_stack "$1" config --format json | python3 -c '
import sys, json
x=json.load(sys.stdin)
target=sys.argv[1]
s=x["services"]
expected="olympiad-pg-"+target
if set(s)!={"db","migrate","web"} or x["name"]!=expected: raise SystemExit("Unexpected active project or services")
if s["web"]["image"] != "olympiad-web:"+sys.argv[2][:12]: raise SystemExit("The checkout and private release tag differ")
if s["db"].get("ports") or x["volumes"]["postgres-data"]["name"]!=expected+"_postgres-data": raise SystemExit("Unexpected database mapping")
p=s["web"]["ports"]
if len(p)!=1 or p[0]["host_ip"]!="127.0.0.1" or str(p[0]["published"])!=("18018" if target=="rehearsal" else "18019"): raise SystemExit("Unexpected web binding")
print(expected,"configuration OK")
' "$1" "$release"
}
fresh_database() {
  local target=$1 names
  names=$("${docker_cli[@]}" volume ls --format '{{.Name}}')
  if grep -Fxq "olympiad-pg-${target}_postgres-data" <<<"$names"; then
    fail "Existing $target volume detected. Stop and inspect. Nothing was reset."
  fi
  school_stack "$target" up -d --wait --wait-timeout 120 db
  school_stack "$target" run --rm --no-deps -T migrate
}
copy_school_database() (
  set -euo pipefail
  umask 077
  target=$1
  case "$target" in rehearsal) ;; *) exit 2 ;; esac
  folder=$(mktemp -d "$PWD/.local/$target/copy.XXXXXXXX")
  mkdir "$folder/work"
  echo "Snapshot directory $folder"
  python3 - "$LIVE_SQLITE" "$folder" <<'PY'
import sqlite3, sys, pathlib, shutil
from contextlib import closing
source = pathlib.Path(sys.argv[1]).resolve(strict=True)
base = pathlib.Path(sys.argv[2])
backup = base / "frozen.sqlite3"
with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src, closing(sqlite3.connect(backup)) as dst:
    src.backup(dst)
    if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or dst.execute("PRAGMA foreign_key_check").fetchone():
        raise SystemExit("SQLite consistency check failed")
    dst.execute("SELECT id FROM django_migrations LIMIT 1").fetchone()
    dst.execute("PRAGMA journal_mode=DELETE").fetchone()
shutil.copyfile(backup, base / "work/snapshot.sqlite3")
backup.chmod(0o400)
PY
  school_stack "$target" run --rm --no-deps -T --user "$(id -u):$(id -g)" \
    -e DJANGO_SETTINGS_MODULE=olympiad.settings -e SQLITE_PATH=/snapshot/snapshot.sqlite3 \
    -v "$folder/work:/snapshot" web python manage.py migrate --noinput
  python3 - "$folder" <<'PY'
import sqlite3, pathlib, sys
from contextlib import closing
base = pathlib.Path(sys.argv[1])
def floors(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return dict(db.execute("SELECT name, seq FROM sqlite_sequence"))
old, new = floors(base/"frozen.sqlite3"), floors(base/"work/snapshot.sqlite3")
if any(new.get(name, -1) < seq for name, seq in old.items()):
    raise SystemExit("Sequence high-water mark fell. Stop and review the working copy.")
PY
  school_stack "$target" run --rm --no-deps -T --user "$(id -u):$(id -g)" \
    -v "$folder/work/snapshot.sqlite3:/tmp/source.sqlite3:ro" \
    web python manage.py import_sqlite_snapshot /tmp/source.sqlite3
  school_stack "$target" run --rm --no-deps -T web python manage.py migrate --check
)
case "${1:-}" in
  init)
    [[ ! -e .local ]] || fail "Private configuration already exists. Skipping initialization."
    python3 - "$release" <<'PY'
from pathlib import Path
import secrets,socket,sys
for port in (18018,18019,18080,18443):
    with socket.socket() as test:
        test.bind(("127.0.0.1",port))
root=Path(".local")
root.mkdir()
(root/"nginx.yaml").write_text("""services:
  web:
    ports:
      - "127.0.0.1:${WEB_PORT:?Set a free loopback port}:8000"
  proxy:
    profiles: ["unused-caddy"]
""")
for env, port, host in [("rehearsal",18018,"localhost"),("live",18019,"talayiha.school")]:
    folder=root/env
    folder.mkdir()
    (folder/"stack.env").write_text(f"""RELEASE={sys.argv[1][:12]}
SITE_HOST={host}
WWW_REDIRECT=off
HTTP_BIND=127.0.0.1:18080
HTTPS_BIND=127.0.0.1:18443
WEB_PORT={port}
DJANGO_ENV_FILE=.local/{env}/django.env
APP_DB_PASSWORD={secrets.token_hex(48)}
POSTGRES_ADMIN_PASSWORD={secrets.token_hex(48)}
""")
    (folder/"django.env").write_text(f"""DJANGO_SECRET_KEY={secrets.token_hex(48)}
DJANGO_REACT_PORTAL=False
PARSPACK_FTP_HOST=
PARSPACK_FTP_USER=
PARSPACK_FTP_PASS=
PARSPACK_REHEARSAL={env == "rehearsal"}
PARSPACK_FTP_DIR=
PARSPACK_PUBLIC_URL=https://dl.talayiha.ir
PARSPACK_PUBLIC_PATH={"olympiad-rehearsal/uploads" if env == "rehearsal" else "talayiha.school"}
""")
PY
    check_stack rehearsal
    check_stack live
    ;;
  build)
    check_stack rehearsal
    check_stack live
    school_stack rehearsal pull db
    school_stack rehearsal --profile unused-caddy build web proxy
    ;;
  rehearse)
    [[ "${2:-}" = /* && -f "$2" && -r "$2" ]] || fail "Supply the readable, absolute path to the live SQLite database."
    LIVE_SQLITE=$2
    check_stack rehearsal
    fresh_database rehearsal
    time copy_school_database rehearsal
    school_stack rehearsal up -d --no-deps --wait --wait-timeout 120 web
    # Caddy is explicitly requested only here and only on loopback.
    school_stack rehearsal --profile unused-caddy up -d --no-deps --wait --wait-timeout 90 proxy
    for attempt in {1..15}; do
      if school_stack rehearsal --profile unused-caddy exec -T proxy cat /data/caddy/pki/authorities/local/root.crt > .local/rehearsal/local-ca.crt; then
        break
      fi
      sleep 1
    done
    [[ -s .local/rehearsal/local-ca.crt ]] || fail "The private TLS certificate was not available."
    curl -fsS --noproxy '*' --retry 5 --retry-connrefused --retry-delay 2 --ipv4 --cacert .local/rehearsal/local-ca.crt https://localhost:18443/health/
    echo
    ;;
  storage)
    check_stack rehearsal
    python3 - <<'PY'
from pathlib import Path
env=dict(s.split("=",1) for s in Path(".local/rehearsal/django.env").read_text().splitlines() if "=" in s and not s.startswith("#"))
if env.get("PARSPACK_REHEARSAL", "").lower() != "true":
    raise SystemExit("Set PARSPACK_REHEARSAL=True for the staging check")
for k in ["FTP_HOST","FTP_USER","FTP_DIR","PUBLIC_URL","PUBLIC_PATH"]:
    if not env.get("PARSPACK_"+k,"").strip(): raise SystemExit("Missing staging Parspack "+k)
from posixpath import normpath
if normpath(env["PARSPACK_FTP_DIR"]) in ("/","/public_html","/public_html/talayiha.school") or normpath("/"+env["PARSPACK_PUBLIC_PATH"].strip("/")) in ("/","/talayiha.school"):
    raise SystemExit("Use isolated staging paths")
PY
    school_stack rehearsal up -d --no-build --force-recreate --no-deps --wait --wait-timeout 90 web
    school_stack rehearsal exec -T web python manage.py check_parspack_upload
    ;;
  restore)
    check_stack rehearsal
    school_stack rehearsal --profile unused-caddy stop proxy web
    bash deploy/check-postgres-restore.sh ".local/rehearsal/verified-$(date -u +%Y%m%dT%H%M%SZ).dump" \
      -p olympiad-pg-rehearsal --env-file .local/rehearsal/stack.env \
      -f compose.production.yaml -f .local/nginx.yaml
    ;;
  live-db)
    check_stack live
    fresh_database live
    school_stack live run --rm --no-deps -T web python manage.py migrate --check
    echo "Live schema prepared. No school records imported, live web service not started."
    ;;
  *) fail 'Choose init, build, rehearse /absolute/path/db.sqlite3, storage, restore or live-db.' ;;
esac
