from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.urls import include, path
from django.views.static import serve

from academics.models import ImportantFile, Session

storage = FileSystemStorage()
for model, fields in [(ImportantFile, ("file",)), (Session, ("lecture_note", "practice"))]:
    for field in fields:
        model._meta.get_field(field).storage = storage

urlpatterns = [
    path("static/<path:path>", serve, {"document_root": settings.STATIC_ROOT}),
    path("preview-media/<path:path>", serve, {"document_root": settings.MEDIA_ROOT}),
    path("", include("olympiad.urls")),
]
