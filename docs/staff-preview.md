# Private staff review

Run the preview as its own Compose project. The classic site and the migration rehearsal stay on their own networks and volumes. The preview has its own secret, host-only cookies, PostgreSQL role and writable uploads volume. Only its access gateway listens on the host, at `127.0.0.1:18020`. Its web and database services run on an internal network. Outgoing Django mail is disabled.

Use a separate hostname with a valid TLS certificate. Redirect HTTP to HTTPS, apart from certificate challenges. Forward only that hostname to the loopback gateway, preserve the Host header, disable caching, and leave the browser Authorization header intact for the gateway. Never forward a public route directly to the web container. Both React and Django admin label the site as a test environment.

## Prepare a fresh review

1. Use a matching pair of `olympiad-web` and `olympiad-proxy` images and PostgreSQL 17. Start from the release directory with a fresh `.local/staff-preview` folder to be created by the script. Supply the actual hostname and image tag to `deploy/prepare-staff-preview.sh HOST TAG`. This creates local-only credentials and a separate access password. It refuses to overwrite an existing folder.
2. Keep the same Compose project and files for every command in that directory. The regular staff preview uses the command below. An installation with an additional preview overlay must include its extra `-f` argument every time.

```bash
staff_preview() {
    sudo docker compose -p olympiad-staff-preview \
        --env-file .local/staff-preview/stack.env \
        -f compose.staff-preview.yaml "$@"
}
staff_preview up -d --wait --no-build --pull never preview-db
```

3. Choose one data source.
   - For synthetic data, start the stack in step 4, then run `deploy/staff-tester.sh trial-editor --seed` once. The test password goes into a protected local file. The starter records include a class, scheduled series, session and downloadable sample.
   - For an authorized private copy, use an empty preview database before the first migration. The shell function `live_compose` below must point at the verified live PostgreSQL project. Check the two database container IDs and volumes differ. The snapshot stream contains personal data and password hashes. Keep it entirely on the VPS, with tracing off, and never print, save or forward the stream. The source command runs in the PostgreSQL 17 container with its local socket.

```bash
set -euo pipefail
test -n "$(live_compose ps -q db)"
test -n "$(staff_preview ps -q preview-db)"
test "$(live_compose ps -q db)" != "$(staff_preview ps -q preview-db)"
test -z "$(staff_preview ps -q web)"
live_compose exec -T db psql -XqAt -v ON_ERROR_STOP=1 -v VERBOSITY=terse -U postgres -d olympiad \
    < deploy/preview-snapshot.sql |
    staff_preview exec -T preview-db psql -Xq -v ON_ERROR_STOP=1 -v VERBOSITY=terse \
        -U preview_app -d olympiad_preview >/dev/null
staff_preview exec -T preview-db psql -XqAt -U preview_app -d olympiad_preview \
    -c 'SELECT count(*) FROM auth_user WHERE is_staff AND is_active'
```

The snapshot checks row counts inside a single destination transaction. It retains active staff and enrolled students' sign-ins and permissions. Inactive users remain inactive. Other accounts retain their IDs for school records and get unusable passwords. The copy excludes sessions and admin history. Verify staff counts and zero sessions before opening access. The live and preview databases never sync. Revoke access separately in both places when needed.

4. Start with `staff_preview up -d --wait --no-build --pull never`. Verify HTTPS returns 401 for anonymous page, static, media and API requests. The browser prompt uses `review` and the separate password in `.local/staff-preview/gate-password`. Share it privately only with authorized reviewers. School sign-in follows. Check staff permissions, the test banner, filtered Excel exports and an upload. Existing file links resolve to Parspack. New files are stored under `review/files/` in preview storage, with downloads restricted to the applicable staff permission. Keep Parspack credentials out of this project.

## End a review

Remove only the preview virtual host from the enabled sites, validate Nginx, then reload it. Retire the corresponding certificate renewal if the hostname is being retired. Use `staff_preview stop` to stop the stack. The database, uploads and credentials remain sensitive after shutdown. Arrange their removal separately when the review is complete. Never merge test data or passwords into production.
