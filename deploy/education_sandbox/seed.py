"""Pipe into manage.py shell --no-imports once, after migrating an empty education_sandbox."""
import json
import os
from datetime import time, timedelta
from zoneinfo import ZoneInfo

from django.apps import apps
from django.conf import settings
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group, User
from django.contrib.sessions.models import Session as LoginSession
from django.db import connection, transaction
from django.utils import timezone

from academics.models import Course, ImportantFile, Olympiad, Session
from accounts.models import Profile, Teacher
from notices.models import CourseNotice, CourseNoticeException, CourseNoticeMove, CourseNoticeOverride


def require_empty_sandbox():
    # Check the server's actual database before locking tables or issuing any writes.
    models = [User, Group, LoginSession, LogEntry]
    for label in ("accounts", "academics", "notices"):
        models.extend(apps.get_app_config(label).get_models())
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database()")
        if cursor.fetchone() != ("education_sandbox",):
            raise RuntimeError("The connected database is not the education sandbox.")
        tables = ", ".join(connection.ops.quote_name(model._meta.db_table) for model in models)
        cursor.execute(f"LOCK TABLE {tables} IN SHARE ROW EXCLUSIVE MODE NOWAIT")
    if any(model.objects.exists() for model in models):
        raise RuntimeError("Refusing to seed a nonempty sandbox.")


def seed():
    if (os.environ.get("EDUCATION_SANDBOX_SEED") != "synthetic-only"
            or settings.SETTINGS_MODULE != "olympiad.postgres_settings"
            or connection.vendor != "postgresql"
            or connection.settings_dict["NAME"] != "education_sandbox"):
        raise RuntimeError("An explicitly enabled, disposable PostgreSQL education sandbox is required.")

    with transaction.atomic():
        require_empty_sandbox()
        today = timezone.localdate(timezone=ZoneInfo("Asia/Tehran"))
        saturday = today - timedelta(days=(today.weekday() + 2) % 7)
        previous = saturday - timedelta(weeks=1)
        following = saturday + timedelta(weeks=1)

        support = Course.objects.create(name="رفع اشکال آزمایشی", semester=1405)
        camp = Course.objects.create(name="اردوی آزمایشی", semester=1405, support_course=support)
        math = Olympiad.objects.create(name="ریاضی آزمایشی")
        physics = Olympiad.objects.create(name="فیزیک آزمایشی")

        def account(username, active=True):
            user = User(username=username, is_active=active)
            user.set_unusable_password()
            user.save()
            return user

        first = Teacher.objects.create(user=account("demo-teacher-a"), name="مدرس نمونه الف", olympiad=math)
        second = Teacher.objects.create(user=account("demo-teacher-b"), name="مدرس نمونه ب", olympiad=physics)
        # A duplicate, a multi-scope student, a general-only student and an inactive account.
        for number, scopes in enumerate(((math, math), (physics, None), (None,), (physics,)), 1):
            user = account(f"demo-{number}", active=number != 4)
            for subject in scopes:
                Profile.objects.create(user=user, national_code=user.username, course=camp, olympiad=subject)

        def weekly(course, subject, teacher, day, topic):
            return CourseNotice.objects.create(
                course=course, olympiad=subject, teacher=teacher, topic=topic,
                start_date=previous + timedelta(days=day), repeat_weekly=True,
                starts_at=time(16), ends_at=time(17, 30),
            )

        algebra = weekly(camp, math, first, 0, "جبر")
        mechanics = weekly(camp, physics, second, 2, "مکانیک")
        general = weekly(camp, None, first, 4, "مرور عمومی")
        review = weekly(support, math, first, 5, "رفع اشکال جبر")
        CourseNoticeMove.objects.create(series=algebra, original_date=following,
                                        new_date=following + timedelta(days=1))
        CourseNoticeException.objects.create(series=mechanics, date=following + timedelta(days=2))
        CourseNoticeOverride.objects.create(
            series=general, date=following + timedelta(days=4), teacher=second,
            starts_at=time(18), ends_at=time(19, 30), topic="مرور با استاد جایگزین",
        )

        # Strings are database placeholders. Never upload, download or open a file.
        def lesson(series, **materials):
            Session.objects.create(
                course=series.course, olympiad=series.olympiad, teacher=series.teacher,
                date=series.start_date, number_of_session=1, title=f"جلسه نمونه {series.topic}",
                section="مقدماتی", topic=series.topic, **materials,
            )

        lesson(algebra, video_status=Session.VideoStatus.UPLOADED,
               lecture_note="sandbox/notes.pdf", practice_not_exist=True)
        lesson(mechanics, lecture_note_not_exist=True, practice="sandbox/practice.pdf")
        lesson(general)
        lesson(review, video_status=Session.VideoStatus.UPLOADED)
        ImportantFile.objects.create(course=camp, number_of_file=1, title="راهنمای آزمایشی", file="sandbox/guide.pdf")

        counts = {
            "courses": Course.objects.count(), "olympiads": Olympiad.objects.count(),
            "teachers": Teacher.objects.count(), "students": Profile.objects.values("user_id").distinct().count(),
            "profiles": Profile.objects.count(),
            "enrollments": Profile.objects.values("user_id", "course_id", "olympiad_id").distinct().count(),
            "series": CourseNotice.objects.count(),
            "sessions": Session.objects.count(), "important_files": ImportantFile.objects.count(),
        }
    print(json.dumps(counts))


seed()
