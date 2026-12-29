# Education integration v1

The education server polls these collections over HTTPS and answers bot requests from its own database.
Use the [OpenAPI 3.0 contract](education-api.openapi.yaml) to generate a client or inspect the response types.
The API reads the existing Django records. It adds no tables, fields or migrations.

The [Postman collection](education-api.postman_collection.json) expects a private environment with
`base_url` (HTTPS origin without a trailing slash) and `education_token` (raw token).
For a synthetic test deployment, see the [sandbox operator notes](../deploy/education_sandbox/README.md).

## Operator setup

The API is off by default. Configure a separate credential pair for each environment. Use a disposable
database with synthetic accounts for testing. The private staff preview contains school data and its
access gateway strips the Authorization header.

1. Generate a random bearer token with `secrets.token_urlsafe(32)` and an independent identity key with
   `secrets.token_hex(32)`. Keep both private. Store the bearer token only on the education server and
   give Django its lowercase SHA-256 digest. The identity key stays on the school server.
2. Set `EDUCATION_API_TOKEN_SHA256` and `EDUCATION_API_ID_KEY` in the private Django environment.
   Both must be distinct 64-character lowercase hex strings. Docker reads the file named by
   `DJANGO_ENV_FILE`. Recreate the web service to load changed environment values.
3. Use a trusted HTTPS origin. Forward the Authorization header, enforce the correct scheme at the
   trusted proxy and bypass shared caches for this path. Keep tokens out of URLs and logs.

For initial setup, this optional example writes two new files under the ignored `.local` directory.
Run it in a private checkout. It refuses to overwrite an existing directory.

```sh
python - <<'PY'
import hashlib, secrets
from pathlib import Path

folder = Path(".local/education-credentials")
folder.mkdir(mode=0o700, parents=True, exist_ok=False)
token = secrets.token_urlsafe(32)
digest = hashlib.sha256(token.encode("ascii")).hexdigest()
(folder / "client.token").write_text(token)
(folder / "django.env").write_text(
    f"EDUCATION_API_TOKEN_SHA256={digest}\nEDUCATION_API_ID_KEY={secrets.token_hex(32)}\n"
)
PY
```

Merge the two settings into the existing private Django environment, preserving other settings.
Transfer only `client.token` to the authorized operator over a private channel and remove the temporary
copies after provisioning. To rotate the token, change only its digest and supply the matching new
token to the client. To revoke access, clear the digest. Reload the web workers in either case.
**Keep the identity key stable.** Changing it breaks existing person and enrollment ID mappings.

## Fetching data

All nine collections accept only GET. Send `Authorization: Bearer <token>` on every request.
The token grants service-wide read access to these collections. Browser sessions grant no access
to them, and the bearer token grants no access to the staff editing APIs.

Example from the education server with `EDUCATION_ORIGIN` set to the HTTPS origin and
`EDUCATION_TOKEN_FILE` set to the path of a protected token file.

```sh
printf 'Authorization: Bearer %s\n' "$(cat "$EDUCATION_TOKEN_FILE")" |
  curl --fail-with-body --silent --show-error --proto '=https' --header @- \
    "$EDUCATION_ORIGIN/api/integrations/v1/calendar/?from=2027-01-02&to=2027-01-09"
```

Each path below follows `/api/integrations/v1/`. The response contains `count`, `next`, `previous`
and `results`. Pages start at 1. The default `page_size` is 100 and the maximum is 200.
Follow `next` only on the same HTTPS origin until it is null. Unknown or repeated parameters are rejected.

| Collection | Meaning | Additional filters |
|---|---|---|
| `courses/` | Class, semester and optional support course | — |
| `olympiads/` | Subject directory | — |
| `teachers/` | One teacher per account with display name, subjects and recorded course associations | — |
| `students/` | One opaque ID and account status per account with a student profile | — |
| `enrollments/` | Distinct course memberships and effective access scopes | `course_id`, `olympiad_id` |
| `calendar/` | Scheduled, moved and cancelled class occurrences | Required `from`, `to` and optional `course_id`, `olympiad_id` |
| `sessions/` | Numbered lessons with date, teacher, title, section and topic | `course_id`, `olympiad_id`, `from`, `to`, `updated_since` |
| `materials/` | Video, lecture note and practice status per lesson | Same as sessions |
| `important-files/` | File titles, sequence numbers and attachment presence | `course_id`, `olympiad_id`, `updated_since` |

Use Gregorian `YYYY-MM-DD` dates in `Asia/Tehran`. The start is inclusive and the end exclusive.
Calendar windows cover 1–42 days. Session and material date bounds are individually optional.
Use `olympiad_id=none` for general records. Omitting that parameter includes all subjects.
Use an offset-aware timestamp for `updated_since`, for example `2027-01-02T10:00:00Z`.
URL-encode any plus sign in an offset as `%2B`. The boundary is inclusive.

## Interpreting access and changes

- Treat all person IDs as opaque. An account with two roles has two different IDs. Student names,
  government identifiers, usernames and phone fields are excluded. A bot needs an independently
  verified mapping before sending personal messages. No linking workflow is provided here.
- A teacher's earliest assignment supplies the display name. Course associations include past
  lessons, series and substitutes. Use the calendar occurrence's effective `teacher_id` for reminders.
- Duplicate enrollment rows produce a single membership. `is_active` reflects the login's enabled
  state. There is no separate per-enrollment expiry in this data. Inactive accounts receive empty
  scopes. Take the union of each student's scopes, matching both course and olympiad exactly.
  A null olympiad means general records only. Materials can include general files and same-semester
  support classes. Calendar access follows the direct enrollment. Unassigned events have no student scope.
- An occurrence keeps its ID through individual moves, cancellations and restorations. Its effective
  date determines which window includes it. A series split can replace future IDs. Remove obsolete
  reminders when a class moves out of the window, disappears, changes teacher or is cancelled.
  A past calendar event does not establish that class was held.
- Join `materials.session_id` to `sessions.id`. The site has no confirmed link between these numbered
  lessons and calendar occurrences. The database can indicate an attachment, an explicit absence
  or a pending upload. No file host request, storage path, direct download URL or classroom URL
  is part of these reads. Publication time and actual download availability remain unknown.
- Import all pages into temporary storage before replacing a local copy. Paging uses live data,
  so restart an incomplete or inconsistent scan. Periodically reconcile complete lists and overlapping
  calendar windows. A timestamp filter alone misses deletions and some related-record changes.
  For sessions and materials the timestamp refers to the same parent lesson. Retrying an import
  should update existing IDs without generating duplicate notifications.

## Errors and limits

| HTTP status | Client action |
|---|---|
| 400 | Check dates, allowed filters, repeated keys and page size. |
| 401 | Check the bearer token with the school operator. |
| 403 | Check HTTPS and trusted proxy configuration. |
| 404 | Check the route and page number, then confirm the integration is enabled. |
| 405 | Use GET. |
| 429 | Wait for the number of seconds in `Retry-After` before retrying. |

Plan for at most 60 authenticated requests per minute across the nine routes. Django throttles
using its cache. The default local-memory cache counts separately per web worker. For a strict
site-wide limit, enforce it at the proxy. Pause personal notifications if access information is stale.

Run `python manage.py test integrations` with the project's normal test settings. The tests use
synthetic records and test-only credentials, so the real integration can stay disabled.
