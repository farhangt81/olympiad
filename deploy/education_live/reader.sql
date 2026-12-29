-- Apply once with psql as the DBA. A pre-existing role is an error, never reused.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '10s';
DO $$
BEGIN
    IF current_database() <> 'olympiad' OR current_user <> 'postgres'
       OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'olympiad_app')
       OR pg_is_in_recovery() THEN
        RAISE EXCEPTION 'Unexpected database or setup role';
    END IF;
END $$;

CREATE ROLE olympiad_education_reader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 6;
ALTER ROLE olympiad_education_reader SET default_transaction_read_only = on;
ALTER ROLE olympiad_education_reader SET statement_timeout = '10s';
ALTER ROLE olympiad_education_reader SET lock_timeout = '2s';
ALTER ROLE olympiad_education_reader SET idle_in_transaction_session_timeout = '15s';
GRANT CONNECT ON DATABASE olympiad TO olympiad_education_reader;
GRANT USAGE ON SCHEMA public TO olympiad_education_reader;
GRANT SELECT (id, is_active) ON public.auth_user TO olympiad_education_reader;
GRANT SELECT (user_id, course_id, olympiad_id) ON public.accounts_profile TO olympiad_education_reader;

-- Explicit lists prevent newly added fields from being inherited by the reader.
GRANT SELECT (id, user_id, name, olympiad_id) ON public.accounts_teacher TO olympiad_education_reader;
GRANT SELECT (id, name, semester, support_course_id) ON public.academics_course TO olympiad_education_reader;
GRANT SELECT (id, name) ON public.academics_olympiad TO olympiad_education_reader;
GRANT SELECT (id, created_at, updated_at, created_by_id, updated_by_id, course_id, olympiad_id,
              number_of_session, title, teacher_id, section, topic, video_status, date, lecture_note,
              lecture_note_not_exist, practice, practice_not_exist)
    ON public.academics_session TO olympiad_education_reader;
GRANT SELECT (id, created_at, updated_at, created_by_id, updated_by_id, course_id, olympiad_id,
              number_of_file, title, file) ON public.academics_importantfile TO olympiad_education_reader;
GRANT SELECT (id, created_at, updated_at, created_by_id, updated_by_id, course_id, olympiad_id,
              topic, start_date, repeat_weekly, repeat_until, starts_at, ends_at,
              teacher_id, number_of_period, course_link)
    ON public.notices_coursenotice TO olympiad_education_reader;
GRANT SELECT (id, created_at, updated_at, created_by_id, updated_by_id, series_id, date)
    ON public.notices_coursenoticeexception TO olympiad_education_reader;
GRANT SELECT (id, created_at, updated_at, created_by_id, updated_by_id, series_id, date,
              topic, starts_at, ends_at, teacher_id, number_of_period, course_link)
    ON public.notices_coursenoticeoverride TO olympiad_education_reader;
GRANT SELECT (id, created_at, updated_at, created_by_id, updated_by_id, series_id, original_date,
              new_date, topic, starts_at, ends_at, teacher_id, number_of_period, course_link)
    ON public.notices_coursenoticemove TO olympiad_education_reader;

DO $$
DECLARE r text := 'olympiad_education_reader';
BEGIN
    IF has_database_privilege(r, 'olympiad', 'CREATE,TEMP')
       OR has_schema_privilege(r, 'public', 'CREATE')
       OR has_column_privilege(r, 'public.auth_user', 'password', 'SELECT')
       OR has_column_privilege(r, 'public.accounts_profile', 'national_code', 'SELECT')
       OR EXISTS (
           SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
           WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
             AND (has_table_privilege(r, c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES')
                  OR has_any_column_privilege(r, c.oid, 'INSERT,UPDATE,REFERENCES'))
       ) THEN
        RAISE EXCEPTION 'Reader inherited unexpected privileges';
    END IF;
END $$;
COMMIT;
