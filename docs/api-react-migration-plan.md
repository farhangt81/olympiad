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

1. **Notice audiences.** Confirm the intended result when an individual target and a course or olympiad are both populated. Turn the agreed behavior into tests before migrating the feeds.
2. **Course entitlements and imports.** Validate camp mappings and enrollment uniqueness against aggregate counts and duplicate reports before introducing constraints or backfills. Preserve existing records while staff resolve ambiguous matches.
3. **Rollout.** Use synthetic fixtures in CI. In staging, compare eligible record IDs between implementations and investigate differences, including intentional access-control corrections. Back up the database before data migrations and verify restore separately. Keep schema changes backward-compatible through the rollback window.

The migration is complete when students, teachers, and staff can finish the listed workflows through React, the API enforces the same approved rules for lists, detail reads, and writes, and the old product routes lead to their verified replacements.
