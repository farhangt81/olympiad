from pathlib import Path

from olympiad.settings import *

ROOT_URLCONF = "preview.urls"
MEDIA_ROOT = Path("/data/media")
MEDIA_URL = "/preview-media/"
CHECK_LOCAL_MATERIAL_FILES = True
