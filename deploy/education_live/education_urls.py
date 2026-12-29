from django.db import DatabaseError, connection
from django.http import HttpResponse
from django.urls import include, path
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


@never_cache
@require_GET
def readiness(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT current_database(), current_user, current_setting('transaction_read_only'),
                       has_column_privilege('public.auth_user', 'is_active', 'SELECT'),
                       has_column_privilege('public.auth_user', 'password', 'SELECT'),
                       has_column_privilege('public.accounts_profile', 'national_code', 'SELECT')
            """)
            if cursor.fetchone() == ("olympiad", "olympiad_education_reader", "on", True, False, False):
                return HttpResponse("ok", content_type="text/plain")
    except DatabaseError:
        pass
    return HttpResponse("unavailable", status=503, content_type="text/plain")


urlpatterns = [
    path("health/", readiness),
    path("api/integrations/v1/", include("integrations.urls")),
]
