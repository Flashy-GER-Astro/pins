#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
export PINS_PROFILE=mele TARGET_USER="$(id -un)" SETUP_ASTAP=true
source ./build-and-install-pins-x64.sh
source packaging/mele/build.sh
configure_profile
[[ "$BUILD_OS" == ubuntu:24.04 ]] || fail "This archive requires Ubuntu 24.04 amd64"
sha256sum --strict -c packages.sha256
while IFS=" " read -r hash path; do
  [[ "$path" =~ ^debs/[a-z0-9+.-]+\.deb$ ]] || fail "Unexpected package path"
  record_built_deb "$ROOT_DIR/$path"
done < packages.sha256
mkdir -p artifacts
run_as_root apt-get update
run_as_root apt-get install -y --no-install-recommends curl ca-certificates python3
install_built_packages
log "PINS ready at http://$(hostname):$TNS_PORT/"
