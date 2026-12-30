# Olympiad portal

## Local backend

From a fresh checkout, use Python 3.13 and run the following once.

```sh
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
mkdir -p .local
cp .env.example .env
python -c 'from django.core.management.utils import get_random_secret_key; print("DJANGO_SECRET_KEY=" + get_random_secret_key())' >> .env
python manage.py migrate
python manage.py runserver
```

Open the login page at `http://127.0.0.1:8000/account/login/`. The example settings use a separate development database in `.local/`. To create a local administrator, run `python manage.py createsuperuser`.

## Education integration

The nine read-only JSON collections under `/api/integrations/v1/` use a separate service token.
Access is disabled by default and independent of the classic and React workflow switches.
See the [integration guide](docs/education-api.md) and [OpenAPI contract](docs/education-api.openapi.yaml).

## React portal

Use Node 22.12 or newer. From the repository root, build the TypeScript frontend before starting or restarting Django.

```sh
npm --prefix frontend ci
npm --prefix frontend run build
python manage.py runserver
```

Open `/account/login/` for sign-in and `/` for the workspace. Django serves the entry document and the existing session cookie authenticates API requests. Enrolled students can open the React calendar at `/notice/calendar/`. The workspace also links to the notice feeds and materials available to the signed-in user. Staff can open Django administration. During development, run `npm --prefix frontend run watch` in another terminal and refresh after edits.

| Screen | React page | Read-only API |
|---|---|---|
| Student notices | `/notice/list/` | `/api/v1/notices/` |
| Teacher notices | `/notice/teacher_list/` | `/api/v1/teacher/notices/` |
| Course materials | `/academic/sessions/` | `/api/v1/materials/` |

On the classic site, staff opening `/` reach `/notice/list/`. A teacher record still takes priority and opens the teacher feed. The React workspace links to the notice feed and Django admin separately. Staff without student enrollments see broadcasts and notices addressed to their own username in the student feed.

Both feeds return 20 notices per page, newest first. Use `?page=2` for the next page. Course and olympiad targets on the same student notice must match a single enrollment. When a non-broadcast notice specifies an individual, only that recipient can see it, even if a group is also selected. Each screen also has a Django fallback at its page URL followed by `classic/`.

Staff can manage courses at `/staff/courses/` and olympiads at `/staff/olympiads/`. The matching API collections are `/api/v1/staff/courses/` and `/api/v1/staff/olympiads/`. Lists support `search` and `page`, and the course list also accepts `semester`. Django checks the model permission for each action and records changes in admin history. A course used as a support course must be unlinked before deletion. Disabling the React portal routes staff to the corresponding Django admin screens.

Staff manage student profiles at `/staff/profiles/` and teacher assignments at `/staff/teachers/`. The API collections are `/api/v1/staff/profiles/` and `/api/v1/staff/teachers/`. To create a profile, POST the student's ten-digit `national_code` and `course`. To create a teacher assignment, POST the teacher’s eleven-digit `mobile_number` and `name`. Send identifiers as strings to preserve leading zeros. Each record can specify an `olympiad`. A login can have multiple course or olympiad memberships. Editing and deleting records preserve the linked login and its password.

The staff API and Django admin match student logins by national code and teacher logins by mobile number. The student Excel importer follows the same rules. Existing passwords and permissions stay unchanged. When no login matches, saving the record creates a non-staff account using the school's legacy initial password policy. New usernames use ASCII digits and retain leading zeros. If the record fails to save, the new account rolls back with it. Review who can add profiles and teachers and the risk of predictable initial passwords before deployment.

Both collections support `search`, `page`, and `olympiad` (use `none` for general memberships). Student profiles also support `course`, `grade`, and `gender`. Course and olympiad choices are available at `choices/`. Contact and school details are available on the individual profile.

### Student profile Excel import

Open `/staff/profiles/`, choose **ورود از اکسل**, and download the workbook template. Staff need both `accounts.add_profile` and `accounts.change_profile`. The classic import uses the same permissions and rules.

Fill in the first worksheet. The required headers are **کد ملی**, **دوره**, **سال**, and **المپیاد**. Multiple enrollments for the same student share one login. The course name and year identify the course and semester. Leave the olympiad cell blank for a general enrollment. Use text cells for identifiers and phone numbers to preserve leading zeros. Numeric identifiers are left-padded to ten digits, and numeric phone numbers to eleven.

The importer creates missing enrollments and updates matching profiles. Blank optional cells preserve stored values. A repeated enrollment in the workbook, an ambiguous database match, or another invalid row rejects the whole upload and reports the Excel row number. Correct the workbook and submit it again.

For API clients, GET `/api/v1/staff/profiles/import/` downloads the template. POST to the same URL with the session CSRF token and a multipart field named `file`. Success returns `created`, `updated`, and `unchanged` counts. A validation failure returns HTTP 400 with `detail` and an `errors` array. The synchronous importer accepts .xlsx workbooks up to 8 MiB, 48 MiB uncompressed, and 5,000 data rows.

Staff publish student notices at `/staff/notices/` and teacher notices at `/staff/teacher/notices/`. Their API collections are `/api/v1/staff/notices/` and `/api/v1/staff/teacher/notices/`. Post notice text, an optional HTTP(S) link, and an explicit audience. For example, `{"text":"زمان کلاس تغییر کرد","audience":{"type":"individual","recipient":"0000000001"}}` addresses one student. Use a ten-digit national code for a student or an eleven-digit mobile number for a teacher. Send identifiers as strings to preserve leading zeros.

Use `{"type":"broadcast"}` for the whole feed or `{"type":"group","olympiad":3}` for an olympiad. Student groups can also specify a course or a course and olympiad together. Each collection exposes group choices at `targets/`. Lists support `page`, `search`, `audience`, and `olympiad`. Student lists also support `course`. PATCH a detail URL with any changed fields. Supplying an audience replaces all previous targets. DELETE removes the notice from the feed.

Staff manage sessions at `/staff/sessions/` and important files at `/staff/important-files/`. The corresponding API collections are `/api/v1/staff/sessions/` and `/api/v1/staff/important-files/`. Each accepts `search`, `page`, `course`, and `olympiad` and exposes group choices at `choices/`. The sessions collection offers paginated teacher choices at `teachers/?olympiad=<id>&search=<name>`. Send a Gregorian `date` or a Jalali `date_jalali` such as `۱۴۰۴/۰۱/۰۱`.

Use multipart POST or PATCH for uploads. The important-file field is `file`. Session attachments are `lecture_note` and `practice`. A PATCH that omits an attachment keeps the stored file. To clear a session attachment, send JSON null or an empty multipart value. Set its corresponding `_not_exist` flag to true for an unavailable attachment or false for a pending upload. New uploads receive unique paths. Replacing or removing a record preserves previously published files on the download host because other records or existing links can still use them.

Run `python manage.py migrate` before using the materials screen. Migration 0019 links an existing gold camp to its support course when both names are unique in the same semester. Staff manage only the name and semester in React, Django admin and the course API. New courses have no link. Edits preserve existing links and reject semester changes that would separate a linked pair. The materials list includes general and matching olympiad files for the student's enrolled courses and their linked support courses. Students without enrollments receive an empty list. Download links continue to use the configured public file host and can be shared once obtained.

The calendar supports a daily agenda, Saturday-first weeks, and Jalali months. Selecting a month cell opens that day's classes. Existing bookmarks using `week` or `jy` and `jm` work, and the classic calendar is available at `/notice/calendar/classic/`. The read-only `GET /api/v1/calendar/?from=2026-03-21&to=2026-03-28` endpoint takes an inclusive start and exclusive end in Tehran dates, up to 42 days. Each event includes its effective date and time, and the series ID and original date identify the occurrence across moves.

### Excel reports in Django admin

Open **جلسات** or **فایل‌های مهم**, set the search, filters and ordering, then choose **خروجی اکسل**. The workbook includes all matching pages. In **تقویم کلاس‌ها**, choose the day, Saturday–Friday week or Jalali month and the class and olympiad filters before downloading. The workbook shows effective occurrences, original dates and status. Cancelled classes have no join link. These read-only downloads require the corresponding staff view or change permission, independently of the React switches.

See [private staff review](docs/staff-preview.md) for a separate, password-protected React site with its own PostgreSQL database and test uploads.

### Release assets and workflow rollback

Build with the lockfile and collect the assets into a directory for this release. Run from the repository root with the Django environment configured.

```sh
npm --prefix frontend ci
npm --prefix frontend run build
export DJANGO_STATIC_ROOT="$PWD/.local/release-static"
python manage.py collectstatic --noinput
DJANGO_REACT_PORTAL=True python manage.py check --deploy --tag staticfiles
```

Include the Django application templates and the collected static directory in the same release. Mount the directory at `DJANGO_STATIC_ROOT` for Django and serve it at `/static/` on the same origin. The `portal/manifest.json` inside it resolves the hashed script, stylesheet, logo, and font. The release runtime can run without Node or `frontend/dist`. Debug-mode development uses the current Vite build.

The portal defaults to React when a built or collected manifest exists. Each of the following settings defaults to `True`. Set an individual flag to `False` and restart the Django processes to serve its classic view. To cut that workflow back over to React, restore `True` and restart. Existing links, signed-in sessions, and API endpoints work in both modes.

| Workflow | Environment setting | Page |
|---|---|---|
| Login | `DJANGO_REACT_LOGIN` | `/account/login/` |
| Workspace navigation | `DJANGO_REACT_WORKSPACE` | `/` |
| Student calendar | `DJANGO_REACT_STUDENT_CALENDAR` | `/notice/calendar/` |
| Student notices | `DJANGO_REACT_STUDENT_NOTICES` | `/notice/list/` |
| Teacher notices | `DJANGO_REACT_TEACHER_NOTICES` | `/notice/teacher_list/` |
| Course materials | `DJANGO_REACT_COURSE_MATERIALS` | `/academic/sessions/` |
| Course management | `DJANGO_REACT_STAFF_COURSES` | `/staff/courses/` |
| Olympiad management | `DJANGO_REACT_STAFF_OLYMPIADS` | `/staff/olympiads/` |
| Course sessions | `DJANGO_REACT_STAFF_SESSIONS` | `/staff/sessions/` |
| Important files | `DJANGO_REACT_STAFF_IMPORTANT_FILES` | `/staff/important-files/` |
| Student profiles and Excel import | `DJANGO_REACT_STAFF_PROFILES` | `/staff/profiles/` |
| Teacher records | `DJANGO_REACT_STAFF_TEACHERS` | `/staff/teachers/` |
| Student notice publishing | `DJANGO_REACT_STAFF_STUDENT_NOTICES` | `/staff/notices/` |
| Teacher notice publishing | `DJANGO_REACT_STAFF_TEACHER_NOTICES` | `/staff/teacher/notices/` |
| Staff calendar and course colors | `DJANGO_REACT_STAFF_CALENDAR` | `/staff/calendar/` |

Keep using the staff page URLs in this table for bookmarks and portal navigation. With a staff switch off, Django temporarily redirects that page to the corresponding admin list, or to the add form for add-only staff. The calendar translates a bookmarked `?date=YYYY-MM-DD` to the same week in the admin calendar. Staff with only course color permissions go directly to color management. To return to React after re-enabling a switch, reopen the staff page URL. Profile imports follow the profile switch. Staff publishing and the audience-facing notice feeds can be switched separately.

With only the login switch off, Django serves the classic sign-in form at the usual URL and honors the same validated `next` destination. With only the workspace switch off, `/` serves a Django menu with the same role- and permission-based destinations as the React workspace. Each destination follows its own switch. With the whole portal off, `/` uses the original role-based landing redirects.

The notice feeds keep the same 20-item pages (for example `?page=2`) and audience rules in both views. In both materials views, staff can read every class with sessions or important files, regardless of student enrollment. Editing still requires model permissions. Other accounts see only their enrolled courses and eligible support courses. `DJANGO_REACT_PORTAL=False` takes precedence over every individual flag. The classic login is also available at `/account/classic/login/`.

### Rehearse all workflow switches

The browser rehearsal exercises all 15 switches at 390px and 1280px. It checks an all-React baseline, turns off each workflow in turn while restoring its predecessor, rolls back all individual switches together, tests the master switch with all individual switches on, and restores React. Each of the 19 stages checks all workflows. A guest signs in through a bookmarked calendar and signs out. Student, teacher, dual-role, and limited-staff sessions stay open across restarts.

**Isolated rehearsal.** With the project Python environment active, run these commands from the repository root.

```sh
npm --prefix frontend ci
npm --prefix frontend run build
(cd frontend && npx playwright install chromium)
npm --prefix frontend run rehearse
```

Set `PYTHON` to the project interpreter if it differs from `python3`. To use an installed Google Chrome, set `REHEARSAL_BROWSER_CHANNEL=chrome` and skip the Chromium download. The runner creates a temporary SQLite database, seeds synthetic accounts, collects and checks release assets, and restarts a private loopback Django server with debug off. A course edit made in classic admin during rollback must retain its ID and updated semester through the final React check. The temporary directory is removed when the command completes.

**Hosted staging rehearsal.** Use a disposable staging instance of the release with its own freshly migrated, empty application database. Build and serve the collected assets as described above. Keep the database, Django signing key and origin stable throughout the exercise.

1. On staging, supply a generated `REHEARSAL_PASSWORD` through the environment and run `python manage.py shell < frontend/rehearsal/seed.py` from the release checkout once. Use that same secret on the browser runner. The fixture creates the four synthetic logins and the records that the browser expects. It refuses to overwrite an existing dataset.
2. From the browser runner, start `npm --prefix frontend run rehearse -- --staging https://your-staging-host` in an interactive terminal. At each prompt, apply the displayed environment changes to staging, restart every Django worker, wait for the instance to be ready, and press Enter. The runner checks the actual origin while keeping the same browser sessions. It creates login sessions and reads fixture records. The course-edit check runs only in the isolated rehearsal.
3. Record the deployed commit, staging origin, date, and the 19 `PASS` lines for sign-off. The checks include visible fixture records in both interfaces, page-two notice bookmarks, the selected calendar week, profile import and course color screens, role-specific workspace links, and denied access for the wrong role. On failure the command exits nonzero. Record the failing stage, restore the last verified flag configuration across the workers, and rerun from the baseline after correcting the issue. The successful final stage leaves the rehearsal instance on React.

## Backend checks

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The tests create synthetic users and enrollments in Django's test database. Upload tests use a temporary directory to exercise the Parspack storage adapter, including failed transfers and retries.

## Deployment configuration

For an existing Nginx server, follow the [HamGit VPS preparation guide](docs/vps-preparation.md) to inventory project directories, clone an isolated release and rehearse the database transfer on loopback.

Before deploying this branch to an existing installation, configure `DJANGO_SECRET_KEY` and the [FTPS settings and private password mount](docs/vps-preparation.md#storage-recovery-and-the-empty-production-target) through the deployment secret store. Coordinate rotation of the previously committed credentials with the deployment owner. Signing-key rotation can invalidate existing sessions and reset links. Verify a new login and an authorized upload after rotation. The public file base URL and remote directory can be overridden with `PARSPACK_PUBLIC_URL` and `PARSPACK_FTP_DIR`.

The default settings use SQLite, log to the console, and accept host and trusted-origin lists through `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`. The [production Compose runbook](docs/production-docker.md) covers the separate PostgreSQL 17, Gunicorn and Caddy stack, single-host HTTPS settings, tests, backups and restoration. It starts with the classic screens. The [migration plan](docs/api-react-migration-plan.md) tracks the remaining data transfer and rollout.

### Local PostgreSQL preview

The local Docker preview listens at `http://127.0.0.1:8017/`. Compose uses the existing `olympiad-phase7-preview` project and its named database and media volumes. Run `docker compose -f compose.preview.yaml up --build -d --wait` to update the application. For a fresh installation, create private files under `.local/docker-preview/`: put `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` in `postgres.env` and a generated `DJANGO_SECRET_KEY` in `backup-runtime.env`. Keep database snapshots and credentials in this Git-ignored directory.
