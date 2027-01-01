#!/bin/bash
# Local regression tests. No network, package installation or sudo ticket needed.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PINS_PROFILE=mele
source build-and-install-pins-x64.sh
source packaging/mele/build.sh
# Exercise both releases independently of the test host.
(
  unset CMAKE_POLICY_VERSION_MINIMUM
  configure_build_os ubuntu 24.04
  [[ "$BUILD_OS" == ubuntu:24.04 && -z "${CMAKE_POLICY_VERSION_MINIMUM:-}" ]]
  OPENCV_REQUIRED_VERSION=4.11.0
  args=()
  opencv_profile_options args
  [[ "${args[*]}" == *-DCPU_BASELINE=SSE4_2* && "${args[*]}" != *WITH_FFMPEG* ]]
  printf '%s\n' "${args[@]}" | grep -Fxq -- '-DCPU_DISPATCH='
  CFLAGS="-O2 -march=native"
  CXXFLAGS="-march=x86-64-v3"
  configure_mele_cpu
  [[ "$CFLAGS" == "-O2 -march=native -march=x86-64-v2 -mtune=generic" ]]
  [[ "$CXXFLAGS" == "-march=x86-64-v3 -march=x86-64-v2 -mtune=generic" ]]
  if (CFLAGS=-mavx2 configure_mele_cpu); then
    echo "MeLE accepted an unconditional AVX2 requirement" >&2
    exit 1
  fi
  configure_build_os ubuntu 26.04
  [[ "$BUILD_OS" == ubuntu:26.04 && "$CMAKE_POLICY_VERSION_MINIMUM" == 3.5 ]]
  args=()
  opencv_profile_options args
  [[ "${args[*]}" == *-DWITH_FFMPEG=OFF* && "${args[*]}" == *-DCPU_BASELINE=SSE4_2* ]]
  args=()
  PINS_PROFILE=full opencv_profile_options args
  [[ ${#args[@]} == 0 ]]
  OPENCV_REQUIRED_VERSION=4.13.0 opencv_profile_options args
  [[ "${args[*]}" != *WITH_FFMPEG* ]]
  if (TARGET_RUNTIME=linux-arm64 DEB_ARCH=arm64 configure_profile); then
    echo "MeLE accepted an ARM target" >&2
    exit 1
  fi
  if (configure_build_os ubuntu 26.10) || (configure_build_os debian 24.04); then
    echo "MeLE accepted an unsupported OS" >&2
    exit 1
  fi

  gcc() { echo "/usr/lib/${1#*=}"; }
  realpath() { echo "$2.1"; }
  dpkg-query() {
    case "$2" in
      */libicuuc.so.1) echo "libicu78:amd64: $2" ;;
      */libraw.so.1) echo "libraw23t64:amd64: $2" ;;
      *) return 1 ;;
    esac
  }
  [[ "$(mele_runtime_packages libicuuc libraw)" == "libicu78, libraw23t64" ]]
  if (mele_runtime_packages missing); then
    echo "Accepted an unowned shared library" >&2
    exit 1
  fi
)
configure_profile

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
(
  run_as_root() { "$@"; }
  if native_target_matches missing; then exit 1; fi
  echo -march=x86-64-v3 > old-target
  if native_target_matches old-target; then exit 1; fi
  record_native_target new-target
  native_target_matches new-target

  # A build host can execute a v3 binary even when the MeLE cannot.
  mkdir incompatible
  gcc -x c - -Wl,-z,x86-64-v3 -o incompatible/test <<<'int main(void) { return 0; }'
  if python3 "$ROOT_DIR/packaging/mele/check-isa.py" incompatible >isa.log 2>&1; then
    echo "MeLE accepted a v3 executable" >&2
    exit 1
  fi
  grep -q 'require more than x86-64-v2' isa.log
)
# The same package must work for different accounts, including homes outside /home.
(
  mkdir -p artifacts packaging "$tmp/package/pins"
  ln -s "$ROOT_DIR/packaging/mele" packaging/mele
  ln -s "$ROOT_DIR/packaging/debian" packaging/debian
  ln -s "$ROOT_DIR/packaging/systemd" packaging/systemd
  TARGET_USER=examplebuild
  TARGET_GROUP=examplegroup
  INSTALL_DIRECTORY=/srv/observatory/examplebuild/pins
  PACKAGE_ROOT="$tmp/package"
  DEB_ROOT="$tmp/stage"
  PACKAGE_VERSION=1.0
  PINS_MELE_RELEASE_TAG=v1.2.3-x64
  echo "$INSTALL_DIRECTORY" > "$PACKAGE_ROOT/pins/.install_path"
  echo "$INSTALL_DIRECTORY" > "$PACKAGE_ROOT/pins/debug.pdb"
  touch "$PACKAGE_ROOT/pins/NINA"
  mele_runtime_packages() { echo libicu78; }
  package_core_pins
  grep -qw libhidapi-dev "$DEB_ROOT/DEBIAN/control"
  [[ -f "$DEB_ROOT/usr/lib/pins-mele/core/NINA" && ! -e "$DEB_ROOT/srv" ]]
  grep -Fxq "$PINS_MELE_RELEASE_TAG" "$DEB_ROOT/usr/lib/pins-mele/release-tag"
  if grep -rE 'examplebuild|examplegroup|/home/pi' "$DEB_ROOT"; then
    echo "Build account leaked into the package" >&2
    exit 1
  fi
  run_as_root() { cp "$3" "$tmp/${4##*/}"; }
  PLUGINS_INSTALL_BASE=/srv/observatory/examplebuild/plugins
  configure_mele_target
  grep -qx 'User=examplebuild' target.conf
  grep -qx 'Group=examplegroup' target.conf
  grep -qx 'ExecStart=/srv/observatory/examplebuild/pins/NINA' target.conf
  grep -qx "$PLUGINS_INSTALL_BASE" target
)
unlink packaging/mele
unlink packaging/debian
unlink packaging/systemd
git init -q
mkdir -p packaging/mele/subdir artifacts
echo source > sample.cs
git add sample.cs
initial="$(mele_source_hash)"
echo docs > packaging/mele/README.md
echo build > artifacts/generated.cs
[[ "$initial" == "$(mele_source_hash)" ]]
echo new > packaging/mele/subdir/tool
[[ "$initial" != "$(mele_source_hash)" ]]
unlink packaging/mele/subdir/tool
echo edit >> sample.cs
[[ "$initial" != "$(mele_source_hash)" ]]

# Exercise the refresh loop with a short clock and a fake sudo executable.
(
  sudo() { local IFS=' '; printf '%s\n' "$*" >> "$tmp/refresh"; }
  sleep() { command sleep 0.05; }
  start_mele_build_session
  echo "$MELE_REFRESH_PID" > "$tmp/pid"
  for ((i=0; i<100; i++)); do
    [[ "$(wc -l < "$tmp/refresh")" -ge 2 ]] && break
    sleep 1
  done
)
grep -qx -- '-v' refresh
grep -qx -- '-n -v' refresh
if kill -0 "$(cat pid)" 2>/dev/null; then
  echo "sudo refresh process still running" >&2
  exit 1
fi
echo "MeLE build checks passed"
