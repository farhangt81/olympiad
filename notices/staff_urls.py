from django.urls import path
from rest_framework.routers import SimpleRouter

from olympiad.staff import staff_page
from .models import Notice, TeacherNotice
from .staff_publishing import StaffStudentNotices, StaffTeacherNotices

router = SimpleRouter()
router.register("api/v1/staff/notices", StaffStudentNotices, basename="staff-notice")
router.register("api/v1/staff/teacher/notices", StaffTeacherNotices, basename="staff-teachernotice")

urlpatterns = [
    path("staff/notices/", staff_page, {"model": Notice, "component": "publishing", "options": {"teacher": False}},
         name="staff_notices"),
    path("staff/teacher/notices/", staff_page,
         {"model": TeacherNotice, "component": "publishing", "options": {"teacher": True}}, name="staff_teacher_notices"),
    *router.urls,
]
