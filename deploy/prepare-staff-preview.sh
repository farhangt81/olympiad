#!/usr/bin/env bash
# Run from the project root, as the operator. May use sudo for Docker only.
set -euo pipefail
umask 077
host=${1:?Supply the separate preview hostname}
release=${2:?Supply the matching web and proxy image tag}
[[ $host =~ ^[a-z0-9][a-z0-9-]*\.talayiha\.school$ && $host != www.talayiha.school ]] ||
    [[ $host =~ ^olympiad-preview\.[0-9]+-[0-9]+-[0-9]+-[0-9]+\.nip\.io$ ]]
[[ $release =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*$ ]]
engine=(docker)
if ! docker info >/dev/null 2>&1; then engine=(sudo -n docker); fi
"${engine[@]}" image inspect "olympiad-web:$release" "olympiad-proxy:$release" postgres:17 >/dev/null
gate=$(openssl rand -hex 18)
hash=$(printf '%s\n' "$gate" | "${engine[@]}" run -i --rm --pull never --network none \
    --entrypoint caddy "olympiad-proxy:$release" hash-password)
[[ $hash =~ ^\$2[aby]\$[0-9]{2}\$[./A-Za-z0-9]{53}$ ]]

folder=.local/staff-preview
mkdir -p .local
mkdir -m 700 "$folder"
printf '%s\n' "$gate" > "$folder/gate-password"
{
    printf 'PREVIEW_HOST=%s\nPREVIEW_RELEASE=%s\n' "$host" "$release"
    printf "PREVIEW_GATE_HASH='%s'\n" "$hash"
    for var in PREVIEW_SECRET PREVIEW_DB_PASSWORD PREVIEW_ADMIN_PASSWORD; do
        value=$(openssl rand -hex 40)
        printf '%s=%s\n' "$var" "$value"
    done
} > "$folder/stack.env"
echo "Prepared $folder for $host. No containers or routes changed."
