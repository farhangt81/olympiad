# Production Docker and PostgreSQL runbook

Use this stack first on a private staging host with disposable data. Starting it creates a fresh database on a new volume. It does not import SQLite or access the preview volumes. Keep the existing site serving users until the [data migration checks](api-react-migration-plan.md#postgresql-and-docker-release-milestones) pass.

## Prepare one release

Use a Docker host with Compose that supports raw environment files and `up --wait`. From a clean checkout, use a unique release tag for each build. Build the web and proxy images together so their React manifest and static files agree. Retain the previous pair for rollback.

1. Copy the templates below once. Keep the private files outside Git and restrict Docker access. People with access to the Docker daemon can read container environment variables. Avoid printing the resolved Compose configuration.

   ```sh
   umask 077
   mkdir -p .local/production
   cp -n deploy/stack.env.example .local/production/stack.env
   cp -n deploy/django.env.example .local/production/django.env
   ```

2. Set `RELEASE` to the release identifier, such as the output of `git rev-parse --short=12 HEAD`. Set `SITE_HOST` to one DNS hostname without a scheme, port or path. Configure DNS and inbound TCP 80 and 443 for Caddy. It obtains and persists the certificate and redirects HTTP to HTTPS. For a local-only rehearsal use `SITE_HOST=localhost`, `WWW_REDIRECT=off`, `HTTP_BIND=127.0.0.1:18017` and `HTTPS_BIND=127.0.0.1:18443`. Open HTTPS directly on the mapped port and trust the local Caddy root only for the test client.
3. Generate independent random values for `POSTGRES_ADMIN_PASSWORD`, `APP_DB_PASSWORD` and `DJANGO_SECRET_KEY`, for example with three separate runs of `openssl rand -hex 48`. Keep the signing key stable across normal upgrades. Set the Parspack credentials in the raw Django environment file for upload tests using separate staging storage. Verify the public download URL and upload directory. A database backup contains file references only.
4. Keep `DJANGO_REACT_PORTAL=False` for the first database rehearsal. Set it to `True` to exercise React and add the [individual workflow switches](../README.md#release-assets-and-workflow-rollback) as needed.
5. In production, set `SITE_HOST=talayiha.school` and `WWW_REDIRECT=on`. Point both DNS names at the public proxy so Caddy can serve a valid certificate for each. The `www` host issues a permanent redirect to the canonical host with the path and query preserved. Django accepts the canonical hostname only. Leave `WWW_REDIRECT=off` on staging unless the staging alias is also configured in DNS.

## Start staging

Use the staging Compose override and separate private configuration files. Keep this project name stable across upgrades so Compose reuses the staging database and certificate volumes. Restrict staging access at the network or proxy layer before importing any school data. Use a separate empty staging project for the synthetic browser rehearsal.

```sh
umask 077
mkdir -p .local/staging
cp -n deploy/staging-stack.env.example .local/staging/stack.env
cp -n deploy/staging-django.env.example .local/staging/django.env
```

Set the staging hostname, release tag and independent secrets before starting the services. The staging override names the project `olympiad-staging`, which gives its database and certificates separate volumes from production. Use a distinct `-p` name and private environment files for any additional staging instance.

```sh
olympiad_staging() {
  docker compose --env-file .local/staging/stack.env \
    -f compose.production.yaml -f compose.staging.yaml "$@"
}
olympiad_staging config --quiet
olympiad_staging build web proxy
olympiad_staging up -d --wait --wait-timeout 180
olympiad_staging ps -a
olympiad_staging exec -T web python manage.py migrate --check
```

PostgreSQL initializes the non-superuser `olympiad_app` role once on an empty volume. To rotate a database password, change it in PostgreSQL and update the corresponding runtime secret together. Editing the environment alone leaves the initialized role unchanged. Only the proxy publishes ports. Gunicorn trusts the proxy’s HTTPS header, so keep port 8000 private. Django applies HSTS to this host for one hour. The release check explicitly excludes W005 and W021 because subdomain-wide HSTS and preload need domain-wide approval.

The one-shot `migrate` service runs deploy checks and migrations before Gunicorn starts. An exit code of zero is expected. On failure inspect `olympiad_staging logs migrate web proxy`. A successful `/health/` requires a query against the migration table. Check the public HTTPS path separately, including `/account/login/`, `/static/style.css`, a bookmarked calendar and its linked assets. For local HTTPS, export the temporary public CA certificate and verify the endpoint.

```sh
olympiad_staging exec -T proxy cat /data/caddy/pki/authorities/local/root.crt > .local/staging/local-ca.crt
curl --fail --cacert .local/staging/local-ca.crt https://localhost:18443/health/
```

For switch-only changes, edit the Django environment file and run `olympiad_staging up -d --no-deps --force-recreate --wait web`. Follow the [hosted browser rehearsal](../README.md#rehearse-all-workflow-switches) on an empty staging dataset. Set `REHEARSAL_PASSWORD` in the private staging Django environment before starting the container, then seed with `olympiad_staging exec -T web python manage.py shell < frontend/rehearsal/seed.py`. Use the same rehearsal password in the browser runner. Never run its seed script against imported school data.

## Run the PostgreSQL tests

On a disposable project only, pre-create the Django test database once. The application role has no cluster-wide database creation privilege. Use the normal [SQLite test commands](../README.md#backend-checks) separately.

```sh
olympiad_staging exec -T db createdb -U postgres -O olympiad_app test_olympiad
olympiad_staging run --rm --no-deps -T -e DJANGO_SETTINGS_MODULE=olympiad.postgres_settings \
  -e DJANGO_REACT_PORTAL=True web python manage.py test --keepdb --noinput
```

## Verify Parspack uploads

Use the [restricted FTPS staging settings](vps-preparation.md#storage-recovery-and-the-empty-production-target). The probe refuses to run against production. The application preserves the production download prefix for files referenced by imported records.

```sh
olympiad_staging exec -T web python manage.py check_parspack_upload
```

The check uploads a uniquely named text file under `files/`, compares the bytes served over HTTPS and removes the FTP probe. It does not create database rows. If cleanup fails, the command prints the probe's relative path. After the probe succeeds, use a staff staging login to upload an important file and session attachment, then download both with an eligible student login. Verify that an unenrolled account has no file link in the materials page.

## Back up and verify a restore

For scheduled production backups, see the [VPS and Mac recovery guide](postgres-backups.md).

Pause staging writes while making and comparing the dump. The check creates a fresh scratch database in the staging PostgreSQL cluster, restores transactionally, compares table contents and sequences, then verifies that Django can connect as the application role and sees the expected migrations. It removes the scratch database and retains the archive. Keep the archive in private storage and use a unique filename.

```sh
umask 077
archive=".local/staging/olympiad-$(date -u +%Y%m%dT%H%M%SZ).dump"
bash deploy/check-postgres-restore.sh "$archive" --env-file .local/staging/stack.env \
  -f compose.production.yaml -f compose.staging.yaml
```

Keep encrypted off-host copies of production backups, role configuration and separately backed-up media. Before cutover, also restore from off-host storage on an isolated PostgreSQL installation with the application role available. Verify logins, downloads and an authorized staff edit on that restored instance. Avoid `down -v` on any persistent project.

## Rehearse the SQLite transfer

Start with a consistent SQLite backup taken with SQLite's backup API. Keep the backup read-only and use a separate writable copy for Django migrations. Both the copy and the PostgreSQL target must have the same migrations applied. The schema allows 11 characters for legacy student identifiers and 12 for legacy profile phone numbers. New account linking and API notice targeting still validate the standard identifier lengths.

On an isolated staging project, start the database and create the PostgreSQL schema. Keep Gunicorn and the proxy stopped until the transfer is verified. In these commands, `snapshot_dir` is an absolute path to a private, writable directory containing the SQLite working copy as `snapshot.sqlite3`. Use the same release image for both migrations.

```sh
olympiad_staging build web
olympiad_staging up --wait db
olympiad_staging run --rm --no-deps -T --user "$(id -u):$(id -g)" \
  -e DJANGO_SETTINGS_MODULE=olympiad.settings -e SQLITE_PATH=/snapshot/snapshot.sqlite3 \
  -v "$snapshot_dir:/snapshot" web python manage.py migrate --noinput
olympiad_staging run --rm --no-deps -T migrate
olympiad_staging run --rm --no-deps -T --user "$(id -u):$(id -g)" \
  -v "$snapshot_dir/snapshot.sqlite3:/tmp/source.sqlite3:ro" \
  web python manage.py import_sqlite_snapshot /tmp/source.sqlite3
```

The importer accepts a fresh target and preserves IDs, text, file paths, auth records and their references. It checks SQLite integrity, both schemas and migration histories, and verifies all copied values and foreign keys before committing. Next PostgreSQL IDs account for both existing rows and the SQLite sequence high-water marks from the migrated copy. Check that the SQLite migration did not lower a sequence high-water mark by comparing `sqlite_sequence` with the original backup. If it did, carry the higher value into the working copy before import. A width error reports the table, field and number of oversize rows. Keep the values intact and review the schema before retrying.

The local backup rehearsal preserved all 37,269 original rows and imported 37,272 rows across 23 tables after Django generated three additional records. The test confirmed the same Parspack PDF URL in the classic materials view and the API response. Keep `PARSPACK_PUBLIC_URL` set to `https://dl.talayiha.ir` for the live site. The storage adapter adds the existing `/talayiha.school/` prefix to stored paths. File contents stay with Parspack.

## Before moving the live database

- Repeat the transfer on a current snapshot in staging. Verify storage including authorized uploads, active credential rotation, backup restoration and the classic workflows before the React rollout.
- Schedule maintenance, freeze writes and repeat the verified transfer with a fresh backup. Keep traffic closed until checks pass. Back up PostgreSQL before later schema changes. Stop the old web and proxy services during incompatible upgrades.
- Roll back a workflow with its flag, or use the previous compatible image pair against the same PostgreSQL volume. Returning to frozen SQLite is safe only before new writes. After new writes, freeze again and reconcile them before changing databases.
