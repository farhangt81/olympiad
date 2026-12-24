from urllib.request import HTTPRedirectHandler, build_opener
from uuid import uuid4

from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError

from academics.storage import STORAGE_ERRORS, ParspackDownloadStorage, validate_rehearsal


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Command(BaseCommand):
    help = "Upload a temporary staging file, verify its HTTPS contents, and remove it."

    def handle(self, *args, **options):
        try:
            validate_rehearsal()
        except ImproperlyConfigured as exc:
            raise CommandError(str(exc)) from None

        storage = ParspackDownloadStorage()
        token = uuid4().hex
        payload = f"Olympiad staging upload check {token}\n".encode()
        try:
            # Use the same files directory and naming logic as an important-file upload.
            name = storage.save(f"files/staging-upload-check-{token}.txt", ContentFile(payload))
        except STORAGE_ERRORS:
            raise CommandError("Staging FTPS upload failed. Check connectivity, credentials and directory permissions.") from None

        try:
            try:
                with build_opener(NoRedirect()).open(storage.url(name), timeout=15) as response:
                    if response.status != 200 or response.read(len(payload) + 1) != payload:
                        raise CommandError("The uploaded file could not be verified over HTTPS.")
            except OSError:
                raise CommandError("Staging HTTPS download failed. Check the URL and the FTP-to-public-path mapping.") from None
        finally:
            try:
                storage.delete(name)
            except STORAGE_ERRORS:
                raise CommandError(f"Staging FTPS cleanup failed. Remove the probe at {name}.") from None
        self.stdout.write(self.style.SUCCESS("Staging FTPS upload, HTTPS byte comparison and FTPS cleanup passed."))
