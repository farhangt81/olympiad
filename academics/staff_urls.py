from django.urls import path
from rest_framework.routers import SimpleRouter

from .models import Course, Olympiad
from .staff_catalog import StaffCourses, StaffOlympiads, catalog_page

router = SimpleRouter()
router.register("api/v1/staff/courses", StaffCourses, basename="staff-course")
router.register("api/v1/staff/olympiads", StaffOlympiads, basename="staff-olympiad")

urlpatterns = [
    path("staff/courses/", catalog_page, {"model": Course}, name="staff_courses"),
    path("staff/olympiads/", catalog_page, {"model": Olympiad}, name="staff_olympiads"),
    *router.urls,
]
