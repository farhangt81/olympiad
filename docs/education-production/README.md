# Talayiha Education API v1

Use the nine read-only feeds at `https://talayiha.school/api/integrations/v1/` to sync course data and schedule notifications from your own server. **These endpoints read production records.** The examples in the [OpenAPI contract](education-api.openapi.yaml) are fictional.

## First request in Postman

1. Import [the Postman collection](education-api.postman_collection.json) into the desktop app. The collection points to the school’s HTTPS domain.
2. In your local Postman Vault, add a secret named `education_token`. Paste only the raw token received through the private handoff. If configuring allowed domains, restrict it to `talayiha.school`. The collection supplies the `Bearer` prefix.
3. Send **Courses**. Expect HTTP 200 and a JSON object with `count`, `next`, `previous` and `results`. An empty list is valid.
4. Send **Calendar**. It uses today in Tehran through the next six days. For a different range, set both `calendar_from` and `calendar_to` in your local environment. The end date is exclusive.

Each request reads at most five rows by default in Postman. The tests check response status, content type, caching policy, pagination and row fields. Send requests at least 1.1 seconds apart. Keep TLS certificate verification enabled and automatic redirects disabled. Keep all responses private. Avoid saving response examples, exporting histories or sharing screenshots of live data.

## Server requests

Use HTTPS, `GET`, the trailing slash and `Authorization: Bearer <token>`. The token grants access across all nine feeds. Keep it on your server in a secret store. Keep it out of query strings, browser code, bot messages, exported collections and logs. If it leaks, contact the school operator for immediate rotation.

For a quick check with curl, set `EDUCATION_TOKEN_FILE` to the path of a protected, single-line token file. This command prints only the status code. Leave shell tracing disabled.

```sh
(
  set -eu
  : "${EDUCATION_TOKEN_FILE:?Set the path to your private token file}"
  token=$(cat "$EDUCATION_TOKEN_FILE")
  printf 'Authorization: Bearer %s\n' "$token" |
    curl -q --silent --show-error --proto '=https' --header @- \
      --connect-timeout 5 --max-time 30 --output /dev/null --write-out 'HTTP %{http_code}\n' \
      'https://talayiha.school/api/integrations/v1/courses/?page_size=1'
)
```

## Endpoint reference

Append each path to the base URL. All nine accept `page` and `page_size`. The OpenAPI file includes all fields, types and sample responses.

| Path | Data returned | Additional query parameters |
| --- | --- | --- |
| `courses/` | Course name, semester and optional support course | None |
| `olympiads/` | Subject directory | None |
| `teachers/` | Display name, account status, subjects and recorded course associations | None |
| `students/` | Opaque student ID and account status | None |
| `enrollments/` | Distinct memberships, calendar access and material access | `course_id`, `olympiad_id` |
| `calendar/` | Class occurrences by effective date, including moves and cancellations | **Required** `from`, `to`. Optional `course_id`, `olympiad_id` |
| `sessions/` | Numbered lessons, dates, teacher IDs, titles, sections and topics | `course_id`, `olympiad_id`, `from`, `to`, `updated_since` |
| `materials/` | Video, lecture note and practice status for each numbered lesson | Same as `sessions/` |
| `important-files/` | File titles, sequence numbers and attachment presence | `course_id`, `olympiad_id`, `updated_since` |

- Supply each parameter once. Use positive integers with ASCII digits and no leading zeros. Omit `olympiad_id` for all subjects. Use `olympiad_id=none` for general records only.
- Use Gregorian `YYYY-MM-DD` dates in `Asia/Tehran`. Include `from` and exclude `to`. Calendar windows span 1–42 days. The lesson feeds accept either date bound independently.
- For `updated_since`, use an inclusive timestamp such as `2027-01-02T10:00:00Z`. Include seconds and a UTC offset or `Z`. Use up to six fractional digits. Encode a plus sign as `%2B`.

## Sync and notification rules

**Page through a complete data set.** Start at `page=1`. Page size defaults to 100 and ranges from 1 to 200. Follow `next` until it is null. Before attaching credentials, verify that each URL keeps the same HTTPS origin and exact collection path. Disable redirects. Stage all pages and check counts and unique keys before replacing a previous snapshot. Restart inconsistent scans. Preserve the last complete snapshot on failure and pause personal notifications when access data is stale.

**Check student access before sending.** Link each bot account to an independently verified person. Student and teacher IDs are opaque and role-specific. The API provides no bot linking, student names or contact data. Combine each active student's `calendar_scopes` separately from their `material_scopes`. For each notification match both `course_id` and `olympiad_id` exactly against the appropriate set. A null olympiad means general records only. Skip events with a null course. Inactive accounts receive empty scopes. A material scope can include a same-semester support course. Use unfiltered enrollments when rebuilding complete access lists.

**Reconcile the calendar.** Use the occurrence's `teacher_id` for reminders because teacher course lists include historical and substitute assignments. Upsert by occurrence `id`. A moved event keeps its ID and uses the new date and times. A split series can replace future IDs. Remove obsolete reminders after a complete refresh if an event disappears, changes teacher or becomes `cancelled`. Refresh overlapping windows to catch moves into and out of the range. A past event alone cannot confirm attendance or delivery.

**Track content separately.** Join `materials.session_id` to `sessions.id`. Calendar occurrences and numbered lessons have no guaranteed link. Video status is `editing` or `uploaded`. Notes and practices are `attached`, explicitly `unavailable` or `pending`. The feeds report stored metadata only. Download links, publication times, class links and exam data are outside v1.

**Reconcile deletions.** Poll the three feeds supporting `updated_since` with overlapping time bounds and deduplicate by ID. Advance your checkpoint only after a successful sync. Sessions and materials share a lesson update time. Periodically rebuild full snapshots because timestamps can miss deletions or changes to related records. Keep bot requests local to your synchronized data.

## Rate limits and recovery

All nine endpoints share a limit of 60 authenticated requests per minute. The proxy also allows 60 GETs per minute per source IP, including failed authentication, with a burst allowance of 14 extra requests. Queue requests at least 1.1 seconds apart. Respect `Retry-After` and add jitter to the delay when retrying.

| HTTP status | Recommended action |
| --- | --- |
| 400 | Check allowed filters, repeated keys, page size and date bounds. |
| 401 | Check the local secret and Bearer header. If access is revoked, contact the school operator. |
| 403 | Check HTTPS and access policy with the operator. |
| 404 | Verify the exact path and trailing slash. Restart the scan if the page disappeared. |
| 405 | Use GET. |
| 429 | Pause the shared queue for `Retry-After` seconds. If absent, wait 60 seconds. Resume with spacing between requests. |
| 5xx or timeout | Retry with bounded exponential backoff and jitter. Keep the last complete data set. |

Treat non-200 responses as failures even if the body contains HTML or an unfamiliar JSON shape. For support, send the time, path, status and request ID if available. Omit credentials and personal data.
