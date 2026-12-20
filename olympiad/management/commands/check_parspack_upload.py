from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import uuid4

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError

from academics.storage import STORAGE_ERRORS, ParspackDownloadStorage


class Command(BaseCommand):
    help = "Upload a temporary staging file, verify its HTTPS contents, and remove it."

    def handle(self, *args, **options):
        if not settings.PARSPACK_FTP_DIR.startswith("/"):
            raise CommandError("Set PARSPACK_FTP_DIR to the absolute staging storage directory.")
        public_url = urlsplit(settings.PARSPACK_PUBLIC_URL)
        if public_url.scheme != "https" or not public_url.hostname or public_url.username or public_url.password:
            raise CommandError("Set PARSPACK_PUBLIC_URL to the staging HTTPS download origin.")

        storage = ParspackDownloadStorage()
        token = uuid4().hex
        payload = f"Olympiad staging upload check {token}\n".encode()
        try:
            # Use the same files directory and naming logic as an important-file upload.
            name = storage.save(f"files/staging-upload-check-{token}.txt", ContentFile(payload))
        except STORAGE_ERRORS:
            raise CommandError("Staging FTP upload failed. Check connectivity, credentials and directory permissions.") from None

        try:
            try:
                with urlopen(storage.url(name), timeout=15) as response:
                    if (urlsplit(response.geturl()).scheme != "https"
                            or response.status != 200 or response.read(len(payload) + 1) != payload):
                        raise CommandError("The uploaded file could not be verified over HTTPS.")
            except OSError:
                raise CommandError("Staging HTTPS download failed. Check the URL and the FTP-to-public-path mapping.") from None
        finally:
            try:
                storage.delete(name)
            except STORAGE_ERRORS:
                raise CommandError(f"Staging FTP cleanup failed. Remove the probe at {name}.") from None
        self.stdout.write(self.style.SUCCESS("Staging FTP upload, HTTPS byte comparison and FTP cleanup passed."))
