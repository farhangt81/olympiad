# Build in a dedicated context containing only integrations/, olympiad/settings.py
# and these sandbox modules, on top of the matching parent release.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
WORKDIR /app
COPY integrations/ integrations/
COPY olympiad/settings.py olympiad/settings.py
COPY sandbox_settings.py sandbox_urls.py ./
ENV DJANGO_SETTINGS_MODULE=sandbox_settings
USER 10001:10001
CMD ["gunicorn", "olympiad.wsgi:application", "--bind=unix:/run/education/api.sock", "--umask=7", "--workers=1", "--threads=2", "--timeout=30", "--no-control-socket", "--error-logfile=-"]
