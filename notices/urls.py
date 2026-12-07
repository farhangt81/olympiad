from functools import partial

from django.urls import path
from django.views.decorators.cache import never_cache
from olympiad.content_pages import content_page
from . import views
from .calendar_page import student_calendar
from .feeds import require_feed_role

student_feed = never_cache(views.NoticeView.as_view())
teacher_feed = never_cache(views.TeacherNoticeView.as_view())

urlpatterns = [
    path('list/classic/', student_feed, name='classic_notice'),
    path('teacher_list/classic/', teacher_feed, name='classic_teacher_notice'),
    path('list/', content_page(
        'notices', student_feed, 'classic_notice',
        switch='REACT_STUDENT_NOTICES_ENABLED', role_check=partial(require_feed_role, teacher=False),
    ), name='notice'),
    path('teacher_list/', content_page(
        'teacher-notices', teacher_feed, 'classic_teacher_notice',
        switch='REACT_TEACHER_NOTICES_ENABLED', role_check=partial(require_feed_role, teacher=True),
    ), name='teacher_notice'),
    path('calendar/classic/', views.calendar_view, name='classic_calendar'),
    path('calendar/', student_calendar, name='student_calendar'),
]
