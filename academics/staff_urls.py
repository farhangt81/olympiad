from django.urls import path
from rest_framework.routers import SimpleRouter

from olympiad.staff import staff_page
from .models import Course, Olympiad
from .staff_catalog import StaffCourses, StaffOlympiads

router = SimpleRouter()
router.register("api/v1/staff/courses", StaffCourses, basename="staff-course")
router.register("api/v1/staff/olympiads", StaffOlympiads, basename="staff-olympiad")

urlpatterns = [
    path("staff/courses/", staff_page, {"model": Course, "component": "catalog", "options": {"course": True}}, name="staff_courses"),
    path("staff/olympiads/", staff_page, {"model": Olympiad, "component": "catalog", "options": {"course": False}}, name="staff_olympiads"),
    *router.urls,
]
