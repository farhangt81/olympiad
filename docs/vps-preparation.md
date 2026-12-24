# HamGit release on a VPS with Nginx

Use this route when Nginx already serves other projects. The current site keeps using its own code, virtual environment, static directory and SQLite file. The two Docker projects use separate databases and private environment files. Production keeps the host Nginx. Caddy is enabled only for the loopback rehearsal.

## Inspect the old deployment first

Run these in the existing SSH session. Check any missing permissions before interpreting the output. Do not share full service environments, private keys or database contents.

```bash
systemctl show gunicorn.service gunicorn_exam.service -p Id -p ActiveState -p User -p FragmentPath -p WorkingDirectory
ls -ld /opt/* /srv/* /var/www/* /etc/nginx/sites-enabled/*
sudo docker compose ls --all
sudo docker volume ls --format '{{.Name}}' | grep '^olympiad-pg-' || true
git --version
```

Record what owns each directory. The old application may depend on several paths. Check the service executable, Nginx aliases, static files, databases, scheduled jobs and backup jobs. A failed service may still have valuable data. Preserve old projects and keep a tested off-host backup before any cutover.

## Clone a private copy

Use the server's own repository access. If needed, register a dedicated read-only deployment key with HamGit. Verify the SSH host key before first use. Never copy a personal private key to the server. Use the same non-root operator for the checkout and all helper commands.

```bash
REPO=git@hamgit.ir:farhangt81/olympiad.git
BRANCH=codex/vps-postgres-release
git ls-remote --exit-code --heads "$REPO" "refs/heads/$BRANCH"
```

Compare the hash against the approved release. Use a fresh, private parent directory and a shallow checkout. Older history contains legacy credential literals. Rotate any credentials that remain in use. The normal checkout permissions inside the private parent allow container users to read the application code and database initialization SQL.

```bash
mkdir -m 700 "$HOME/olympiad-vps" &&
(umask 022; git clone --single-branch --depth 1 --no-tags --branch "$BRANCH" "$REPO" "$HOME/olympiad-vps/release") &&
cd "$HOME/olympiad-vps/release" &&
git rev-parse HEAD
```

Stop if the directory already exists or the hash differs. Do not pull into the old Gunicorn working directory. Reconnect to the new checkout with `cd "$HOME/olympiad-vps/release"`. Review the scripts before running them.

```bash
bash deploy/inspect-vps.sh
```

The inventory reads directory sizes, project markers, service paths and enabled Nginx routes visible to the operator. It skips common private and generated directories, limits traversal depth and does not follow directory symlinks. Review permission errors, other mount points and timers separately. Leave all old directories in place.

## Rehearse while the current site stays online

Verify that Docker Engine, Compose with raw env file support, Python 3 and curl are installed. Check free disk and memory. Ports 18018, 18019, 18080 and 18443 must be available on loopback. Keep them private. Check the Docker host and any existing olympiad-pg volumes before continuing. Run one command at a time and stop on error.

```bash
bash deploy/prepare-vps.sh init
bash deploy/prepare-vps.sh build
```

The helper requests sudo for the Docker CLI when needed. It generates separate credentials under .local/rehearsal and .local/live, sets the image tag from the current commit and keeps the classic screens enabled. Save private configuration securely. Changing the signing key will normally require a new login. Keep the checkout pinned and avoid a default Compose up, which would use different volumes and public ports.

Confirm the active SQLite path with the deployed settings. Run the next command once with the verified absolute path. It creates a private snapshot using SQLite's backup API, migrates a separate copy and imports it into a fresh rehearsal database. The importer validates all rows, references and sequences. Keep the copy private and investigate any failure before attempting another import.

```bash
time bash deploy/prepare-vps.sh rehearse /opt/olympiad/db.sqlite3
```

Expect a verified import of 23 tables and an HTTPS health response of ok. Record the total time. From a separate workstation terminal open a tunnel, replacing USER@HOST with the normal SSH destination.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:19443:127.0.0.1:18443 USER@HOST
```

In another workstation terminal verify the private HTTPS endpoint with the rehearsal CA.

```bash
CHECK_DIR=$(mktemp -d)
scp USER@HOST:olympiad-vps/release/.local/rehearsal/local-ca.crt "$CHECK_DIR/ca.crt"
curl --ipv4 --noproxy '*' -fsS --cacert "$CHECK_DIR/ca.crt" https://localhost:19443/health/
```

Use a separate test browser profile that trusts the rehearsal CA for https://localhost:19443/account/login/. Confirm the login, calendar, notices, access controls, staff editing, static files and existing file downloads with approved test accounts. Keep the live site online. Do not seed an imported database.

## Storage, recovery and the empty production target

Use explicit FTPS on port 21 with the provider hostname whose certificate matches. The web service needs `PARSPACK_FTP_HOST`, `PARSPACK_FTP_USER` and a private password. To mount a password file in the web service alone, merge the following under `services.web` in the private `.local/nginx.yaml` override. The file on the VPS must be readable by the web process (UID 10001, mode 0400) inside a root-only parent directory. Leave `PARSPACK_FTP_PASS` blank. Recreate the web container after rotating a mounted file.

```yaml
environment:
  PARSPACK_FTP_PASS_FILE: /run/secrets/parspack_password
volumes:
  - type: bind
    source: /etc/olympiad-storage/parspack_password
    target: /run/secrets/parspack_password
    read_only: true
    bind:
      create_host_path: false
```

Set `PARSPACK_REHEARSAL=True` in the private rehearsal Django environment, `PARSPACK_FTP_DIR=/domains/<account>.parspack.net/public_html/olympiad-rehearsal/uploads/`, `PARSPACK_PUBLIC_URL=https://dl.talayiha.ir` and `PARSPACK_PUBLIC_PATH=olympiad-rehearsal/uploads`. Replace the account placeholder. Keep the generated signing key. The check uses one temporary file and verifies encrypted upload, HTTPS download and cleanup. Prefer separate provider credentials when available. With a shared account the application limits writes to its rehearsal path, but the account itself still has broader access. New rehearsal names carry a rehearsal prefix. Copied records retain the original download URLs. Do not copy rehearsal rows into production.

```bash
bash deploy/prepare-vps.sh storage
```

Stage static assets in a new directory before stopping the rehearsal web server. The old static path must remain intact.

```bash
STATIC="/var/www/olympiad-static-$(git rev-parse HEAD | cut -c1-12)"
STAGE=$(mktemp -d)
sudo docker compose -p olympiad-pg-rehearsal --env-file .local/rehearsal/stack.env \
  -f compose.production.yaml -f .local/nginx.yaml cp web:/app/collected-static/. "$STAGE/" &&
test -f "$STAGE/style.css" &&
sudo mkdir -m 755 "$STATIC" &&
sudo cp -R "$STAGE/." "$STATIC/" &&
sudo chmod -R a+rX "$STATIC"
```

Close the SSH tunnel. The next step stops only the rehearsal proxy and web service, then checks a PostgreSQL dump against a scratch restore. Keep an encrypted off-host copy and verify independent recovery. Back up uploaded media separately.

```bash
bash deploy/prepare-vps.sh restore
```

For production keep `PARSPACK_REHEARSAL=False`, the provider's absolute directory ending in `public_html/talayiha.school/`, and `PARSPACK_PUBLIC_PATH=talayiha.school`. Keep `DJANGO_REACT_PORTAL=False` for the database cutover. Use the private web-only secret mount and verify the folder without writing test files to production. Set up [encrypted backups](postgres-backups.md). Run the following initialization only for a new target volume.

```bash
bash deploy/prepare-vps.sh live-db
```

Stop here. This prepares a fresh production schema without importing school data, starting a production web service or changing Nginx. Preserve the same checkout, .local files, olympiad-pg-live project name and override for the final switch. Rehearse maintenance and rollback on the actual proxy topology. Confirm TLS forwarding, the www redirect, media alias and upload limits. The final window needs a new snapshot after stopping every SQLite writer. A switch back to frozen SQLite after new PostgreSQL writes would lose changes unless reconciled.
