from django.contrib.auth import login, logout
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm
from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView
from academics.models import Course, ImportantFile, Olympiad, Session
from notices.models import CourseNotice, CourseNoticeColor, Notice, TeacherNotice
from olympiad.staff import capabilities
from .models import Profile, Teacher


def session_data(request):
    user = request.user
    links = []
    if user.is_authenticated:
        if user.teacher.exists():
            links.append(("teacher_notice", "اطلاعیه‌های اساتید"))
        if user.profile.exists():
            links.extend([
                ("notice", "اطلاعیه‌های دانش‌پژوهان"),
                ("student_calendar", "برنامهٔ کلاسی"),
                ("sessions", "جلسات و منابع آموزشی"),
            ])
        if user.is_staff:
            if settings.REACT_PORTAL_ENABLED:
                for model, route, label in [(Course, "staff_courses", "مدیریت کلاس‌ها"),
                                            (Olympiad, "staff_olympiads", "مدیریت المپیادها"),
                                            (CourseNotice, "staff_calendar", "تقویم کلاس‌ها"),
                                            (Session, "staff_sessions", "مدیریت جلسات"),
                                            (ImportantFile, "staff_important_files", "مدیریت فایل‌های مهم"),
                                            (Profile, "staff_profiles", "پرونده‌های دانش‌پژوهان"),
                                            (Teacher, "staff_teachers", "پرونده‌های اساتید"),
                                            (Notice, "staff_notices", "انتشار اطلاعیه‌های دانش‌پژوهان"),
                                            (TeacherNotice, "staff_teacher_notices", "انتشار اطلاعیه‌های اساتید")]:
                    rights = capabilities(user, model)
                    if model is CourseNotice and not (rights["view"] or rights["add"]):
                        rights = capabilities(user, CourseNoticeColor)
                    if rights["view"] or rights["add"]:
                        links.append((route, label))
            links.append(("admin:index", "مدیریت سامانه"))
        if not links:
            links.append(("notice", "اطلاعیه‌ها"))
    return {
        "authenticated": user.is_authenticated,
        "csrfToken": get_token(request),
        "navigation": [{"label": label, "href": reverse(name)} for name, label in links],
    }


@method_decorator(never_cache, name="dispatch")
@method_decorator(csrf_protect, name="dispatch")
class SessionEndpoint(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]
    parser_classes = [JSONParser]


class SessionInfo(SessionEndpoint):
    def get(self, request):
        return Response(session_data(request))


class Credentials(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(trim_whitespace=False, write_only=True)


class SessionLogin(SessionEndpoint):
    def post(self, request):
        credentials = Credentials(data=request.data)
        credentials.is_valid(raise_exception=True)
        form = AuthenticationForm(request=request, data=credentials.validated_data)
        if not form.is_valid():
            return Response({"detail": "نام کاربری یا رمز عبور صحیح نیست."}, status=400)
        login(request, form.get_user())
        return Response(session_data(request))


class SessionLogout(SessionEndpoint):
    def post(self, request):
        logout(request)
        return Response(session_data(request))
