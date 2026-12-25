from django.core.exceptions import SuspiciousFileOperation
from django.db.models import Q
from django.http import FileResponse, Http404
from django.urls import include, path
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from academics.models import ImportantFile, Session
from olympiad.staff import capabilities


@require_safe
@never_cache
def download(request, filename):
    # Only serve files still attached to records the tester can read.
    name = "review/files/" + filename
    user = request.user
    allowed = (
        capabilities(user, ImportantFile)["view"] and ImportantFile.objects.filter(file=name).exists()
    ) or (
        capabilities(user, Session)["view"] and
        Session.objects.filter(Q(lecture_note=name) | Q(practice=name)).exists()
    )
    if not allowed:
        raise Http404
    storage = ImportantFile._meta.get_field("file").storage
    try:
        stream = storage.open(name, "rb")
    except (OSError, SuspiciousFileOperation):
        raise Http404 from None
    return FileResponse(stream, as_attachment=True, filename=filename, content_type="application/octet-stream")


urlpatterns = [
    path("preview-media/review/files/<str:filename>", download),
    path("", include("olympiad.urls")),
]
