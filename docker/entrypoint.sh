#!/bin/sh
# Run gliderbench as an ordinary user (PUID:PGID, default 1000:1000) that can still reach the
# Docker socket, so files in the mounted data folder belong to that user, not to root.
set -eu

if [ "$(id -u)" != "0" ]; then
    # Started with an explicit `user:`; nothing to hand over.
    exec gliderbench "$@"
fi

uid="${PUID:-1000}"
gid="${PGID:-1000}"

mkdir -p /data/runs /data/home /data/evaluator
# Not recursive: only the folders this image creates. A bind mount that ignores ownership
# (Docker Desktop) refuses or ignores this, which is fine.
chown "$uid:$gid" /data /data/runs /data/home /data/evaluator 2>/dev/null || true

groups="$gid"
if [ -S /var/run/docker.sock ]; then
    # Join whichever group owns the socket on this host, rather than asking for its id in .env.
    groups="$groups,$(stat -c %g /var/run/docker.sock)"
fi

# The Docker CLI keeps its config under $HOME; keep it out of the data folder.
export HOME=/tmp/gliderbench
mkdir -p "$HOME"
chown "$uid:$gid" "$HOME"

exec setpriv --reuid="$uid" --regid="$gid" --groups="$groups" --inh-caps=-all -- gliderbench "$@"
