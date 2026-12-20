from contextlib import nullcontext
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

from .storage import ParspackDownloadStorage
from .test_staff_materials import FakeFTP


@override_settings(PARSPACK_PUBLIC_URL="https://files.example.org", PARSPACK_PUBLIC_PATH="staging")
class ParspackCheckTests(SimpleTestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(PARSPACK_FTP_DIR=str(self.directory)))
        self.enterContext(patch.object(ParspackDownloadStorage, "_connect", return_value=nullcontext(FakeFTP())))

    def download(self, url, *, timeout):
        parts = urlsplit(url)
        self.assertEqual(parts.netloc, "files.example.org")
        self.assertEqual(parts.scheme, "https")
        prefix, _, path = parts.path.lstrip("/").partition("/")
        self.assertEqual(prefix, "staging")
        file = BytesIO((self.directory / path).read_bytes())
        file.status = 200
        file.geturl = lambda: url
        return file

    def test_verifies_the_uploaded_payload_and_removes_the_probe(self):
        output = StringIO()
        with patch("olympiad.management.commands.check_parspack_upload.urlopen", side_effect=self.download):
            call_command("check_parspack_upload", stdout=output)
        self.assertIn("cleanup passed", output.getvalue())
        self.assertEqual(list((self.directory / "files").iterdir()), [])

    def test_removes_the_probe_when_the_download_fails(self):
        with patch("olympiad.management.commands.check_parspack_upload.urlopen", side_effect=OSError):
            with self.assertRaisesMessage(CommandError, "Staging HTTPS download failed"):
                call_command("check_parspack_upload")
        self.assertEqual(list((self.directory / "files").iterdir()), [])

    @override_settings(PARSPACK_PUBLIC_URL="https://dl.talayiha.ir", PARSPACK_PUBLIC_PATH="talayiha.school")
    def test_production_download_link_keeps_its_prefix(self):
        self.assertEqual(
            ParspackDownloadStorage().url("files/talagiri_raie.pdf"),
            "https://dl.talayiha.ir/talayiha.school/files/talagiri_raie.pdf",
        )
