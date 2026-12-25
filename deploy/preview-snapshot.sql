-- Source: psql -XqAt -v ON_ERROR_STOP=1 -U postgres -d olympiad
-- Stream stdout directly into psql -Xq -v ON_ERROR_STOP=1 on a NEW preview DB.
-- The source is read-only. Keep staff and student password hashes and permissions. Exclude live sessions and admin logs.
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT pg_export_snapshot() AS snapshot \gset
\setenv PREVIEW_SNAPSHOT :snapshot
\echo BEGIN;
SELECT $guard$DO $$ BEGIN IF current_database() <> 'olympiad_preview' OR current_user <> 'preview_app' OR to_regclass('public.auth_user') IS NOT NULL THEN RAISE EXCEPTION 'Need a fresh preview database'; END IF; END $$;$guard$;
\! pg_dump -U postgres -d olympiad --no-owner --no-acl --section=pre-data --snapshot="$PREVIEW_SNAPSHOT"
\if :SHELL_ERROR
    DO $$ BEGIN RAISE EXCEPTION 'Preview export failed'; END $$;
\endif
\echo COPY public.auth_user (id, password, last_login, is_superuser, username, first_name, last_name, email, is_staff, is_active, date_joined) FROM stdin;
-- Retain all referenced user IDs, but allow only staff and enrolled students
-- to reuse their sign-in. Inactive users remain inactive.
COPY (
    SELECT u.id, CASE WHEN eligible THEN u.password ELSE '!' END, NULL::timestamptz,
           u.is_superuser, u.username, u.first_name, u.last_name, u.email, u.is_staff,
           u.is_active AND eligible, u.date_joined
    FROM public.auth_user u
    CROSS JOIN LATERAL (
        SELECT u.is_staff OR EXISTS (
            SELECT FROM public.accounts_profile p WHERE p.user_id = u.id
        ) AS eligible
    ) AS audience
) TO STDOUT;
SELECT '\.';
\! pg_dump -U postgres -d olympiad --no-owner --no-acl --section=data --snapshot="$PREVIEW_SNAPSHOT" --exclude-table-data=public.auth_user --exclude-table-data=public.django_session --exclude-table-data=public.django_admin_log
\if :SHELL_ERROR
    DO $$ BEGIN RAISE EXCEPTION 'Preview export failed'; END $$;
\endif
\! pg_dump -U postgres -d olympiad --no-owner --no-acl --section=post-data --snapshot="$PREVIEW_SNAPSHOT"
\if :SHELL_ERROR
    DO $$ BEGIN RAISE EXCEPTION 'Preview export failed'; END $$;
\endif
-- Verify all school records against counts from the same MVCC snapshot.
SELECT format(
    'SELECT format(''DO $guard$ BEGIN IF (SELECT count(*) FROM public.%I) <> %%s THEN RAISE EXCEPTION ''''Preview row count mismatch''''; END IF; END $guard$;'', count(*)) FROM public.%I',
    tablename, tablename
) FROM pg_tables WHERE schemaname = 'public'
AND tablename NOT IN ('django_session', 'django_admin_log')
ORDER BY tablename
\gexec
COMMIT;
\echo COMMIT;
