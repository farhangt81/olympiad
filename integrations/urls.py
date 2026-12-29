from django.urls import path

from .catalog import CourseList, ImportantFileList, MaterialList, OlympiadList, SessionList
from .people import EnrollmentList, StudentList, TeacherList
from .schedule import CalendarView

app_name = "education"
urlpatterns = [
    path("courses/", CourseList.as_view(), name="courses"),
    path("olympiads/", OlympiadList.as_view(), name="olympiads"),
    path("teachers/", TeacherList.as_view(), name="teachers"),
    path("students/", StudentList.as_view(), name="students"),
    path("enrollments/", EnrollmentList.as_view(), name="enrollments"),
    path("calendar/", CalendarView.as_view(), name="calendar"),
    path("sessions/", SessionList.as_view(), name="sessions"),
    path("materials/", MaterialList.as_view(), name="materials"),
    path("important-files/", ImportantFileList.as_view(), name="important-files"),
]
