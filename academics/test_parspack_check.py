import ftplib
import re
import ssl
from contextlib import nullcontext
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured, SuspiciousFileOperation
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

from .storage import ParspackDownloadStorage, ParspackFTPS, _ftps_session
from .test_staff_materials import FakeFTP


class RehearsalFTP(FakeFTP):
    def lstat(self, path):
        return Path(path).lstat()

    def mkdir(self, path):
        Path(path).mkdir()

    def listdir(self, path):
        return [p.name for p in Path(path).iterdir()]


@override_settings(PARSPACK_PUBLIC_URL="https://dl.talayiha.ir",
                   PARSPACK_PUBLIC_PATH="olympiad-rehearsal/uploads", PARSPACK_REHEARSAL=True)
class ParspackCheckTests(SimpleTestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.directory = self.base / "uploads"
        self.directory.mkdir()
        self.enterContext(patch("academics.storage.REHEARSAL_ROOT", re.compile(re.escape(str(self.directory)))))
        self.enterContext(override_settings(PARSPACK_FTP_DIR=str(self.directory) + "/"))
        self.connect = self.enterContext(patch.object(ParspackDownloadStorage, "_connect",
                                                       return_value=nullcontext(RehearsalFTP())))
        opener = self.enterContext(patch("olympiad.management.commands.check_parspack_upload.build_opener"))
        self.open = opener.return_value.open

    def download(self, url, *, timeout):
        parts = urlsplit(url)
        self.assertEqual(parts.netloc, "dl.talayiha.ir")
        self.assertEqual(parts.scheme, "https")
        self.assertTrue(parts.path.startswith("/olympiad-rehearsal/uploads/files/rehearsal_"))
        path = parts.path.removeprefix("/olympiad-rehearsal/uploads/")
        file = BytesIO((self.directory / path).read_bytes())
        file.status = 200
        file.geturl = lambda: url
        return file

    def test_verifies_the_uploaded_payload_and_removes_the_probe(self):
        output = StringIO()
        self.open.side_effect = self.download
        call_command("check_parspack_upload", stdout=output)
        self.assertIn("cleanup passed", output.getvalue())
        self.assertEqual(list((self.directory / "files").iterdir()), [])

    def test_removes_the_probe_when_the_download_fails(self):
        self.open.side_effect = OSError
        with self.assertRaisesMessage(CommandError, "Staging HTTPS download failed"):
            call_command("check_parspack_upload")
        self.assertEqual(list((self.directory / "files").iterdir()), [])

    def test_probe_rejects_live_and_misconfigured_targets_before_connecting(self):
        for overrides in ({"PARSPACK_REHEARSAL": False}, {"PARSPACK_FTP_DIR": "/public_html/talayiha.school/"},
                          {"PARSPACK_PUBLIC_URL": "http://dl.talayiha.ir"},
                          {"PARSPACK_PUBLIC_PATH": "talayiha.school"}):
            with self.subTest(**overrides), self.settings(**overrides):
                with self.assertRaises(CommandError):
                    call_command("check_parspack_upload")
        self.connect.assert_not_called()

    def test_new_persian_name_fits_model_field_and_existing_url_stays_live(self):
        storage = ParspackDownloadStorage()
        name = storage.save("files/" + "جزوه" * 25 + ".pdf", ContentFile(b"test"), max_length=100)
        self.assertLessEqual(len(name), 100)
        self.assertTrue(name.startswith("files/rehearsal_"))
        self.assertIn("%D8", storage.url(name))
        self.assertIn("olympiad-rehearsal/uploads/files/", storage.url(name))
        original = "files/" + "f" * 32 + "_old.pdf"
        self.assertEqual(storage.url(original), "https://dl.talayiha.ir/talayiha.school/" + original)
        storage.delete(name)
        self.assertFalse((self.directory / name).exists())

    def test_rejects_legacy_and_unsafe_mutations_before_connecting(self):
        storage = ParspackDownloadStorage()
        for name in ("files/old.pdf", "files/" + "f" * 32 + "_old.pdf", "../other.pdf", "/absolute",
                     "files/nested/file.pdf", "files/rehearsal_" + "b" * 32 + "_a\nb.pdf"):
            with self.subTest(name=name):
                with self.assertRaises(SuspiciousFileOperation):
                    storage.delete(name)
                with self.assertRaises(SuspiciousFileOperation):
                    storage._save(name, ContentFile(b"test"))
        self.connect.assert_not_called()

    def test_rejects_rehearsal_link_to_other_directory(self):
        target = self.base / "other"
        target.mkdir()
        (self.directory / "files").symlink_to(target, target_is_directory=True)
        with self.assertRaises(OSError):
            ParspackDownloadStorage().save("files/test.pdf", ContentFile(b"data"))
        self.assertEqual(list(target.iterdir()), [])

    @override_settings(PARSPACK_REHEARSAL=False, PARSPACK_PUBLIC_PATH="talayiha.school")
    def test_production_download_link_keeps_its_prefix(self):
        self.assertEqual(
            ParspackDownloadStorage().url("files/talagiri_raie.pdf"),
            "https://dl.talayiha.ir/talayiha.school/files/talagiri_raie.pdf",
        )


@override_settings(PARSPACK_FTP_HOST="upload.example.org", PARSPACK_FTP_USER="test", PARSPACK_FTP_PASS="dummy")
class ParspackTransportTests(SimpleTestCase):
    @patch("academics.storage.ParspackFTPS")
    def test_password_file_precedes_environment_and_missing_file_fails_closed(self, session):
        with TemporaryDirectory() as temp:
            password_file = Path(temp) / "password"
            with self.settings(PARSPACK_FTP_PASS_FILE=str(password_file)):
                with self.assertRaises(FileNotFoundError):
                    _ftps_session()
                session.assert_not_called()
                password_file.write_text("test-from-file\n")
                _ftps_session()
                session.return_value.login.assert_called_once_with("test", "test-from-file")


    @patch("academics.storage.ParspackFTPS")
    def test_tls_precedes_login_and_protects_data(self, session):
        _ftps_session()
        context = session.call_args.kwargs["context"]
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(session.return_value.method_calls, [
            call.connect("upload.example.org", 21), call.auth(), call.login("test", "dummy"),
            call.prot_p(), call.set_pasv(True),
        ])

    @patch("academics.storage.ParspackFTPS")
    def test_certificate_error_aborts_before_credentials(self, session):
        session.return_value.auth.side_effect = ssl.SSLCertVerificationError()
        with self.assertRaises(ssl.SSLCertVerificationError):
            _ftps_session()
        session.return_value.login.assert_not_called()
        session.return_value.close.assert_called_once()

    @patch.object(ftplib.FTP, "ntransfercmd")
    def test_transfers_require_private_mode_and_reuse_control_session(self, transfer):
        context = Mock()
        ftp = ParspackFTPS(context=context)
        ftp.host = "upload.example.org"
        ftp.sock = Mock()
        with self.assertRaises(OSError):
            ftp.ntransfercmd("LIST")
        transfer.assert_not_called()
        ftp._prot_p = True
        raw = Mock()
        transfer.return_value = raw, 10
        self.assertEqual(ftp.ntransfercmd("LIST"), (context.wrap_socket.return_value, 10))
        context.wrap_socket.assert_called_once_with(raw, server_hostname=ftp.host, session=ftp.sock.session)
