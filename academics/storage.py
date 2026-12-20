import logging
import posixpath
import shutil
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import FileSystemStorage
from django.core.files.utils import validate_file_name
from django.utils.encoding import filepath_to_uri
from ftputil import FTPHost
from ftputil.error import FTPError

logger = logging.getLogger(__name__)
STORAGE_ERRORS = (OSError, EOFError, FTPError, ImproperlyConfigured)


def discard_new_file(storage, name):
    try:
        storage.delete(name)
    except STORAGE_ERRORS:
        logger.warning("Could not clean up incomplete upload %s", name)


class ParspackDownloadStorage(FileSystemStorage):
    def _connect(self):
        if not all((settings.PARSPACK_FTP_HOST, settings.PARSPACK_FTP_USER, settings.PARSPACK_FTP_PASS)):
            raise ImproperlyConfigured("Configure PARSPACK_FTP_HOST, PARSPACK_FTP_USER and PARSPACK_FTP_PASS for uploads.")
        return FTPHost(settings.PARSPACK_FTP_HOST, settings.PARSPACK_FTP_USER, settings.PARSPACK_FTP_PASS)

    def get_available_name(self, name, max_length=None):
        prefix = uuid4().hex + "_"
        name = super().get_available_name(name, max_length=max_length - len(prefix) if max_length else None)
        directory, filename = posixpath.split(name)
        return posixpath.join(directory, prefix + filename)

    def _save(self, name, content):
        remote_path = posixpath.join(settings.PARSPACK_FTP_DIR, name)
        started = False
        try:
            with self._connect() as ftp:
                ftp.makedirs(posixpath.dirname(remote_path), exist_ok=True)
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
        validate_file_name(name, allow_relative_path=True)
        with self._connect() as ftp:
            path = posixpath.join(settings.PARSPACK_FTP_DIR, name)
            if ftp.path.exists(path):
                ftp.remove(path)

    def url(self, name):
        origin = settings.PARSPACK_PUBLIC_URL.rstrip("/")
        public_path = settings.PARSPACK_PUBLIC_PATH.strip("/")
        if public_path:
            origin += "/" + public_path
        return f"{origin}/{filepath_to_uri(name)}"
