\getenv app_password APP_DB_PASSWORD
CREATE ROLE preview_app LOGIN PASSWORD :'app_password';
REVOKE ALL ON DATABASE olympiad_preview FROM PUBLIC;
GRANT CONNECT ON DATABASE olympiad_preview TO preview_app;
GRANT USAGE, CREATE ON SCHEMA public TO preview_app;
