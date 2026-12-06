from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache


def content_page(screen, classic_view, classic_route, role_check=None):
    @never_cache
    @login_required(login_url="login")
    def page(request):
        if not settings.REACT_PORTAL_ENABLED:
            return classic_view(request)
        if role_check:
            role_check(request.user)
        return render(request, "portal.html", {"content_screen": screen, "classic_url": reverse(classic_route)})
    return page
