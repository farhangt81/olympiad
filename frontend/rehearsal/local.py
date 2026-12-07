"""Private loopback release server for the browser rehearsal."""
import logging
import os
import runpy
import sys
import threading
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server

import django
from django.conf import settings
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application
from django.urls import include, path
from django.views.static import serve

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent.parent))
command, directory = sys.argv[1:3]
directory = Path(directory).resolve()
os.environ.update(DJANGO_SETTINGS_MODULE="olympiad.settings", SQLITE_PATH=str(directory / "rehearsal.sqlite3"),
                  DJANGO_STATIC_ROOT=str(directory / "static"), DJANGO_DEBUG="False", DJANGO_ALLOWED_HOSTS="127.0.0.1",
                  PARSPACK_FTP_HOST="", PARSPACK_FTP_USER="", PARSPACK_FTP_PASS="")
django.setup()

if command == "prepare":
    if any(directory.iterdir()):
        raise SystemExit("Local rehearsal preparation needs an empty temporary directory.")
    call_command("migrate", interactive=False, verbosity=0)
    call_command("collectstatic", interactive=False, verbosity=0)
    call_command("check", deploy=True, tags=["staticfiles"])
    runpy.run_path(str(here / "seed.py"))
elif command == "serve":
    urlpatterns = [path("static/<path:path>", serve, {"document_root": settings.STATIC_ROOT}),
                   path("", include("olympiad.urls"))]
    settings.ROOT_URLCONF = __name__

    class Handler(WSGIRequestHandler):
        def log_request(self, code="-", size="-"):
            if int(code) >= 500:
                super().log_request(code, size)

    with make_server("127.0.0.1", int(sys.argv[3]), get_wsgi_application(), handler_class=Handler) as server:
        # Permission checks deliberately generate 403s on every pass.
        logging.getLogger("django.request").setLevel(logging.ERROR)
        # Closing the parent's pipe also releases the listener if the runner exits early.
        def stop_on_eof():
            sys.stdin.buffer.read()
            server.shutdown()

        threading.Thread(target=stop_on_eof, daemon=True).start()
        print(server.server_port, flush=True)
        server.serve_forever(poll_interval=0.1)
else:
    raise SystemExit("Expected prepare or serve.")
