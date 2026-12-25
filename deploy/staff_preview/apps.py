from django.apps import AppConfig
from django.core.files.storage import FileSystemStorage


def banner(request):
    return {"staff_preview": True}


class PreviewStorage(FileSystemStorage):
    """Keep copied download links. Every write and delete is local."""

    def get_available_name(self, name, max_length=None):
        if not name.startswith("review/"):
            name = "review/" + name
        return super().get_available_name(name, max_length)

    def url(self, name):
        if name.startswith("review/"):
            return super().url(name)
        # URL formatting only. No FTP connection or credentials in this stack.
        from academics.storage import ParspackDownloadStorage

        return ParspackDownloadStorage().url(name)


class StaffPreview(AppConfig):
    name = "staff_preview"

    def ready(self):
        # The three model fields specify a concrete Parspack storage object.
        # Replace it before handling uploads, even in management commands.
        from academics.models import ImportantFile, Session

        storage = PreviewStorage()
        for model, name in ((ImportantFile, "file"), (Session, "lecture_note"), (Session, "practice")):
            model._meta.get_field(name).storage = storage
