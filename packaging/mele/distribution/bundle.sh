#!/usr/bin/env bash
# Run on a clean, disposable runner matching the target Ubuntu release.
set -Eeuo pipefail
export PINS_PROFILE=mele BUILD_JOBS="$(nproc)"
export OPENCV_INSTALL_PREFIX=/opt/pins-native LIBXISF_INSTALL_PREFIX=/opt/pins-native
export BUILD_NUMBER="$(date +%s)"
source ./build-and-install-pins-x64.sh
source packaging/mele/build.sh
source packaging/mele/drivers.sh
configure_profile
[[ "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+-x64$ ]] || fail "Invalid tag"
check_required_repo_layout
build_packages

name="pins-${TAG#v}-ubuntu${BUILD_OS#ubuntu:}-amd64"
bundle="$ROOT_DIR/artifacts/$name"
out="$ROOT_DIR/artifacts/release"
mkdir -p "$bundle/debs" "$bundle/packaging/mele" "$out"
printf '%s\n' "$BUILD_OS" > "$bundle/target-os"
for deb in "${BUILT_DEBS[@]}"; do
  package="$(dpkg-deb -f "$deb" Package)"
  cp "$deb" "$bundle/debs/$package.deb"
done
for package in pins pins-mele-system pins-mele-indi pins-plugin-ninaapi pins-plugin-touch-n-stars \
               indi-bin libindi1 libindi-data libindi-dev; do
  require_file "$bundle/debs/$package.deb"
done

# These libraries were installed by CMake on the builder, outside Ubuntu's packages.
stage="$ROOT_DIR/artifacts/native"
mkdir -p "$stage/DEBIAN" "$stage/opt/pins-native/lib"
cp -a /opt/pins-native/lib/{libopencv_*,libXISF}.so* "$stage/opt/pins-native/lib/"
deps="$(python3 packaging/mele/distribution/runtime-deps.py)"
cat > "$stage/DEBIAN/control" <<EOF
Package: pins-mele-native
Version: $PACKAGE_VERSION
Architecture: amd64
Maintainer: PINS Team
Depends: $deps
Description: Private OpenCV and LibXISF runtime for PINS
EOF
dpkg-deb --root-owner-group --build "$stage" "$bundle/debs/pins-mele-native.deb"

cp build-and-install-pins-x64.sh packaging/mele/distribution/install.sh "$bundle/"
cp packaging/mele/{build,check-installed,check-drivers}.sh "$bundle/packaging/mele/"
cp packaging/mele/distribution/INSTALL_*.md "$out/"
cp "$out"/INSTALL_*.md "$bundle/"
printf 'Tag %s\nApplication %s\nPackaging %s\n' "$TAG" "$(git rev-parse HEAD)" "$GITHUB_SHA" > "$bundle/BUILD.txt"
(cd "$bundle" && sha256sum debs/*.deb > packages.sha256)
tar -C artifacts -czf "$out/$name.tar.gz" "$name"
(cd "$out" && sha256sum *.tar.gz INSTALL_*.md > SHA256SUMS)
