from django.urls import include, path
from olympiad.health import readiness


urlpatterns = [
    path("health/", readiness),
    path("api/integrations/v1/", include("integrations.urls")),
]
