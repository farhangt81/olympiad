from django.conf import settings
from django.urls import reverse

from academics.models import Course, ImportantFile, Olympiad, Session
from notices.models import CourseNotice, CourseNoticeColor, Notice, TeacherNotice
from olympiad.staff import capabilities
from .models import Profile, Teacher


def workspace_navigation(user):
    if not user.is_authenticated:
        return []
    links = []
    if user.teacher.exists():
        links.append(("teacher_notice", "اطلاعیه‌های اساتید"))
    enrolled = user.profile.exists()
    if enrolled:
        links.extend([
            ("notice", "اطلاعیه‌های دانش‌پژوهان"),
            ("student_calendar", "برنامهٔ کلاسی"),
        ])
    elif user.is_staff:
        links.append(("notice", "اطلاعیه‌ها"))
    if enrolled or user.is_staff:
        links.append(("sessions", "جلسات و منابع آموزشی"))
    if user.is_staff:
        if settings.REACT_PORTAL_ENABLED:
            for model, route, label in [(Course, "staff_courses", "مدیریت کلاس‌ها"),
                                        (Olympiad, "staff_olympiads", "مدیریت المپیادها"),
                                        (CourseNotice, "staff_calendar", "تقویم کلاس‌ها"),
                                        (Session, "staff_sessions", "مدیریت جلسات"),
                                        (ImportantFile, "staff_important_files", "مدیریت فایل‌های مهم"),
                                        (Profile, "staff_profiles", "پرونده‌های دانش‌پژوهان"),
                                        (Teacher, "staff_teachers", "پرونده‌های اساتید"),
                                        (Notice, "staff_notices", "انتشار اطلاعیه‌های دانش‌پژوهان"),
                                        (TeacherNotice, "staff_teacher_notices", "انتشار اطلاعیه‌های اساتید")]:
                rights = capabilities(user, model)
                if model is CourseNotice and not (rights["view"] or rights["add"]):
                    rights = capabilities(user, CourseNoticeColor)
                if rights["view"] or rights["add"]:
                    links.append((route, label))
        links.append(("admin:index", "مدیریت سامانه"))
    if not links:
        links.append(("notice", "اطلاعیه‌ها"))
    return [{"label": label, "href": reverse(name)} for name, label in links]
