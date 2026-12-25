"""Run via python manage.py shell < /app/staff_preview/provision.py in the preview web container.

Supply PREVIEW_LOGIN and a fresh random PREVIEW_PASSWORD privately for this process.
Set PREVIEW_SEED=1 only for the first login on a freshly migrated database.
"""
import os
from contextlib import ExitStack
from datetime import timedelta

import jdatetime
from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.contrib.auth.models import Permission, User
from django.contrib.auth.password_validation import validate_password
from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.core.management import CommandError
from django.db import connection, transaction
from django.utils import timezone

from academics.models import Course, ImportantFile, Olympiad, Session
from accounts.models import Profile, Teacher
from notices.models import CourseNotice, CourseNoticeColor, Notice, TeacherNotice
from staff_preview.apps import PreviewStorage


MODELS = (Course, Olympiad, Session, ImportantFile, Profile, Teacher,
          CourseNotice, CourseNoticeColor, Notice, TeacherNotice)


def seed_examples(cleanup):
    storage = ImportantFile._meta.get_field("file").storage
    # ParspackDownloadStorage also inherits FileSystemStorage.
    if type(storage) is not PreviewStorage:
        raise CommandError("The preview needs isolated local file storage.")

    today = timezone.localdate()
    course = Course.objects.create(name="کلاس آزمایشی", semester=jdatetime.date.fromgregorian(date=today).year)
    subject = Olympiad.objects.create(name="ریاضی")
    group = {"course": course, "olympiad": subject}
    student = User.objects.create_user(username="0000000000", password=None)
    Profile.objects.create(**group, user=student, national_code=student.username,
                           first_name="دانش‌پژوه", last_name="نمونه")
    teacher = Teacher.objects.create(olympiad=subject, name="مدرس نمونه",
                                     user=User.objects.create_user(username="00000000000", password=None))
    CourseNoticeColor.objects.create(**group, bg_color="#BCD9FA")
    CourseNotice.objects.create(**group, teacher=teacher, topic="هندسه", start_date=today,
                                starts_at="10:00", ends_at="11:00", repeat_weekly=True,
                                repeat_until=today + timedelta(weeks=4))
    Session.objects.create(**group, teacher=teacher, title="آشنایی با هندسه", section="هندسه",
                           topic="مثلث‌ها", number_of_session=1, date=today)
    Notice.objects.create(text="اطلاعیهٔ آزمایشی دانش‌پژوهان", show_to_all=True)
    TeacherNotice.objects.create(text="اطلاعیهٔ آزمایشی استادان", show_to_all=True)
    guide = ImportantFile(**group, title="راهنمای آزمایشی", number_of_file=1)
    guide.file.save("preview-guide.txt", ContentFile("این فایل برای آزمایش دریافت فایل است.\n".encode()), save=False)
    cleanup.callback(storage.delete, guide.file.name)
    guide.save()


def provision():
    if (getattr(settings, "STAFF_PREVIEW", False) is not True or connection.vendor != "postgresql"
            or connection.settings_dict["NAME"] != "olympiad_preview"):
        raise CommandError("This command is restricted to the staff preview database.")
    login = os.environ.pop("PREVIEW_LOGIN", "").strip()
    password = os.environ.pop("PREVIEW_PASSWORD", "")
    seed = os.environ.get("PREVIEW_SEED", "0")
    if not login or len(password) < 20 or seed not in {"0", "1"}:
        raise CommandError("Provide a login, a random password of at least 20 characters and PREVIEW_SEED=0 or 1.")

    with ExitStack() as cleanup:
        with transaction.atomic():
            if seed == "1" and any(model.objects.exists() for model in (User, *MODELS)):
                raise CommandError("Seeding requires an empty preview database.")
            if User.objects.filter(username__iexact=login).exists():
                raise CommandError("The preview login already exists.")
            staff = User(username=login, is_staff=True)
            validate_password(password, user=staff)
            if any(check_password(password, encoded)
                   for encoded in User.objects.filter(is_staff=True).values_list("password", flat=True)):
                raise CommandError("Generate a separate password for this tester.")
            staff.set_password(password)
            staff.full_clean()
            staff.save(force_insert=True)
            permissions = Permission.objects.filter(
                content_type__in=ContentType.objects.get_for_models(*MODELS).values(),
                codename__in=[f"{action}_{model._meta.model_name}" for model in MODELS
                              for action in ("view", "add", "change", "delete")],
            )
            if permissions.count() != 4 * len(MODELS):
                raise CommandError("Check preview migrations and permissions.")
            staff.user_permissions.add(*permissions)
            if seed == "1":
                seed_examples(cleanup)
        cleanup.pop_all()


provision()
