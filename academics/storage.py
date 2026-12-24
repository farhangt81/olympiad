import ftplib
import logging
import posixpath
import re
import shutil
import ssl
import stat
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, SuspiciousFileOperation
from django.core.files.storage import FileSystemStorage
from django.core.files.utils import validate_file_name
from django.utils.encoding import filepath_to_uri
from ftputil import FTPHost
from ftputil.error import FTPError

logger = logging.getLogger(__name__)
STORAGE_ERRORS = (OSError, EOFError, FTPError, ftplib.Error, ImproperlyConfigured)
REHEARSAL_ROOT = re.compile(r"/domains/[a-zA-Z0-9-]+\.parspack\.net/public_html/olympiad-rehearsal/uploads")
REHEARSAL_PATH = "olympiad-rehearsal/uploads"
DOWNLOAD_ORIGIN = "https://dl.talayiha.ir"
REHEARSAL_NAME = re.compile(r"files/rehearsal_[a-f0-9]{32}_[^/\\\x00-\x1f]+")
LIVE_NAME = re.compile(r"files/[a-f0-9]{32}_[^/\\\x00-\x1f]+")


class ParspackFTPS(ftplib.FTP_TLS):
    """Protect every data connection and reuse the authenticated TLS session."""

    def ntransfercmd(self, cmd, rest=None):
        if not self._prot_p:
            raise OSError("Unprotected FTP transfer refused.")
        # FTP_TLS normally wraps the data socket without the control session.
        sock, size = ftplib.FTP.ntransfercmd(self, cmd, rest)
        try:
            return self.context.wrap_socket(
                sock, server_hostname=self.host, session=self.sock.session
            ), size
        except BaseException:
            sock.close()
            raise


def _ftps_session():
    # ftputil calls this factory for the control session and each child session.
    password_file = settings.PARSPACK_FTP_PASS_FILE
    if password_file:
        # Only the web container has access to this read-only mount.
        password = Path(password_file).read_text(encoding="utf-8").rstrip("\r\n")
    else:
        password = settings.PARSPACK_FTP_PASS
    if not password or any(ch in password for ch in "\r\n\0"):
        raise ImproperlyConfigured("Parspack password missing or invalid.")
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    ftp = ParspackFTPS(context=context, timeout=20, encoding="utf-8")
    try:
        ftp.connect(settings.PARSPACK_FTP_HOST, 21)
        ftp.auth()
        ftp.login(settings.PARSPACK_FTP_USER, password)
        ftp.prot_p()
        ftp.set_pasv(True)
        return ftp
    except BaseException:
        ftp.close()
        raise


def validate_rehearsal():
    if not (
        settings.PARSPACK_REHEARSAL
        and REHEARSAL_ROOT.fullmatch(settings.PARSPACK_FTP_DIR.rstrip("/"))
        and settings.PARSPACK_PUBLIC_URL.rstrip("/") == DOWNLOAD_ORIGIN
        and settings.PARSPACK_PUBLIC_PATH.strip("/") == REHEARSAL_PATH
    ):
        raise ImproperlyConfigured("Use the dedicated Parspack rehearsal directory and HTTPS path.")


def _write_path(name):
    validate_file_name(name, allow_relative_path=True)
    if settings.PARSPACK_REHEARSAL:
        validate_rehearsal()
    allowed = REHEARSAL_NAME if settings.PARSPACK_REHEARSAL else LIVE_NAME
    if not allowed.fullmatch(name):
        raise SuspiciousFileOperation("Only new files for this environment may be changed.")
    root = settings.PARSPACK_FTP_DIR.rstrip("/")
    if not root.startswith("/") or root.startswith("//") or posixpath.normpath(root) != root:
        raise ImproperlyConfigured("Specify an absolute Parspack upload directory.")
    return posixpath.join(root, name)


def _check_rehearsal_folders(ftp, *, create=False):
    # The shared account can access production. Never follow a substituted link.
    root = settings.PARSPACK_FTP_DIR.rstrip("/")
    for folder in (posixpath.dirname(root), root):
        if not stat.S_ISDIR(ftp.lstat(folder).st_mode):
            raise OSError("Invalid rehearsal directory.")
    directory = posixpath.join(root, "files")
    if create and "files" not in ftp.listdir(root):
        ftp.mkdir(directory)
    if not stat.S_ISDIR(ftp.lstat(directory).st_mode):
        raise OSError("Invalid rehearsal files directory.")


def discard_new_file(storage, name):
    try:
        storage.delete(name)
    except STORAGE_ERRORS:
        logger.warning("Could not clean up incomplete upload %s", name)


class ParspackDownloadStorage(FileSystemStorage):
    def _connect(self):
        if not settings.PARSPACK_FTP_HOST or not settings.PARSPACK_FTP_USER:
            raise ImproperlyConfigured("Configure the Parspack FTPS hostname and username for uploads.")
        return FTPHost(session_factory=_ftps_session)

    def get_available_name(self, name, max_length=None):
        prefix = ("rehearsal_" if settings.PARSPACK_REHEARSAL else "") + uuid4().hex + "_"
        if max_length is not None and max_length <= len(prefix) + len("files/"):
            raise SuspiciousFileOperation("File name exceeds field length.")
        name = super().get_available_name(name, max_length=max_length - len(prefix) if max_length else None)
        directory, filename = posixpath.split(name)
        return posixpath.join(directory, prefix + filename)

    def _save(self, name, content):
        remote_path = _write_path(name)
        started = False
        try:
            with self._connect() as ftp:
                directory, filename = posixpath.split(remote_path)
                if settings.PARSPACK_REHEARSAL:
                    _check_rehearsal_folders(ftp, create=True)
                    if filename in ftp.listdir(directory):
                        raise FileExistsError("Rehearsal file already exists.")
                else:
                    ftp.makedirs(directory, exist_ok=True)
                started = True
                with ftp.open(remote_path, "wb") as target:
                    content.seek(0)
                    shutil.copyfileobj(content, target)
        except STORAGE_ERRORS:
            if started:
                discard_new_file(self, name)
            raise
        return name

    def delete(self, name):
        path = _write_path(name)
        with self._connect() as ftp:
            if settings.PARSPACK_REHEARSAL:
                _check_rehearsal_folders(ftp)
            if ftp.path.exists(path):
                if settings.PARSPACK_REHEARSAL and not stat.S_ISREG(ftp.lstat(path).st_mode):
                    raise OSError("Rehearsal cleanup requires a regular file.")
                ftp.remove(path)
            if settings.PARSPACK_REHEARSAL:
                directory, filename = posixpath.split(path)
                if filename in ftp.listdir(directory):
                    raise OSError("Rehearsal cleanup could not be verified.")

    def url(self, name):
        origin = settings.PARSPACK_PUBLIC_URL.rstrip("/")
        public_path = settings.PARSPACK_PUBLIC_PATH.strip("/")
        if settings.PARSPACK_REHEARSAL and not REHEARSAL_NAME.fullmatch(name):
            # The imported database still references existing production files.
            origin, public_path = DOWNLOAD_ORIGIN, "talayiha.school"
        if public_path:
            origin += "/" + public_path
        return f"{origin}/{filepath_to_uri(name)}"
