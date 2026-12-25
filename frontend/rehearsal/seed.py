"""Load via manage.py shell into a freshly migrated, disposable rehearsal database."""
import os

from django.contrib.auth.models import Permission, User
from django.db import transaction

from academics.models import Course, ImportantFile, Olympiad, Session
from accounts.models import Profile, Teacher
from notices.models import CourseNotice, CourseNoticeColor, Notice, TeacherNotice


@transaction.atomic
def seed():
    password = os.environ["REHEARSAL_PASSWORD"]
    if not password or any(model.objects.exists() for model in (User, Course, Olympiad, Notice, TeacherNotice, CourseNoticeColor)):
        raise ValueError("Seeding requires a rehearsal password and an empty application database.")

    def account(role, **fields):
        return User.objects.create_user("rehearsal-" + role, password=password, **fields)

    course = Course.objects.create(name="Rehearsal course", semester=1405)
    subject = Olympiad.objects.create(name="Rehearsal olympiad")
    student, dual = account("student"), account("dual")
    for user in (student, dual):
        Profile.objects.create(user=user, first_name=user.username, course=course, olympiad=subject,
                               national_code="0000000001" if user == student else "0000000002")
    teacher = Teacher.objects.create(user=account("teacher"), name="Rehearsal instructor", olympiad=subject)
    Teacher.objects.create(user=dual, name="Dual instructor", olympiad=subject)
    staff = account("staff", is_staff=True)
    for model in (Course, Olympiad, Session, ImportantFile, Profile, Teacher, CourseNotice, CourseNoticeColor, Notice, TeacherNotice):
        staff.user_permissions.add(Permission.objects.get(content_type__app_label=model._meta.app_label,
                                                         codename="view_" + model._meta.model_name))
    staff.user_permissions.add(*Permission.objects.filter(
        codename__in=("add_course", "change_course", "add_profile", "change_profile")
    ))
    CourseNoticeColor.objects.create(course=course, olympiad=subject, bg_color="#123456")
    CourseNotice.objects.create(course=course, olympiad=subject, teacher=teacher, start_date="2026-03-21",
                                starts_at="10:00", ends_at="11:00", topic="Rehearsal class")
    Session.objects.create(course=course, olympiad=subject, teacher=teacher, title="Rehearsal session",
                           date="2026-03-21", number_of_session=1)
    ImportantFile.objects.create(course=course, olympiad=subject, title="Rehearsal worksheet",
                                number_of_file=1, file="files/rehearsal.pdf")
    for model in (Notice, TeacherNotice):
        model.objects.bulk_create([model(text=f"{model.__name__} row {i}", show_to_all=True) for i in range(21)])
    Notice.objects.create(text="Other recipient", user_national_code="0000000099", course=course, show_to_all=False)


seed()
