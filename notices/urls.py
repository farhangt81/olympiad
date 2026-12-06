from django.urls import path
from . import views
from .calendar_page import student_calendar

urlpatterns = [
    path('list/', views.NoticeView.as_view(), name='notice'),
    path('teacher_list/', views.TeacherNoticeView.as_view(), name="teacher_notice"),
    path('calendar/classic/', views.calendar_view, name='classic_calendar'),
    path('calendar/', student_calendar, name="student_calendar")
]
