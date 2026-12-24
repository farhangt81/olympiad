#!/bin/bash
# Run as the logged-in Mac user. The first run starts at bootstrap.
set -euo pipefail
umask 077
[[ $(uname -s) = Darwin && $EUID -ne 0 ]] || { echo "Run as your Mac login user."; exit 1; }
cd "$(dirname "$0")"
label=school.talayiha.olympiad-backups
domain="gui/$EUID"
plist="$HOME/Library/LaunchAgents/$label.plist"
folder="$HOME/Library/Application Support/olympiad-backups"
client="$folder/pull-postgres-backups.py"
/bin/launchctl print "$domain" >/dev/null
/usr/bin/python3 -I - "$label" "$plist" "$client" <<'PY'
from pathlib import Path
import os, plistlib, stat, sys, tempfile
label, plist, client = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
folder = client.parent
folder.mkdir(mode=0o700, parents=True, exist_ok=True)
s = folder.lstat()
if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
    raise SystemExit("Expected a private user-owned directory for backups.")
plist.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
log = str(folder / "sync.log")
config = dict(Label=label, ProgramArguments=["/usr/bin/python3", "-I", str(client)],
              StartInterval=3600, RunAtLoad=True, ProcessType="Background",
              StandardOutPath=log, StandardErrorPath=log, Umask=0o077)
if plist.is_symlink() or client.is_symlink() or Path(log).is_symlink():
    raise SystemExit("Refusing to install through symbolic links.")
if plist.exists() and plistlib.loads(plist.read_bytes()) != config:
    raise SystemExit("Existing LaunchAgent differs. Review before installing.")
if client.exists() and not plist.exists():
    raise SystemExit("Existing backup client found without its LaunchAgent.")
for dest, data in [(client, Path('pull-postgres-backups.py').read_bytes()),
                   (plist, plistlib.dumps(config))]:
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as temp:
        temp.write(data)
    os.replace(temp.name, dest)
PY
/usr/bin/plutil -lint "$plist"
if /bin/launchctl print "$domain/$label" >/dev/null 2>&1; then
    /bin/launchctl bootout "$domain/$label"
fi
/bin/launchctl bootstrap "$domain" "$plist"
printf 'Hourly backup pull installed. Run manually with\n/usr/bin/python3 -I "%s"\n' "$client"
