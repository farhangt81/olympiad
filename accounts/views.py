from django.conf import settings
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.cache import never_cache

from .forms import LoginForm


@never_cache
def landing(request):
    if not request.user.is_authenticated:
        return redirect("login")
    if settings.REACT_PORTAL_ENABLED:
        return render(request, "portal.html")
    return classic_landing(request)


def classic_landing(request):
    if not request.user.is_authenticated:
        return redirect("classic_login")
    if request.user.teacher.exists():
        return redirect("teacher_notice")
    return redirect("notice")


class ClassicLoginView(auth_views.LoginView):
    form_class = LoginForm
    template_name = "accounts/login.html"
    next_page = reverse_lazy("classic_home")
    redirect_authenticated_user = True


class LoginView(ClassicLoginView):
    next_page = reverse_lazy("home")

    def get_template_names(self):
        if settings.REACT_PORTAL_ENABLED and self.request.method == "GET":
            return ["portal.html"]
        return super().get_template_names()


class LogoutView(auth_views.LogoutView):
    next_page = reverse_lazy("home")
