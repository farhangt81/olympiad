# Extend the existing classic image. The build context is a small git archive
# with the integration package and these two production-only modules.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
WORKDIR /app
COPY integrations/ integrations/
COPY deploy/education_live/education_settings.py deploy/education_live/education_urls.py ./
ENV DJANGO_SETTINGS_MODULE=education_settings
USER 10001:10001
CMD ["gunicorn", "olympiad.wsgi:application", "--bind=unix:/run/education/api.sock", "--umask=7", "--workers=1", "--threads=3", "--timeout=30", "--no-control-socket", "--error-logfile=-"]
