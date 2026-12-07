from django.conf import settings
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.cache import never_cache

from .forms import LoginForm
from .navigation import workspace_navigation


@never_cache
def landing(request):
    if not request.user.is_authenticated:
        return redirect("login")
    if not settings.REACT_PORTAL_ENABLED:
        return _feed_landing(request.user)
    if settings.REACT_WORKSPACE_ENABLED:
        return render(request, "portal.html", {"portal_page": "workspace"})
    return render(request, "accounts/workspace.html", {"navigation": workspace_navigation(request.user)})


def classic_landing(request):
    if not request.user.is_authenticated:
        return redirect("classic_login")
    return _feed_landing(request.user, classic=True)


def _feed_landing(user, classic=False):
    if user.teacher.exists():
        return redirect("classic_teacher_notice" if classic else "teacher_notice")
    if user.is_staff and not user.profile.exists():
        return redirect("admin:index")
    return redirect("classic_notice" if classic else "notice")


class ClassicLoginView(auth_views.LoginView):
    form_class = LoginForm
    template_name = "accounts/login.html"
    next_page = reverse_lazy("classic_home")
    redirect_authenticated_user = True


class LoginView(ClassicLoginView):
    next_page = reverse_lazy("home")
    extra_context = {"portal_page": "login"}

    def get_template_names(self):
        if settings.REACT_PORTAL_ENABLED and settings.REACT_LOGIN_ENABLED and self.request.method in ("GET", "HEAD"):
            return ["portal.html"]
        return super().get_template_names()


class LogoutView(auth_views.LogoutView):
    next_page = reverse_lazy("home")
