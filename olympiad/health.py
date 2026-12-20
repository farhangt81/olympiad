from django.db import DatabaseError, connection
from django.http import HttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe


@require_safe
@never_cache
def readiness(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM django_migrations LIMIT 1")
            if cursor.fetchone():
                return HttpResponse("ok", content_type="text/plain")
    except DatabaseError:
        pass
    return HttpResponse("unavailable", status=503, content_type="text/plain")
