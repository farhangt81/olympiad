FROM public.ecr.aws/docker/library/node:22-bookworm-slim AS frontend
WORKDIR /app
COPY frontend/package*.json frontend/
RUN npm --prefix frontend ci --no-audit --no-fund
COPY frontend/ frontend/
COPY static_css/ static_css/
RUN npm --prefix frontend run build

FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt 'psycopg[binary]==3.2.12'
COPY manage.py .
COPY academics/ academics/
COPY accounts/ accounts/
COPY base_models/ base_models/
COPY notices/ notices/
COPY olympiad/ olympiad/
COPY templates/ templates/
COPY static_css/ static_css/
COPY frontend/rehearsal/seed.py frontend/rehearsal/seed.py
COPY --from=frontend /app/frontend/dist frontend/dist/
COPY preview/ preview/
ENV DJANGO_SETTINGS_MODULE=preview.settings DJANGO_DEBUG=False DJANGO_REACT_PORTAL=True DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost DJANGO_STATIC_ROOT=/app/collected-static SQLITE_PATH=/data/preview.sqlite3
RUN DJANGO_SECRET_KEY=build-static-assets python manage.py collectstatic --noinput --verbosity 0 && DJANGO_SECRET_KEY=build-static-assets python manage.py check --deploy --tag staticfiles
EXPOSE 8000
ENV DJANGO_SETTINGS_MODULE=preview.postgres_settings
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000", "--noreload"]
