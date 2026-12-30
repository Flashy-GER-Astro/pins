#!/bin/bash
# Local regression tests. No network, package installation or sudo ticket needed.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PINS_PROFILE=mele
source build-and-install-pins-x64.sh
source packaging/mele/build.sh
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
  sudo() { echo "$*" >> "$tmp/refresh"; }
  sleep() { command sleep 0.05; }
  start_mele_build_session
  echo "$MELE_REFRESH_PID" > "$tmp/pid"
  for ((i=0; i<100; i++)); do
    [[ "$(wc -l < "$tmp/refresh")" -ge 2 ]] && break
    sleep 1
  done
)
grep -qx -- '-v' refresh
grep -qx -- '-n' refresh
if kill -0 "$(cat pid)" 2>/dev/null; then
  echo "sudo refresh process still running" >&2
  exit 1
fi
echo "MeLE build checks passed"
