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
