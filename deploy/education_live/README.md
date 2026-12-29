# Production education reader

This Compose project runs one API container on the existing internal database network. The classic site
continues to use its original image and credentials. There is no migration, seed, database service,
host TCP port, browser login, staff interface, upload configuration or public route in this project.
The deployment uses a private Unix socket, a dedicated PostgreSQL login and its own secrets.

## Preparation

Use the approved revision of the integration branch. Build in a private directory outside the release
checkout. Keep the files below outside the image context. Use directory mode 0700 and file mode 0600.

1. Copy `compose.yaml`, `reader.sql` and `verify.py` from this folder. In `image/`, extract only the
   `integrations/` package and `deploy/education_live/{Dockerfile,education_settings.py,education_urls.py}`
   at their repository-relative paths. The container runs as UID 10001, so source files in this context
   need to be readable by that user.
2. Verify the running classic image and its shared models and calendar helpers against the API revision.
   Set `BASE_IMAGE` to that local image tag, `EDUCATION_RELEASE` to the integration revision and `NGINX_GID`
   to the numeric Nginx worker group in `.env`. Check the external network name and DB alias against
   the running live database. Never reuse rehearsal settings.
3. Generate independent random `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` and `EDUCATION_API_ID_KEY`
   in `private.env`. Use 32 random bytes in lowercase hex for the identity key. Retain the identity
   key in private recovery storage. Keep `EDUCATION_API_TOKEN_SHA256=` empty during preparation.
4. Create `/var/lib/olympiad-education-live` with UID 10001, group `NGINX_GID` and mode 2700 while
   private. Validate the Compose configuration with `docker compose config --quiet`, then build
   with `docker compose build api`. Do not print the rendered environment.
5. Confirm the current backup and database volume. Apply `reader.sql` once with psql as the DBA on
   the live `olympiad` database. It creates a new non-login role in a transaction and checks effective
   permissions. Use psql's `\password olympiad_education_reader` to set the password from the protected
   environment. After verifying password setup, enable login for that role. Do not copy the password
   into shell arguments or reuse credentials from the website.
6. Run `docker compose up -d --wait --no-build --pull never api`. Check that no TCP port is published
   and only the live database network is attached. Run
   `docker compose exec -T api python -B - < verify.py`. The process uses an ephemeral in-memory
   test token for its own requests. The serving worker retains its original authentication settings.
   The verifier checks restricted access and reads a small page from every feed without logging content.

## Activation behind ArvanCloud

Keep the public path closed until the CDN connects to the origin over verified HTTPS and the
integration path bypasses caching. Use a fresh production token following the
[API guide](../../docs/education-api.md). Set only its digest in `private.env`, recreate the API service,
and allow the proxy group to access the socket directory with mode 2750. Leave the main website
and database containers running. The API requires the existing ArvanCloud source allowlist and
the `$olympiad_route` map that returns `secure` only for a trusted CDN peer and HTTPS visitor.

1. Back up the current site configuration outside `sites-enabled`. Install the two Nginx snippets
   from this directory in a root-owned `/etc/nginx/olympiad-education/` directory.
2. Include `nginx-http.conf` once at the HTTP level. In the apex server replace the closed
   integration location with an include of `nginx-server.conf`. Leave the WWW redirect,
   certificate challenge, and classic site upstream unchanged. Run `nginx -t` before reloading.
3. Keep the current single API worker. Django limits authenticated requests across all feeds to
   60 per minute using process-local memory. Revisit shared cache configuration before scaling.
   The proxy also limits GETs per source to 60 per minute with 14 excess requests allowed in a
   burst, and all integration traffic to 5 requests per second with a burst allowance of 25.
   A proxy rejection returns HTTP 429 with a two-second retry delay. Respect the server's
   `Retry-After` on all 429s, including Django responses with a longer delay.

Before handing off access, check anonymous and invalid tokens (401), unsupported methods (405),
and authorized GET responses (200) through the CDN. Repeat each authenticated URL anonymously
and expect 401. Check for `Cache-Control: private, no-store`, `X-Cache: BYPASS` and
`X-Education-Origin-Transport: https` on GETs. The integration health path must stay closed.
Verify that login, admin and WWW redirects still work. Share the
[production developer kit](../../docs/education-production/README.md) with the integration team.
The token can read the complete integration feed. Send it separately to the authorized operator
through a private channel.

To disable the service, restore the closed integration location, validate and reload Nginx.
Clear the token digest, stop the API container and return the socket directory to 2700.
Leave the classic web and database services running. Keep the database reader role for existing ACLs.
An administrator can disable new reader sessions with `ALTER ROLE olympiad_education_reader NOLOGIN`.
See [database recovery](../../docs/postgres-backups.md) before restoring into a fresh cluster.
