from django.urls import path
from rest_framework.routers import SimpleRouter

from olympiad.staff import staff_page
from .models import Course, ImportantFile, Olympiad, Session
from .staff_materials import StaffImportantFiles, StaffSessions
from .staff_catalog import StaffCourses, StaffOlympiads

router = SimpleRouter()
router.register("api/v1/staff/courses", StaffCourses, basename="staff-course")
router.register("api/v1/staff/olympiads", StaffOlympiads, basename="staff-olympiad")

router.register("api/v1/staff/sessions", StaffSessions, basename="staff-session")
router.register("api/v1/staff/important-files", StaffImportantFiles, basename="staff-importantfile")

urlpatterns = [
    path("staff/sessions/", staff_page, {"model": Session, "component": "staff_materials", "options": {"sessions": True}},
         name="staff_sessions"),
    path("staff/important-files/", staff_page,
         {"model": ImportantFile, "component": "staff_materials", "options": {"sessions": False}}, name="staff_important_files"),
    path("staff/courses/", staff_page, {"model": Course, "component": "catalog", "options": {"course": True}}, name="staff_courses"),
    path("staff/olympiads/", staff_page, {"model": Olympiad, "component": "catalog", "options": {"course": False}}, name="staff_olympiads"),
    *router.urls,
]
