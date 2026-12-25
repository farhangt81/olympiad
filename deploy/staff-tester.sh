#!/usr/bin/env bash
# Create one independent staff login. Use --seed only for an empty staff preview.
set -euo pipefail
umask 077
login=${1:?Supply a unique tester login}
[[ $login =~ ^[a-z][a-z0-9_-]{2,39}$ ]]
seed=0
case "${2:-}" in
    --seed) seed=1 ;;
    "") ;;
    *) exit 2 ;;
esac
folder=.local/staff-preview
engine=(docker)
if ! docker info >/dev/null 2>&1; then engine=(sudo -n docker); fi
target="$folder/$login.password"
password=$(openssl rand -hex 16)
(set -o noclobber; printf '%s\n' "$password" > "$target")
# Only stdin carries the password. Never include it in docker exec arguments.
printf '%s\n' "$password" | "${engine[@]}" compose --env-file "$folder/stack.env" -f compose.staff-preview.yaml \
    exec -T -e PREVIEW_LOGIN="$login" -e PREVIEW_SEED="$seed" web sh -ec '
        read -r PREVIEW_PASSWORD
        export PREVIEW_PASSWORD
        exec python manage.py shell --verbosity 0 < /app/staff_preview/provision.py
    '
echo "Preview staff login created. Private password file: $target"
