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

## Backend checks

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The tests create synthetic users and enrollments in Django's test database. File-list tests use stored filenames and require no FTP service.

## Deployment configuration

Before deploying this branch to an existing installation, configure `DJANGO_SECRET_KEY` and the three `PARSPACK_FTP_*` connection values through the deployment secret store. Coordinate rotation of the previously committed credentials with the deployment owner. Signing-key rotation can invalidate existing sessions and reset links. Verify a new login and an authorized upload after rotation. The public file base URL and remote directory can be overridden with `PARSPACK_PUBLIC_URL` and `PARSPACK_FTP_DIR`.

The default settings run with debug disabled, log to the console, and accept host and trusted-origin lists through `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`. The current runtime uses SQLite. The production PostgreSQL cutover and Docker deployment are scheduled in the [migration plan](docs/api-react-migration-plan.md).
