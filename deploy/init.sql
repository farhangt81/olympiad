-- The official PostgreSQL entrypoint runs this once on a new data volume.
\getenv app_password APP_DB_PASSWORD
CREATE ROLE olympiad_app LOGIN PASSWORD :'app_password';
REVOKE ALL ON DATABASE olympiad FROM PUBLIC;
GRANT CONNECT ON DATABASE olympiad TO olympiad_app;
GRANT USAGE, CREATE ON SCHEMA public TO olympiad_app;
