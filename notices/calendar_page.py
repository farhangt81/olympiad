from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from .calendar_window import calendar_window
from .views import calendar_view


@never_cache
@login_required(login_url="login")
def student_calendar(request):
    if not (settings.REACT_PORTAL_ENABLED and settings.REACT_STUDENT_CALENDAR_ENABLED):
        return calendar_view(request)
    window = calendar_window(request.GET, timezone.localdate())
    return render(request, "portal.html", {"calendar_window": window})
