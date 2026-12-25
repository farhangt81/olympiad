# Olympiad API and React migration plan

Proposed against `main` at `82e14f1`. The target is a Persian, right-to-left React portal for students, teachers, and staff backed by Django REST Framework (DRF). Deliver one working workflow at a time. Each implementation branch should start from the current `dev` and include the API, screen, and tests for that workflow.

## Application structure

- Keep the Django apps, model IDs, migration history, and storage integration. Add API serializers, URL patterns, and views within the app that owns the data. Extract shared queries and business rules from the existing views and admin actions as each screen migrates.
- Add `frontend/` in this repository for React, TypeScript, and Vite. Serve the built assets, Django session endpoints, and `/api/v1/` on the same origin. Route React deep links explicitly so refreshing a calendar link works and unknown API URLs still return an API error.
- Django authenticates the user, checks permissions, computes visible records, validates writes, and records the actor. React handles navigation, forms, Persian labels, Jalali display, overlapping event layout, and loading, empty, and error states. The server supplies effective class dates and times, including reschedules.
- Keep the legacy screens available during rollout. Migrate the project's custom staff screens as product features. Retain the stock Django admin for restricted maintenance such as managing users, groups, and permissions.

## Implementation sequence

| Phase | Deliverable | Acceptance check |
|---|---|---|
| 1. Establish a baseline | Capture current student, teacher, and limited-staff workflows using synthetic records. Add reproducible Python dependencies, environment-based settings, console logging for local runs, and backend checks. Both settings files in the initial commit contain credential literals. Coordinate replacement of deployed values and rotation of any active credentials with the deployment owner. | A clean checkout starts, migrates an empty database, and runs fixture-based tests without a production database, credentials, or FTP connection. |
| 2. Sign-in and navigation | Build the Vite entry point, responsive RTL shell, React sign-in form, role-aware landing page, and logout. Add session inspection and CSRF-protected session login/logout. Keep the existing identity model. Plan a reset or activation flow for accounts provisioned with predictable credentials before exposing new provisioning screens. | Anonymous, student, teacher, dual-role, and limited-staff accounts reach the intended screens. Refresh, keyboard navigation, session expiry, failed login, and logout work on mobile and desktop. |
| 3. Student calendar | Extract occurrence expansion and enrollment filtering from `notices/views.py`. Return one record per visible occurrence for a bounded date range. Build day, Saturday-first week, and Jalali month views. Share calendar calculations with the staff calendar. | Compare old and new results for one-off and weekly classes, inclusive repeat-until dates, exceptions, overrides, and moves into or out of a range. Test a Jalali year boundary, overlapping classes, and a user with no enrollments. |
| 4. Notices and course materials | Build student and teacher notice feeds and the course/session/file screen. Define notice audiences explicitly for broadcasts, individuals, courses, and olympiads. Move the materials filter from `academics/views.py` into a shared query. Represent the existing camp-to-support-course entitlement by stable course references scoped to the semester. | A student sees only eligible materials and notices. No enrollment yields an empty materials list. A teacher sees eligible teacher notices. Missing camp records and duplicate course names across semesters work. File order, availability flags, and links match existing records. |
| 5. Staff records and publishing | Replace custom admin workflows for profiles, teachers, course and olympiad setup, sessions, important files, and notice publishing. Include search, filters, scoped teacher autocomplete, multipart uploads, and Excel import. Extract validation from `accounts/admin.py` and `academics/admin.py`. Define import identity from user and enrollment before handling changed spreadsheet fields. | Per-model permissions cover reads, creates, edits, deletes, uploads, and imports. Preserve leading zeros in identifiers, report bad rows, roll back a failed import, and prevent duplicates on retry. Verify existing file references and upload failure handling. |
| 6. Staff scheduling | Replace the calendar editor in `notices/admin.py`. Implement series creation, course colors, edit or cancel one occurrence, move a class, edit following occurrences, edit all, and delete a series. Preserve the existing behavior for removing a move and restoring the original date. | Each action appears correctly on the student calendar. Multi-record writes are atomic, repeated submissions cannot duplicate a move or split, and conflicting edits produce a recoverable error. Creation and change records identify the staff actor. |
| 7. Cut over and retire legacy screens | Package Vite assets with Django static files. Preserve existing bookmarks, calendar query parameters, and login return URLs. Switch authenticated routes by workflow after staging sign-off. Remove superseded templates, custom admin pages, and duplicate logic after verifying remaining references. | Run role-based browser journeys on mobile and desktop, verify production-style asset loading and direct links, and rehearse switching a workflow back to its legacy view with the same database. |

### Phase 5 progress

The first workflow covers course and olympiad setup. Staff can search, create, edit, and delete records in React under their existing model permissions. Course setup supports semester filtering. Staff edit the name and semester only. Existing support-course links continue to control access to materials and are hidden from staff forms and the catalog API. Django records successful writes in its admin history.

Staff can also publish, retarget, and remove student and teacher notices through React. Each feed uses its own model permissions. Staff can search notices and filter by audience and group. Both reader feeds reflect saved changes immediately.

Staff can manage sessions and important files in React. The API checks model permissions and ordering within each course and olympiad, filters teacher choices by olympiad, and records the staff actor. Multipart upload tests cover same-name replacements, a failure partway through a two-file upload, and database rollback.

Staff can manage student profiles and teacher assignments in React. The single-record API and Django admin forms link each new record to an existing login by national code or teacher mobile number. Membership edits and deletions preserve the linked account.

Phase 5 is implemented locally. The React and classic Excel imports use one transaction per workbook. They match student enrollments by existing login, course (name and semester), and olympiad. The importer reports ambiguous existing enrollments and invalid rows, preserves blank optional fields during updates, and records the staff actor on each change. Retrying an identical successful workbook produces an unchanged count. Production rollout remains separate.

### Phase 6 progress

Staff can open a Saturday-first weekly calendar at `/staff/calendar/`, create a one-off or weekly class with Jalali dates, and edit the details of one occurrence. The staff and student calendars share occurrence expansion. The editor identifies a moved session by its original date, checks for intervening changes, and records the actor in Django admin history. Staff can cancel a single occurrence, move it (including a second move), or restore a moved or cancelled class to the original date and series details. The staff calendar displays cancellations on their original dates. Students see only scheduled occurrences.

The occurrence endpoint accepts `POST /api/v1/staff/calendar/{seriesId}/occurrences/{originalDate}/` with the current staff event’s `version` and an `action` of `cancel`, `move`, or `restore`. A move also requires `new_date_jalali` in year/month/day format. Staff calendar reads can include cancellations with `include_cancelled=1`.

Staff can manage a series from any occurrence. The form loads the series defaults. An edit to this and following classes splits on the selected occurrence’s **original date**, including when the class was moved. Starting on the first date updates the existing series in place. Later cancellations, moves, and overrides follow their original occurrences into the new series. Edits update fields that matched the former defaults and preserve individually different values. Recurrence changes that would drop a saved exception or introduce a conflict with a move return a validation error.

| Series request | Behavior |
|---|---|
| `GET /api/v1/staff/calendar/{id}/` | Read the defaults and a version covering the series and its occurrence changes. |
| `PUT /api/v1/staff/calendar/{id}/` | Update the whole series with the writable series fields and version. |
| `POST /api/v1/staff/calendar/{id}/following/` | Submit the same fields plus the ISO `original_date`. Set `start_date_jalali` to that same date in the Jalali calendar. The response identifies the affected series. |
| `DELETE /api/v1/staff/calendar/{id}/` | Submit the version to delete the selected series and its occurrence records. This requires the model’s delete permission. The React editor asks for explicit confirmation. |

Series edits and splits require the model’s change permission. Writes and audit entries commit together. A stale version returns HTTP 409. Staff can manage course colors from the React calendar with the existing calendar-color model permissions. A course and olympiad color takes precedence over that course’s default. Removing the override restores the course default, and removing the default restores the calendar styling. Classes without a course have their own color scopes. The existing Django admin color records are shared by all calendars.

`/api/v1/staff/calendar/colors/` supports paginated reads and creation. Its `choices/` route supplies the course and olympiad options. Write a six-digit `bg_color` with a leading `#`, a `course` ID (or null for unassigned classes), and an optional `olympiad` ID. To edit or delete a color by ID, send its quoted `version` in the `If-Match` header. HTTP 412 asks the editor to reload after a conflicting change. Successful writes record the staff actor in Django admin history.

Phase 6 is complete locally. Phase 7 covers staging verification and cutover.

### Phase 7 progress

The first cutover workflow packages Vite’s hashed assets and manifest with Django’s `collectstatic`. Django renders the portal from an application template. Release instructions and the static-files deployment check are in the [README](../README.md#release-assets-and-workflow-rollback).

The student calendar can be switched independently with `DJANGO_REACT_STUDENT_CALENDAR`. Its React and classic views share date selection at the existing URL, including older week and Jalali month bookmarks. A local rehearsal served only collected assets with debug disabled. Synthetic student, teacher, and limited-staff sessions followed direct links at desktop and mobile widths. The student session and bookmarked week survived switching the calendar to classic and back on the same database.

Student notices, teacher notices, and course materials each have an independent React switch, documented in the README. Rollback keeps the public page URL, authorization checks and data source for each workflow. Both notice views paginate in the same order and retain page-number bookmarks. A local desktop and mobile rehearsal switched each workflow to classic and back with the same signed-in session and verified the other two pages continued to use React.

Each of the eight staff management screens and the staff calendar editor now has its own switch. The staff entry points select the React page or a permission-appropriate Django admin destination. The calendar preserves the selected week. Excel import follows student profiles, and course color management follows the calendar. A local Chrome rehearsal at 390px and 1280px rolled each screen back individually and returned all nine to React using the same staff sessions and collected assets.

Login and workspace navigation have independent switches at the existing URLs. Django can serve the sign-in form or the workspace menu while individual workflow pages use React. Both workspace implementations use the same permission-filtered destinations. A local Chrome rehearsal exercised all four combinations at 390px and 1280px, followed a staff bookmark through sign-in, and verified signed-in sessions across restarts and sign-out across tabs.

The [staging rehearsal](../README.md#rehearse-all-workflow-switches) covers all 15 workflow switches in one browser run, including mixed modes, whole-portal rollback, and restoration. It can start an isolated release with synthetic data or drive a hosted staging instance while an operator restarts its workers. Hosted staging sign-off, production rollout, and retirement of classic screens remain pending.

## PostgreSQL and Docker release milestones

**Local progress.** Phase 7 and the frontend refinements are integrated into local `dev` at `5c54cb6`. The [production stack](production-docker.md) passed the Django suite on both databases, local HTTPS and static assets, session persistence during rollback, and a synthetic PostgreSQL dump and restore. Django migrations widened four fields to fit legacy values. The supplied SQLite backup was rehearsed on a fresh PostgreSQL 17 volume. The importer verified 37,272 rows across 23 tables after migrating a copy, including all 37,269 original rows and all stored file paths. The sample Parspack PDF URL was verified through both materials views. Hosted staging, upload verification, and live cutover remain open.

The staging Compose configuration uses separate database and certificate volumes. Local tests verified the `www` redirect and the PostgreSQL restore check with synthetic data. The Parspack upload probe passed against test storage. Run it against the isolated Parspack staging directory and complete the hosted workflow rehearsal before cutover.

Start these milestones after the Phase 1 baseline. Rehearse the database change with the legacy UI first so its results can be checked independently of the React rollout. Production cutover and deployment are separate release operations.

1. **Package the site for Docker.** Build a versioned application image with pinned Python dependencies, Gunicorn, console logging, and collected static assets. Once React lands, add a Node build stage for Vite and ship its compiled assets with the release. Use Compose for the web and PostgreSQL services, a private database network, a persistent PostgreSQL volume, runtime secrets, and a reverse proxy for HTTPS and static assets. Exclude SQLite files, backups, local environment files, and private imports from the Docker build context. Run migrations once per release. Gate traffic on database readiness and an application health check. Test direct links, static assets, restart persistence, and backup restoration in staging.
2. **Rehearse the data transfer.** Add a PostgreSQL driver and environment-selected database configuration. Run the Django checks and tests against both backends. Inventory every source table, including auth, groups and permissions, audit logs, sessions, enrollment and schedule records, join tables, and file references. Take a consistent SQLite backup using its backup API, verify integrity, and restore a copy before rehearsal. Create the target schema with Django migrations. Implement a repeatable import into a fresh target that preserves primary keys, foreign keys, leading-zero identifiers, password hashes, timestamps, and stored file paths. Reconcile generated content types and permissions with their references, and explicitly account for tables outside the ORM. Reset PostgreSQL sequences after loading. Retain the source backup and keep file storage accessible.
3. **Prove equivalence.** Compare per-table counts, primary-key sets, and normalized row checksums on the frozen snapshot and the target. Verify all foreign keys and many-to-many links, audit actors, uniqueness constraints, file references, and the next generated IDs. Exercise student login, material retrieval, teacher notices, and a staff edit on staging. Record aggregate results and resolve discrepancies before cutover.
4. **Cut over with a write freeze.** Put all writers in maintenance mode, take the final SQLite snapshot, and repeat the rehearsed import into a clean PostgreSQL target. Run reconciliation and smoke checks, make a PostgreSQL backup, and verify a restore. Switch the Docker application to PostgreSQL before reopening writes. Until then, rollback uses the frozen SQLite database and previous release. After new writes, freeze again and reconcile or replay them before switching databases. Reverting the application image alone must preserve the current database. Retain encrypted backups off-host and test restoration regularly.

## First API contracts

| Proposed route | Contract |
|---|---|
| `GET /api/v1/session/` | Expose authentication status and the minimum identity and capabilities needed for the shell. Bootstrap a CSRF token for the login form. |
| `POST /api/v1/session/login/` and `POST /api/v1/session/logout/` | Use Django authentication and explicit CSRF protection for both actions. Include the current token on subsequent writes after login rotates it. |
| `GET /api/v1/calendar/?from=YYYY-MM-DD&to=YYYY-MM-DD` | Use an inclusive start and exclusive end in the Tehran calendar day. Return ISO dates, local class times, stable series and original occurrence identifiers, effective date, and display fields. Validate the range and enforce enrollment on the server. |
| `GET /api/v1/notices/` and `GET /api/v1/teacher/notices/` | Paginate newest-first with deterministic ordering. Apply audience and role checks before serialization. Omit recipient identifiers from feed responses. |
| `GET /api/v1/materials/` | Group sessions and important files by enrolled course, semester, and relevant olympiad. Return permitted display metadata and download links. Verify storage delivery separately if materials must remain private after someone obtains a link. |
| `/api/v1/staff/…` | Add endpoints per workflow in phases 5 and 6. Validate an explicit set of writable fields, check model and object access, and return field-level errors. Represent scheduling actions explicitly so staff choose the affected occurrence or series. |

## Release decisions

**Future account activation.** Phase 5 uses existing logins for both individual records and spreadsheet import. Before adding account provisioning, agree on a verified delivery channel with the school, start new accounts with unusable passwords, and test single-use, expiring invitations and identity-verified recovery. For accounts created under the old provisioning policy, stage resets by cohort and confirm recovery works before enforcing a password change.

1. **Notice audiences.** For both feeds, a non-broadcast notice with a named recipient is visible only to that recipient. Course and olympiad targets apply when the recipient field is empty. Regression tests cover both the recipient and other members of the selected group.
2. **Course entitlements and imports.** Validate camp mappings and enrollment uniqueness against aggregate counts and duplicate reports before introducing constraints or backfills. Preserve existing records while staff resolve ambiguous matches.
3. **Rollout.** Use synthetic fixtures in CI. In staging, compare eligible record IDs between implementations and investigate differences, including intentional access-control corrections. Back up the database before data migrations and verify restore separately. Keep schema changes backward-compatible through the rollback window.

The migration is complete when students, teachers, and staff can finish the listed workflows through React, the API enforces the same approved rules for lists, detail reads, and writes, and the old product routes lead to their verified replacements.
