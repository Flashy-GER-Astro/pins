#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
export PINS_PROFILE=mele TARGET_USER="$(id -un)" SETUP_ASTAP=true
source ./build-and-install-pins-x64.sh
source packaging/mele/build.sh
configure_profile
target="$(<target-os)"
[[ "$BUILD_OS" == "$target" ]] || fail "Archive requires $target amd64, detected $BUILD_OS"
expected=(indi-bin libindi-data libindi-dev libindi1 pins pins-mele-indi pins-mele-native
          pins-mele-system pins-plugin-ninaapi pins-plugin-touch-n-stars)
for package in "${expected[@]}"; do
  grep -Eq "^[0-9a-f]{64}  debs/$package\.deb$" packages.sha256 ||
    fail "Missing checksum for $package"
done
[[ "$(wc -l < packages.sha256)" -eq "${#expected[@]}" ]] || fail "Unexpected package count"
sha256sum --strict -c packages.sha256
while IFS=" " read -r hash path; do
  [[ "$path" =~ ^debs/[a-z0-9+.-]+\.deb$ ]] || fail "Unexpected package path"
  record_built_deb "$ROOT_DIR/$path"
done < packages.sha256
mkdir -p artifacts
run_as_root apt-get update
run_as_root apt-get install -y --no-install-recommends curl ca-certificates python3
install_built_packages
bash packaging/mele/check-installed.sh
show_mele_admin_settings
log "PINS ready at http://$(hostname):$TNS_PORT/"
