# shellcheck shell=bash
# Sourced by build-and-install-pins-x64.sh for PINS_PROFILE=mele only.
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

build_mele_system_package() {
  local revision=255117eee7e58f016a7a19db5e598c973d652847
  local work="$ROOT_DIR/artifacts/mele-system" src stage app deb
  src="$work/source"
  stage="$work/package"
  app="$stage/opt/pins-mele"
  deb="$ROOT_DIR/artifacts/pins-mele-system_1.0.6+${BUILD_NUMBER}_amd64.deb"

  if [[ ! -d "$src/.git" ]]; then
    git clone --no-checkout https://github.com/Touch-N-Stars/pinsdaemon.git "$src"
  fi
  git -C "$src" cat-file -e "$revision^{commit}" || git -C "$src" fetch origin "$revision"
  mkdir -p "$work/export"
  git -C "$src" archive "$revision" app requirements.txt systemd/sysupdate-api.service |
    tar -x -C "$work/export"

  rm -rf "$stage"
  mkdir -p "$stage/DEBIAN" "$stage/etc/pins-mele" "$stage/usr/sbin" "$stage/usr/lib/systemd/system" "$app"
  cp -r "$work/export/app" "$app/"
  cp packaging/mele/mele.py "$app/"
  python3 -m venv "$work/venv"
  "$work/venv/bin/pip" install --disable-pip-version-check --no-compile --target "$app" -r "$work/export/requirements.txt"
  install -m 755 packaging/mele/pins-mele "$stage/usr/sbin/"
  install -m 644 packaging/mele/*.service packaging/mele/*.timer "$stage/usr/lib/systemd/system/"
  printf '%s\n' "$TARGET_USER" > "$stage/etc/pins-mele/account"
  # Shared Vue compatibility token for status endpoints only.
  grep '^Environment="API_TOKEN=' "$work/export/systemd/sysupdate-api.service" |
    sed 's/^Environment="//;s/"$//' > "$stage/etc/pins-mele/device.env"
  chmod 600 "$stage/etc/pins-mele/device.env"
  install -m 755 packaging/mele/postinst packaging/mele/prerm "$stage/DEBIAN/"
  cat > "$stage/DEBIAN/control" <<EOF
Package: pins-mele-system
Version: 1.0.6+${BUILD_NUMBER}
Architecture: amd64
Maintainer: PINS Team
Depends: python3 (>= 3.12), python3 (<< 3.13), network-manager, wpasupplicant, dnsmasq-base, iw, iproute2, astap-cli, avahi-daemon, avahi-utils
Conflicts: pinsdaemon
Description: MeLE system integration and read-only Touch-N-Stars status API
EOF
  dpkg-deb --root-owner-group --build "$stage" "$deb"
  sha256sum "$deb" > "$deb.sha256"
  record_built_deb "$deb"
}

setup_mele_astap() {
  local data_dir="${1:-/usr/share/astap/data}"
  local catalog="$ROOT_DIR/artifacts/d20_star_database.deb"
  local expected=9ae31902423ed51bbab431db78f703b77a44169b76a66789f5dbf65e83f3baa7
  if ! is_truthy "$SETUP_ASTAP"; then
    return
  fi

  # Use only the catalogue files. No third-party package scripts run as root.
  if [[ "$(find "$data_dir" -maxdepth 1 -name 'd20_*.1476' -xtype f | wc -l)" -eq 1476 ]]; then
    return
  fi
  if [[ ! -f "$catalog" ]]; then
    curl -fL --retry 3 https://downloads.sourceforge.net/project/astap-program/star_databases/d20_star_database.deb -o "$catalog.part"
    echo "$expected  $catalog.part" | sha256sum -c -
    mv "$catalog.part" "$catalog"
  fi
  echo "$expected  $catalog" | sha256sum -c -
  local tmp
  tmp="$(mktemp -d)"
  dpkg-deb -x "$catalog" "$tmp"
  local tiles=("$tmp"/opt/astap/d20_*.1476)
  [[ ${#tiles[@]} == 1476 ]] || fail "Incomplete ASTAP D20 database"
  run_as_root cp -n "${tiles[@]}" "$data_dir/"
  rm -rf "$tmp"
  [[ "$(find "$data_dir" -maxdepth 1 -name 'd20_*.1476' -xtype f | wc -l)" -eq 1476 ]] ||
    fail "Incomplete D20 installation in $data_dir"
}
