"""
URL configuration for olympiad project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from academics.materials_api import MaterialsAPI
from notices.feeds_api import NoticeFeedAPI
from notices.calendar_api import StudentCalendarAPI
from accounts import session_api
from accounts.views import landing
from .health import readiness

urlpatterns = [
    path('health/', readiness, name='readiness'),
    path('api/integrations/v1/', include('integrations.urls')),
    path('', include('academics.staff_urls')),
    path('', include('accounts.staff_urls')),
    path('', include('notices.staff_urls')),
    path('api/v1/materials/', MaterialsAPI.as_view(), name='materials_api'),
    path('api/v1/notices/', NoticeFeedAPI.as_view(), name='notice_api'),
    path('api/v1/teacher/notices/', NoticeFeedAPI.as_view(teacher=True), name='teacher_notice_api'),
    path('api/v1/calendar/', StudentCalendarAPI.as_view(), name='calendar_api'),
    path('api/v1/session/', session_api.SessionInfo.as_view(), name='session_info'),
    path('api/v1/session/login/', session_api.SessionLogin.as_view(), name='session_login'),
    path('api/v1/session/logout/', session_api.SessionLogout.as_view(), name='session_logout'),
    path('admin/', admin.site.urls),
    path('', landing, name="home"),
    path('account/', include('accounts.urls')),
    path('notice/', include('notices.urls')),
    path('academic/', include('academics.urls')),
]
