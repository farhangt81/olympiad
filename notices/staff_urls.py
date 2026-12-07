from django.urls import path
from rest_framework.routers import SimpleRouter

from olympiad.staff import staff_page
from .models import Notice, TeacherNotice
from .staff_colors import StaffColors
from .staff_publishing import StaffStudentNotices, StaffTeacherNotices
from .staff_schedule import StaffSchedule, staff_calendar

router = SimpleRouter()
router.register("api/v1/staff/notices", StaffStudentNotices, basename="staff-notice")
router.register("api/v1/staff/teacher/notices", StaffTeacherNotices, basename="staff-teachernotice")
router.register("api/v1/staff/calendar/colors", StaffColors, basename="staff-calendar-color")
router.register("api/v1/staff/calendar", StaffSchedule, basename="staff-schedule")

urlpatterns = [
    path("staff/calendar/", staff_calendar, name="staff_calendar"),
    path("staff/notices/", staff_page,
         {"model": Notice, "component": "publishing", "options": {"teacher": False},
          "switch": "REACT_STAFF_STUDENT_NOTICES_ENABLED"}, name="staff_notices"),
    path("staff/teacher/notices/", staff_page,
         {"model": TeacherNotice, "component": "publishing", "options": {"teacher": True},
          "switch": "REACT_STAFF_TEACHER_NOTICES_ENABLED"}, name="staff_teacher_notices"),
    *router.urls,
]
