#!/usr/bin/env bash
# Only for the disposable Ubuntu release container. Keep the mounted checkout
# owned by the runner, and run the existing packaging script as that uid.
set -euo pipefail
[[ -f /.dockerenv && "$PWD" == /source && "$EUID" == 0 ]]
uid=$(stat -c %u .)
(( uid > 0 ))
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends sudo ca-certificates git git-lfs python3
if ! getent passwd "$uid" >/dev/null; then
  useradd -m -u "$uid" builder
fi
user=$(id -nu "$uid")
printf '%s ALL=(root) NOPASSWD: ALL\n' "$user" > /etc/sudoers.d/pins-builder
chmod 0440 /etc/sudoers.d/pins-builder
exec runuser -u "$user" -- bash packaging/mele/distribution/bundle.sh
