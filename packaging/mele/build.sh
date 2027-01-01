# shellcheck shell=bash
# Sourced by build-and-install-pins-x64.sh for PINS_PROFILE=mele only.
start_mele_build_session() {
  if awk '/MemTotal:/ { ram=$2 } /SwapTotal:/ { swap=$2 }
          END { exit !(ram <= 8388608 && swap < 2097152) }' /proc/meminfo; then
    warn "Low swap for an 8 GB build host. Consider 2-4 GB swap or BUILD_JOBS=1."
  fi

  is_truthy "${MELE_SUDO_KEEPALIVE:-true}" || return 0
  sudo -v
  # Refresh the existing terminal ticket only. Never prompt in the background.
  (
    trap 'if [[ -n "${timer:-}" ]]; then kill "$timer" 2>/dev/null || true; fi; exit 0' TERM
    while kill -0 "$$" 2>/dev/null; do
      sleep 60 &
      timer=$!
      wait "$timer"
      timer=
      kill -0 "$$" 2>/dev/null || break
      sudo -n -v || { warn "sudo refresh failed. Reattach to the build terminal."; break; }
    done
  ) &
  MELE_REFRESH_PID=$!
  trap 'kill "$MELE_REFRESH_PID" 2>/dev/null || true; wait "$MELE_REFRESH_PID" 2>/dev/null || true' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  trap 'exit 129' HUP
}

clone_mele_revision() {
  local url="$1" dir="$2" revision
  case "${url%.git}" in
    https://github.com/nitr57/pins.external) revision=84ca364409cf7346b8698e52b946d21498a5d102 ;;
    https://github.com/nitr57/ninaAPI) revision=f2c62bc9b8c4224c608292bc2d0d7332b456b9c5 ;;
    https://github.com/nitr57/N.I.N.A-Plugin-for-Touch-N-Stars) revision=d15748a5b6fadeb15e5ae7929cf4022bb79a25d6 ;;
    https://github.com/Touch-N-Stars/Touch-N-Stars) revision=6a3302119bfcf3af8755ec40762c90b544a362f4 ;;
    https://github.com/joxda/libXISF) revision=d12a4269b27b8b252ee9684f5af82cb9d15be966 ;;
    *) fail "No MeLE revision configured for $url" ;;
  esac
  git init -q "$dir"
  git -C "$dir" remote add origin "$url"
  git -C "$dir" fetch --depth 1 origin "$revision"
  git -C "$dir" checkout --detach "$revision"
}

mele_source_hash() {
  # Hash working files, including untracked sources, independently of Git HEAD.
  # Skip generated native outputs and documentation even after a docs-only commit.
  git ls-files -z --cached --others --exclude-standard -- . \
    ':!artifacts' ':!NOVAS31/build' ':!NOVAS31/cio_ra.bin' ':!NOVAS31/libnovas_c.so' \
    ':!SOFA/SOFA/src/*.o' ':!SOFA/SOFA/src/*.a' ':!SOFA/SOFA/src/*.so' ':!*.md' |
    LC_ALL=C sort -zu | python3 -c '
import hashlib, os, sys
digest = hashlib.sha256()
for path in sys.stdin.buffer.read().split(b"\0"):
    if path and os.path.isfile(path):
        with open(path, "rb") as f:
            digest.update(path + b"\0" + hashlib.file_digest(f, "sha256").digest())
print(digest.hexdigest())'
}

mele_native_ready() {
  native_target_matches "$OPENCV_INSTALL_PREFIX/lib/.pins-opencv-target" || return 1
  opencv_matches_required_version "$(get_local_opencv_pkgconfig_version)" || return 1
  [[ -f "$OPENCV_INSTALL_PREFIX/lib/libopencv_core.so" ]] || return 1
  if is_truthy "$INDI_ENABLE_XISF"; then
    native_target_matches "$LIBXISF_INSTALL_PREFIX/lib/.pins-xisf-target" || return 1
    activate_local_libxisf_environment
    [[ -f "$LIBXISF_INSTALL_PREFIX/lib/libXISF.so.0" ]] && libxisf_supports_required_api
  fi
}

prepare_mele_home() {
  # dpkg creates missing parents as root. Repair only these directories on upgrade.
  local path
  for path in "$TARGET_HOME/.local" "$TARGET_HOME/.local/share" "$TARGET_HOME/.config" \
              "$TARGET_HOME/.local/share/NINA" "$TARGET_HOME/.config/NINA"; do
    [[ ! -L "$path" ]] || fail "Refusing to change symlink: $path"
    if [[ ! -e "$path" ]]; then
      run_as_root runuser -u "$TARGET_USER" -- mkdir -p "$path"
    elif [[ -d "$path" && "$(stat -c %u "$path")" == 0 ]]; then
      run_as_root chown -h --from=root "$TARGET_USER:$TARGET_GROUP" "$path"
    fi
    run_as_root runuser -u "$TARGET_USER" -- test -w "$path" ||
      fail "Cannot write to $path as $TARGET_USER"
  done
}

configure_mele_target() {
  # Never interpolate arbitrary shell or systemd directives into a root unit.
  [[ "$INSTALL_DIRECTORY" =~ ^/[a-zA-Z0-9_./+-]+$ && "$PLUGINS_INSTALL_BASE" =~ ^/[a-zA-Z0-9_./+-]+$ ]] ||
    fail "Expected absolute installation paths without spaces or special characters"
  local config
  config="$(mktemp)"
  printf '%s\n' "$TARGET_USER" "$INSTALL_DIRECTORY" "$PLUGINS_INSTALL_BASE" > "$config"
  run_as_root install -Dm600 "$config" /etc/pins-mele/target
  printf '[Service]\nUser=%s\nGroup=%s\nWorkingDirectory=%s\nExecStart=%s/NINA\n' \
    "$TARGET_USER" "$TARGET_GROUP" "$INSTALL_DIRECTORY" "$INSTALL_DIRECTORY" > "$config"
  run_as_root install -Dm644 "$config" /etc/systemd/system/pins.service.d/target.conf
  rm -f "$config"
}

# Resolve the actual ABI packages behind the development symlinks on this host.
mele_runtime_packages() {
  local lib path owner packages=""
  for lib in "$@"; do
    path="$(gcc -print-file-name="$lib.so")"
    [[ "$path" == /* ]] || fail "Missing $lib.so"
    path="$(realpath -e "$path")" || fail "Broken link for $lib.so"
    owner="$(dpkg-query -S "$path")" || fail "No package owns $path"
    packages+="${packages:+, }${owner%%:*}"
  done
  printf '%s\n' "$packages"
}

build_mele_system_package() {
  local revision=255117eee7e58f016a7a19db5e598c973d652847
  local work="$ROOT_DIR/artifacts/mele-system" src stage app deb
  src="$work/source"
  stage="$work/package"
  app="$stage/opt/pins-mele"
  deb="$ROOT_DIR/artifacts/pins-mele-system_1.0.9+${BUILD_NUMBER}_amd64.deb"

  if [[ ! -d "$src/.git" ]]; then
    git clone --no-checkout https://github.com/Touch-N-Stars/pinsdaemon.git "$src"
  fi
  git -C "$src" cat-file -e "$revision^{commit}" || git -C "$src" fetch origin "$revision"
  rm -rf "$work/export"
  mkdir -p "$work/export"
  git -C "$src" archive "$revision" app requirements.txt systemd/sysupdate-api.service |
    tar -x -C "$work/export"

  rm -rf "$stage"
  mkdir -p "$stage/DEBIAN" "$stage/etc/pins-mele" "$stage/usr/sbin" "$stage/usr/lib/systemd/system" "$app"
  cp -r "$work/export/app" "$app/"
  cp packaging/mele/{mele,region,wifi,settings}.py "$app/"
  # Bundled wheels must match the system interpreter's minor version.
  local python_minor
  python_minor="$(/usr/bin/python3 -c 'import sys; print(sys.version_info.minor)')"
  /usr/bin/python3 -m venv --clear "$work/venv"
  "$work/venv/bin/pip" install --disable-pip-version-check --no-compile --target "$app" -r "$work/export/requirements.txt"
  # Console entry points reference the temporary build venv. The service uses python3 -m.
  rm -rf "$app/bin"
  install -m 755 packaging/mele/pins-mele "$stage/usr/sbin/"
  install -Dm644 packaging/mele/90-pins-mele-regdomain.rules "$stage/usr/lib/udev/rules.d/90-pins-mele-regdomain.rules"
  install -m 644 packaging/mele/*.service packaging/mele/*.timer packaging/mele/*.socket "$stage/usr/lib/systemd/system/"
  # This token alone cannot authorize regional changes.
  grep '^Environment="API_TOKEN=' "$work/export/systemd/sysupdate-api.service" |
    sed 's/^Environment="//;s/"$//' > "$stage/etc/pins-mele/device.env"
  chmod 600 "$stage/etc/pins-mele/device.env"
  install -m 755 packaging/mele/postinst packaging/mele/prerm "$stage/DEBIAN/"
  cat > "$stage/DEBIAN/control" <<EOF
Package: pins-mele-system
Version: 1.0.9+${BUILD_NUMBER}
Architecture: amd64
Maintainer: PINS Team
Depends: python3 (>= 3.$python_minor), python3 (<< 3.$((python_minor + 1))), network-manager, wpasupplicant, dnsmasq-base, iw, iproute2, astap-cli, avahi-daemon, avahi-utils, locales, tzdata, xkb-data, keyboard-configuration, console-setup
Conflicts: pinsdaemon
Description: MeLE system integration and Touch-N-Stars regional and Wi-Fi settings
EOF
  dpkg-deb --root-owner-group --build "$stage" "$deb"
  sha256sum "$deb" > "$deb.sha256"
  record_built_deb "$deb"
}

setup_mele_astap() (
  local data_dir="${1:-/usr/share/astap/data}"
  local catalog="${MELE_D20_DEB:-$ROOT_DIR/artifacts/d20_star_database.deb}"
  local expected=9ae31902423ed51bbab431db78f703b77a44169b76a66789f5dbf65e83f3baa7
  if ! is_truthy "$SETUP_ASTAP"; then
    return
  fi

  # Use only the catalogue files. No third-party package scripts run as root.
  if [[ "$(find "$data_dir" -maxdepth 1 -name 'd20_*.1476' -xtype f | wc -l)" -eq 1476 ]]; then
    return
  fi
  if [[ ! -f "$catalog" ]]; then
    [[ -z "${MELE_D20_DEB:-}" ]] || fail "Local D20 archive not found: $catalog"
    curl -fL --retry 3 https://downloads.sourceforge.net/project/astap-program/star_databases/d20_star_database.deb -o "$catalog.part"
    echo "$expected  $catalog.part" | sha256sum -c -
    mv "$catalog.part" "$catalog"
  fi
  echo "$expected  $catalog" | sha256sum -c -
  local tmp
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  dpkg-deb -x "$catalog" "$tmp"
  local tiles=("$tmp"/opt/astap/d20_*.1476)
  [[ ${#tiles[@]} == 1476 ]] || fail "Incomplete ASTAP D20 database"
  run_as_root cp --update=none "${tiles[@]}" "$data_dir/"
  [[ "$(find "$data_dir" -maxdepth 1 -name 'd20_*.1476' -xtype f | wc -l)" -eq 1476 ]] ||
    fail "Incomplete D20 installation in $data_dir"
)
