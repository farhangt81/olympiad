from django.urls import path
from . import views

urlpatterns = [
    path('list/', views.NoticeView.as_view(), name='notice'),
    path('teacher_list/', views.TeacherNoticeView.as_view(), name="teacher_notice"),
    path('calendar/', views.calendar_view, name="student_calendar")
]
