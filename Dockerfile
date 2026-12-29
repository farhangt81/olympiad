FROM public.ecr.aws/docker/library/node:22-bookworm-slim AS frontend
WORKDIR /app
COPY frontend/package*.json frontend/
RUN npm --prefix frontend ci --no-audit --no-fund
COPY frontend/ frontend/
COPY static_css/ static_css/
RUN npm --prefix frontend run build

FROM python:3.13-slim AS application
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DJANGO_STATIC_ROOT=/app/collected-static
COPY requirements.txt .
COPY deploy/requirements.txt deploy/
RUN pip install --no-cache-dir --disable-pip-version-check -r deploy/requirements.txt && pip check
COPY manage.py .
COPY academics/ academics/
COPY accounts/ accounts/
COPY base_models/ base_models/
COPY integrations/ integrations/
COPY notices/ notices/
COPY olympiad/ olympiad/
COPY templates/ templates/
COPY static_css/ static_css/

FROM application AS assets
COPY --from=frontend /app/frontend/dist frontend/dist/
RUN export DJANGO_SECRET_KEY=build-static-assets DJANGO_REACT_PORTAL=True && \
    python manage.py collectstatic --noinput --verbosity 0 && \
    python manage.py check --deploy --tag staticfiles

FROM caddy:2-alpine AS proxy
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY deploy/redirects/ /etc/caddy/redirects/
COPY --from=assets /app/collected-static /srv/static/

FROM application AS web
COPY --from=assets /app/collected-static collected-static/
ENV DJANGO_SETTINGS_MODULE=olympiad.production
USER 10001:10001
EXPOSE 8000
CMD ["gunicorn", "olympiad.wsgi:application", "--bind=0.0.0.0:8000", "--workers=3", "--timeout=120", "--no-control-socket", "--error-logfile=-"]
