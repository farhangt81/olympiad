"""Pull complete encrypted PostgreSQL dumps from olympiad-vps. Never prune the Mac."""
import fcntl
import hashlib
import io
import os
from pathlib import Path
import re
import selectors
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time

HOME = Path.home() / "Library/Application Support/olympiad-backups"
REMOTE = "/var/backups/olympiad-postgres"
NAME = r"olympiad-[0-9]{8}T[0-9]{6}Z\.dump\.cms"
SSH = [
    "/usr/bin/ssh", "-nT", "-oBatchMode=yes", "-oPreferredAuthentications=publickey",
    "-oStrictHostKeyChecking=yes", "-oUpdateHostKeys=no", "-oForwardAgent=no",
    "-oForwardX11=no", "-oClearAllForwardings=yes", "-oControlPath=none",
    "-oConnectTimeout=15", "-oServerAliveInterval=30", "-oServerAliveCountMax=3",
    "olympiad-vps",
]

# The sidecar is published last on the VPS. Ignore partial uploads and symlinks.
LIST = r"""
from pathlib import Path
import re
for p in sorted(Path('.').glob('olympiad-*.dump.cms'), reverse=True):
    side = p.with_name(p.name + '.sha256')
    if not re.fullmatch(%r, p.name) or p.is_symlink() or side.is_symlink(): continue
    if not p.is_file() or not side.is_file(): continue
    with side.open('rb') as f: content = f.read(256)
    m = re.fullmatch(rb'([0-9a-f]{64})  ' + re.escape(p.name.encode()) + rb'\n?', content)
    print(p.name, p.stat().st_size, m[1].decode() if m else '-')
""" % NAME


def fetch(command, dest, limit, timeout):
    """Bound both output size and total time, including on a stalled connection."""
    deadline = time.monotonic() + timeout
    with subprocess.Popen(SSH + [f"cd {REMOTE} && {command}"], stdout=subprocess.PIPE,
                          stdin=subprocess.DEVNULL) as proc, selectors.DefaultSelector() as sel:
        sel.register(proc.stdout, selectors.EVENT_READ)
        try:
            while True:
                left = deadline - time.monotonic()
                if left <= 0 or not sel.select(left):
                    raise TimeoutError("SSH timed out")
                block = os.read(proc.stdout.fileno(), 262144)
                if not block:
                    break
                limit -= len(block)
                if limit < 0:
                    raise ValueError("Unexpected SSH response size")
                dest.write(block)
            if proc.wait(timeout=max(0, deadline - time.monotonic())):
                raise OSError("SSH failed")
        finally:
            if proc.poll() is None:
                proc.kill()


def publish(temp, final):
    # Use a same-directory hard link for atomic publication without overwriting.
    temp.flush()
    os.fsync(temp.fileno())
    os.link(temp.name, final)


def verify(file, size, digest):
    if os.fstat(file.fileno()).st_size != size:
        raise ValueError("Archive size mismatch")
    file.seek(0)
    sha = hashlib.sha256()
    for block in iter(lambda: file.read(262144), b""):
        sha.update(block)
    if sha.hexdigest() != digest:
        raise ValueError("Archive checksum mismatch")


def sync_one(folder, name, size, digest):
    if not re.fullmatch(NAME, name) or not re.fullmatch("[0-9a-f]{64}", digest) or size <= 0:
        raise ValueError("Invalid archive metadata")
    archive, side = folder / name, folder / (name + ".sha256")
    checksum = f"{digest}  {name}\n".encode("ascii")
    for p in (archive, side):
        if p.is_symlink() or (p.exists() and not p.is_file()):
            raise ValueError("Unsafe local path")
    if side.exists() and (side.stat().st_size != len(checksum) or side.read_bytes() != checksum):
        raise ValueError("Conflicting local checksum")
    new = not archive.exists()
    if new:
        if size > shutil.disk_usage(folder).free:
            raise OSError("Insufficient disk space")
        with tempfile.NamedTemporaryFile(dir=folder) as temp:
            fetch(f"test -f {name} && test ! -L {name} && exec /bin/cat -- {name}",
                  temp, size, 1200)
            temp.flush()
            verify(temp, size, digest)
            publish(temp, archive)
    else:
        with archive.open("rb") as file:
            verify(file, size, digest)
    if not side.exists():
        with tempfile.NamedTemporaryFile(dir=folder) as temp:
            temp.write(checksum)
            publish(temp, side)
    return new


def sync():
    os.umask(0o077)
    folder = HOME / "archives"
    for path in (HOME, folder):
        path.mkdir(mode=0o700, exist_ok=True)
        s = path.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
            raise PermissionError("Expected private, user-owned backup directories")
    with (HOME / "sync.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = io.BytesIO()
        fetch("exec /usr/bin/python3 -I -c " + shlex.quote(LIST), manifest, 1024 * 1024, 60)
        entries = manifest.getvalue().decode("ascii").splitlines()
        if not entries:
            raise RuntimeError("No complete backup pairs on server")
        new = errors = 0
        for line in entries:
            try:
                name, size, digest = line.split()
                new += sync_one(folder, name, int(size), digest)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                errors += 1
                print(f"Backup check failed ({type(exc).__name__})", file=sys.stderr)
        print(f"Remote pairs {len(entries)}, downloaded {new}, errors {errors}")
        return int(errors > 0)


if __name__ == "__main__":
    print(time.strftime("%Y-%m-%d %H:%M:%S %z"), flush=True)
    try:
        sys.exit(sync())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Backup pull failed ({type(exc).__name__})", file=sys.stderr)
        sys.exit(1)
