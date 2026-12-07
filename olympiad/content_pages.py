from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache


def content_page(screen, classic_view, classic_route, *, switch, role_check=None):
    @never_cache
    @login_required(login_url="login")
    def page(request):
        if not (settings.REACT_PORTAL_ENABLED and getattr(settings, switch)):
            return classic_view(request)
        if role_check:
            role_check(request.user)
        classic_url = reverse(classic_route, query=request.GET)
        return render(request, "portal.html", {"content_screen": screen, "classic_url": classic_url})
    return page
