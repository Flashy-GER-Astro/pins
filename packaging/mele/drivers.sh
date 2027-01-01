# shellcheck shell=bash
# Use the freshly staged INDI headers and libraries, even on first installation.
build_mele_drivers() {
  local revision=77908e37a5bdbbe7547de2386e220a52a365491a
  local src="$ROOT_DIR/artifacts/src/indi-3rdparty"
  local work="$ROOT_DIR/artifacts/mele-drivers" component brand
  local stage="$work/package" prefix="$work/sdk" core="$work/core"
  [[ "$INDI_VERSION" == 2.1.9 ]] || fail "Review the MeLE driver revision before changing INDI Core"
  if [[ ! -d "$src/.git" ]]; then
    git clone --depth 1 --branch v2.1.9 https://github.com/indilib/indi-3rdparty.git "$src"
  fi
  [[ "$(git -C "$src" rev-parse HEAD)" == "$revision" ]] || fail "Unexpected indi-3rdparty revision"
  mkdir -p "$work"
  rm -rf "$stage" "$prefix" "$core"
  mkdir -p "$stage/DEBIAN" "$prefix" "$core"
  cp -a "$INDI_DEB_ROOT"/{lib,dev}/usr/. "$core/"
  # PINS also probes native camera SDKs independently of the selected INDI drivers.
  local sdks=(libasi libplayerone libsvbony libtoupcam libastroasis libqhy
              libatik libaltaircam libmallincam libnncam libogmacam libomegonprocam libsvbonycam)
  for component in "${sdks[@]}"; do
    local firmware=()
    if [[ "$component" == libqhy ]]; then
      firmware=(-DINDI_INSTALL_FIRMWARE=OFF)
    fi
    cmake --fresh -S "$src/$component" -B "$work/$component" -G Ninja \
      -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_LIBDIR=lib \
      -DINDI_INSTALL_UDEV_RULES=OFF "${firmware[@]}"
    cmake --build "$work/$component" --parallel "$BUILD_JOBS"
    cmake --install "$work/$component"
  done
  local options=()
  local -x CPATH="$prefix/include:$core/include${CPATH:+:$CPATH}"
  for component in asi playerone svbony astroasis qhy gphoto eqmod toupbase atik sx beefocus bresserexos2 celestronaux; do
    options=()
    if [[ "$component" == gphoto || "$component" == sx ]]; then
      options=(-DINDI_INSTALL_UDEV_RULES=OFF)
    fi
    if [[ "$component" == toupbase ]]; then
      for brand in ALTAIRCAM BRESSERCAM MALLINCAM MEADECAM NNCAM OGMACAM OMEGONPROCAM STARSHOOTG TSCAM SVBONYCAM; do
        options+=("-DWITH_$brand=OFF")
      done
    fi
    cmake --fresh -S "$src/indi-$component" -B "$work/indi-$component" -G Ninja \
      -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
      -DCMAKE_PREFIX_PATH="$prefix;$core" -DCMAKE_INSTALL_RPATH=/usr/lib/pins-indi \
      "${options[@]}"
    cmake --build "$work/indi-$component" --parallel "$BUILD_JOBS"
    DESTDIR="$stage" cmake --install "$work/indi-$component"
  done
  package_mele_drivers "$stage" "$prefix" "$src" "${sdks[@]}"
}

package_mele_drivers() {
  local stage="$1" prefix="$2" src="$3"
  shift 3
  local fx="$ROOT_DIR/artifacts/src/libusb-fx" private="$stage/usr/lib/pins-indi"
  local rules="$stage/usr/lib/udev/rules.d" docs="$stage/usr/share/doc/pins-mele-indi"
  local version="$INDI_VERSION+$BUILD_NUMBER" component
  local deb="$ROOT_DIR/artifacts/pins-mele-indi_${version}_amd64.deb"
  mkdir -p "$private" "$rules" "$docs"
  find "$stage/usr/bin" -type f ! -name 'indi_*' -delete
  # The SX adaptive optics executable has no supported device role here.
  rm -f "$stage/usr/bin/indi_sx_ao"
  # Optional drivers use the PINS manifest. Do not advertise inactive binaries to other clients.
  rm -f "$stage/usr/share/indi"/indi_{atik,sx,beefocus,bresserexos2,celestronaux}.xml
  cp -a "$prefix/lib/"*.so* "$private/"

  # Ubuntu's fxload lacks FX3. Keep the libusb example private to QHY.
  if [[ ! -d "$fx/.git" ]]; then
    git clone --depth 1 --branch v1.0.27 https://github.com/libusb/libusb.git "$fx"
  fi
  [[ "$(git -C "$fx" rev-parse HEAD)" == d52e355daa09f17ce64819122cb067b8a2ee0d4b ]] ||
    fail "Unexpected libusb revision"
  (
    cd "$fx" || exit 1
    autoreconf -fi
    ./configure
    gcc "${MELE_CPU_FLAGS[@]}" -std=gnu17 -O2 -I. -I/usr/include/libusb-1.0 examples/{ezusb,fxload}.c -o "$private/fxload" -lusb-1.0
  )
  cp "$fx"/examples/{fxload.c,ezusb.c,ezusb.h} "$docs/"
  cp "$src/LICENSE" "$docs/"
  for component in "$@" \
                   indi-asi indi-playerone indi-svbony indi-toupbase indi-astroasis indi-qhy indi-gphoto indi-eqmod \
                   indi-atik indi-sx indi-beefocus indi-bresserexos2 indi-celestronaux; do
    cp "$src/debian/$component/"*copyright "$docs/$component.copyright"
  done
  mkdir -p "$private/qhy"
  cp -r "$src/libqhy/firmware/." "$private/qhy/"
  # Preserve loader order, match only the USB device itself, discard duplicate
  # rules and skip QHY492.img (missing from the pinned SDK).
  {
    echo 'ACTION!="add", GOTO="pins_qhy_end"'
    echo 'SUBSYSTEM!="usb", GOTO="pins_qhy_end"'
    echo 'ENV{DEVTYPE}!="usb_device", GOTO="pins_qhy_end"'
    awk '/^ATTRS.*RUN\+=/ && !/QHY492.img/ && !seen[$0]++' "$src/libqhy/85-qhyccd.rules" |
      sed 's/ATTRS{/ATTR{/g; s|/sbin/fxload|/usr/lib/pins-indi/fxload|g; s|/lib/firmware/qhy/|/usr/lib/pins-indi/qhy/|g; s/-D \$env{DEVNAME}/-p $env{BUSNUM},$env{DEVNUM}/g'
    echo 'LABEL="pins_qhy_end"'
  } > "$rules/85-pins-qhy.rules"
  install -m644 packaging/mele/99-pins-astro.rules "$rules/"
  udevadm verify "$rules/"*.rules
  install -Dm644 packaging/mele/indi-groups.conf "$stage/usr/lib/systemd/system/pins.service.d/indi-groups.conf"
  python3 packaging/mele/indi.py "$stage"
  local camera_packages
  camera_packages="$(mele_runtime_packages libcfitsio libgphoto2 libgphoto2_port libraw libnova libjpeg libgsl)"
  cat > "$stage/DEBIAN/control" <<EOF
Package: pins-mele-indi
Version: $version
Architecture: amd64
Maintainer: PINS Team
Depends: indi-bin (= $version), libindi1 (= $version), udev, libusb-1.0-0, libudev1, $camera_packages, libstdc++6, libgcc-s1, libc6
Description: Selected INDI drivers and USB access for the MeLE PINS service
EOF
  dpkg-deb --root-owner-group --build "$stage" "$deb"
  sha256sum "$deb" > "$deb.sha256"
  record_built_deb "$deb"
}
