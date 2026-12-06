import os
import shutil
from ftputil import FTPHost
from django.core.files.storage import FileSystemStorage
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

class ParspackDownloadStorage(FileSystemStorage):
    def _connect(self):
        if not all((settings.PARSPACK_FTP_HOST, settings.PARSPACK_FTP_USER, settings.PARSPACK_FTP_PASS)):
            raise ImproperlyConfigured("Configure PARSPACK_FTP_HOST, PARSPACK_FTP_USER and PARSPACK_FTP_PASS for uploads.")
        return FTPHost(
            settings.PARSPACK_FTP_HOST,
            settings.PARSPACK_FTP_USER,
            settings.PARSPACK_FTP_PASS
        )

    def _save(self, name, content):
        with self._connect() as ftp:
            remote_path = os.path.join(settings.PARSPACK_FTP_DIR, name)
            dir_path = os.path.dirname(remote_path)
            if not ftp.path.exists(dir_path):
                ftp.makedirs(dir_path)
            with ftp.open(remote_path, 'wb') as target_file:
                content.file.seek(0)
                shutil.copyfileobj(content.file, target_file)

        return name

    def url(self, name):
        return f"{settings.PARSPACK_PUBLIC_URL}/talayiha.school/{name}"
