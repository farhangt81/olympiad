import json
from pathlib import Path

from django.conf import settings
from django.core.checks import Error
from django.core.exceptions import ImproperlyConfigured


ENTRY = "src/main.tsx"


def collected_manifest():
    return Path(settings.STATIC_ROOT) / "portal" / "manifest.json"


def read_manifest(path):
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or ENTRY not in manifest:
            raise ValueError(f"Missing entry {ENTRY}")
        for chunk in manifest.values():
            if not isinstance(chunk, dict) or not isinstance(chunk.get("file"), str):
                raise ValueError("Invalid asset entry")
            for key in ("css", "assets"):
                values = chunk.get(key, [])
                if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
                    raise ValueError(f"Invalid {key} in asset entry")
        return manifest
    except (OSError, ValueError) as exc:
        raise ImproperlyConfigured(f"Cannot load the React build manifest at {path}: {exc}") from exc


def portal_entry():
    collected = collected_manifest()
    source = settings.FRONTEND_BUILD / "manifest.json"
    # Match the static server: runserver serves the current Vite build, while
    # the release web server serves the manifest and assets from collectstatic.
    path = source if (settings.DEBUG and source.is_file()) or not collected.is_file() else collected
    entry = read_manifest(path)[ENTRY]
    return {"script": "portal/" + entry["file"], "css": ["portal/" + css for css in entry.get("css", [])]}


def check_collected_portal(app_configs, **kwargs):
    if not settings.REACT_PORTAL_ENABLED:
        return []
    path = collected_manifest()
    try:
        manifest = read_manifest(path)
    except ImproperlyConfigured as exc:
        return [Error(str(exc), hint="Build the frontend and run collectstatic.", id="olympiad.E001")]
    files = {name for chunk in manifest.values()
             for name in (chunk["file"], *chunk.get("css", []), *chunk.get("assets", []))}
    return [Error(f"Missing collected portal asset: {name}", hint="Run collectstatic for this release.",
                  id="olympiad.E002") for name in sorted(files) if not (path.parent / name).is_file()]
