from django.urls import path
from rest_framework.routers import SimpleRouter

from olympiad.staff import staff_page
from .models import Profile, Teacher
from .staff_records import StaffProfiles, StaffTeachers

router = SimpleRouter()
router.register("api/v1/staff/profiles", StaffProfiles, basename="staff-profile")
router.register("api/v1/staff/teachers", StaffTeachers, basename="staff-teacher")

urlpatterns = [
    path("staff/profiles/", staff_page, {"model": Profile, "component": "records", "options": {"teacher": False}},
         name="staff_profiles"),
    path("staff/teachers/", staff_page, {"model": Teacher, "component": "records", "options": {"teacher": True}},
         name="staff_teachers"),
    *router.urls,
]
