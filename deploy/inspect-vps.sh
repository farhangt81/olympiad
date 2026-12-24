#!/usr/bin/env bash
# Read-only Ubuntu inventory. Run as the deployment user. No application imports.
set -eu
export LC_ALL=C
printf '\nProject roots and sizes\n'
for root in /opt /srv /var/www "$HOME"; do
  [[ -d "$root" ]] || continue
  du -x -h --max-depth=1 --exclude='.*' -- "$root" | sort -h
done

printf '\nProject markers (up to six levels, no symlink traversal)\n'
for root in /opt /srv /var/www "$HOME"; do
  [[ -d "$root" ]] || continue
  find "$root" -xdev -maxdepth 6 \
    \( -type d \( -name .ssh -o -name .local -o -name .cache -o -name .config -o -name node_modules \
      -o -name __pycache__ -o -name site-packages -o -name media -o -name static -o -name staticfiles \) -prune \) -o \
    \( -name .git -print -prune \) -o \
    \( -type f \( -name manage.py -o -name pyvenv.cfg -o -name '*.sqlite3' -o -name Dockerfile \
      -o -name docker-compose.yml -o -name docker-compose.yaml -o -name compose.yml -o -name 'compose*.yaml' \
      -o -name package.json -o -name pyproject.toml \) -print \) ||
      printf 'Some paths under %s could not be inspected.\n' "$root" >&2
done

printf '\nApplication services and sockets\n'
systemctl list-units --all --type=service,socket --no-legend --no-pager --plain |
  awk '$1 ~ /(gunicorn|uwsgi|celery|uvicorn|exam|olympiad|talayiha)/ {print $1}' |
  while read -r unit; do
    systemctl show "$unit" --no-pager -p Id -p ActiveState -p User -p FragmentPath -p WorkingDirectory
    systemctl show "$unit" -p ExecStart --value | grep -oE 'path=/[^ ;]+' || true
  done

printf '\nEnabled Nginx site files and local routes\n'
for site in /etc/nginx/sites-enabled/* /etc/nginx/conf.d/*.conf; do
  [[ -f "$site" ]] || continue
  readlink -f -- "$site"
  awk '$1 == "root" || $1 == "alias" || $1 == "server_name" {sub(/;.*/, ""); print "  " $0}
    $1 == "proxy_pass" && match($2, /^https?:\/\/(unix:[^;]+|127\.0\.0\.1:[0-9]+|localhost:[0-9]+)/) {
      print "  proxy_pass " substr($2, RSTART, RLENGTH)
    }' "$site" || printf 'Could not inspect %s\n' "$site" >&2
done

printf '\nRunning Compose projects\n'
if command -v docker >/dev/null; then
  docker compose ls --all || printf 'For Docker access run sudo docker compose ls --all\n'
fi
printf '\nCheck timers, cron, mounts and other hosts before classifying a directory as unused.\n'
