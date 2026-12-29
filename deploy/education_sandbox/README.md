# Standalone education API sandbox

Use a private working directory outside the release checkout, with mode 0700 and a 0077 umask.
The Compose project `olympiad-education-test` has its own internal network and PostgreSQL volume.
Nginx connects through a Unix socket. Neither service publishes a TCP port.
Keep this project separate from production, the migration rehearsal and the staff review.
Never import a school database, staff credentials or storage configuration.

## Files and credentials

Copy `compose.yaml`, `seed.py`, `create_reader.py` and the Nginx templates here. Create a separate
`image/` build context with the sandbox Dockerfile, `sandbox_settings.py`, `sandbox_urls.py`,
`olympiad/settings.py` and the non-test Python modules in `integrations/`, preserving the last
two package paths. Image source files should be readable by the unprivileged container user.
Keep all environment files outside `image/`.

The sandbox image extends the matching release image for dependencies and unchanged project code.
For the first deployment the release base is `89d94a99d596` and the integration revision is
`e4b77714d337`. Check the base again if models or shared query logic change.

Create these private files with mode 0600. Use independent random secrets for each purpose.

| File | Required variables |
|---|---|
| `.env` | `BASE_IMAGE` (local release image with tag), `EDUCATION_RELEASE` (integration revision), `NGINX_GID` (numeric host worker group) |
| `db.env` | `POSTGRES_DB=education_sandbox` and a new `POSTGRES_PASSWORD` for this database only |
| `setup.env` | A new `DJANGO_SECRET_KEY` and `SANDBOX_READER_PASSWORD` for provisioning the reader role |
| `web.env` | Another `DJANGO_SECRET_KEY`, `SITE_HOST`, `POSTGRES_DB=education_sandbox`, `POSTGRES_HOST=sandbox-db`, `POSTGRES_USER=education_reader`, `POSTGRES_PASSWORD` matching the reader, `EDUCATION_API_TOKEN_SHA256` and `EDUCATION_API_ID_KEY` |

Use the [credential instructions](../../docs/education-api.md) for the token digest and stable identity
key. Keep the raw client token outside the server. On the host, create
`/var/lib/olympiad-education-test` with owner UID 10001, group `NGINX_GID` and mode 2750.

## Initialize a new empty volume

Run these commands from the private deployment directory. Confirm the project name and the absence
of an existing data volume before initializing. The initializer uses a setup role, refuses to seed
nonempty school tables, and never opens any uploaded file.

```sh
sandbox_compose() {
    sudo docker compose --env-file .env -p olympiad-education-test -f compose.yaml "$@"
}
sandbox_compose --profile setup config --quiet
sandbox_compose build api
sandbox_compose up -d --wait --no-build sandbox-db
sandbox_compose run --rm --no-deps -T initialize python manage.py migrate --noinput </dev/null
sandbox_compose run --rm --no-deps -T initialize < seed.py
sandbox_compose run --rm --no-deps -T initialize < create_reader.py
sandbox_compose up -d --no-deps --wait --no-build api
```

The dataset includes an inactive student, a duplicate membership, general access, support materials,
four recurring series and three changes in the week starting the Saturday after seeding. Sample
accounts have unusable passwords. The API role can read only the required application tables and
selected account columns. Check the container health, read-only role and socket access before enabling HTTPS.

## Publish and retire

Replace `__HOST__` in the HTTP template with the dedicated hostname. Use a separate Nginx site
and issue a certificate through the challenge webroot. Append the HTTPS template with the same
hostname. Check `nginx -t` before each reload. Test for 401 without a credential, 405 on a write,
404 on admin and 200 with the new token on all nine collections. Verify the calendar changes using
the seeded week. The proxy also limits requests by client IP.

To rotate the token, change only its digest in `web.env` and run
`sandbox_compose up -d --no-deps --no-build --force-recreate --wait api`. An empty digest disables
the API. Check the old token no longer works. For retirement, remove only this Nginx site's link,
test and reload Nginx, then run `sandbox_compose stop`. Retire the matching certificate and
credentials when appropriate. Keep the synthetic volume until it is explicitly discarded.
