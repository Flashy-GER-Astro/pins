#!/usr/bin/env bash
# Run from the repository root on Ubuntu 24.04 with pins-mele-system installed.
# This check never changes the host network, credentials or sensor files.
set -euo pipefail
source packaging/mele/pins-mele

write_hotspot | nmcli --offline connection modify connection.id PINS-MeLE | python3 -c '
import configparser
import sys
config = configparser.ConfigParser()
config.read_file(sys.stdin)
assert config["wifi"]["mode"] == "ap"
assert config["wifi-security"]["key-mgmt"] == "wpa-psk"
assert len(config["wifi-security"]["psk"]) == 24
assert config["ipv4"]["method"] == "shared"
assert not config["connection"].getboolean("autoconnect")
'

(
  test_route=""
  test_states="wifi:disconnected"
  adapters=$'eth0:ethernet:connected\nwlp2s0:wifi:disconnected\nwlan1:wifi:unmanaged'
  nmcli() {
    case "$*" in
      "-t -f TYPE,STATE device status") echo "$test_states" ;;
      "-t -f DEVICE,TYPE,STATE device status") echo "$adapters" ;;
      "connection up id PINS-MeLE ifname wlp2s0") echo started ;;
      *) exit 2 ;;
    esac
  }
  ip() { echo "$test_route"; }
  cat() { echo wlp2s0; }

  [[ "$(wifi_device)" == wlp2s0 ]]
  if wifi_device wlan1; then exit 1; fi
  [[ "$(fallback)" == started ]]
  test_states="wifi:connecting (configuring)"
  [[ -z "$(fallback)" ]]
  test_states="ethernet:connected"
  [[ -z "$(fallback)" ]]
  test_states="wifi:disconnected"
  test_route="default via 192.0.2.1 dev eth0"
  [[ -z "$(fallback)" ]]
  test_route=""
  adapters=""
  [[ -z "$(fallback)" ]]
)

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/pins-mele python3 - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from mele import cpu_temperature, app

with TemporaryDirectory() as tmp:
    root = Path(tmp)
    zone = root / "thermal/thermal_zone0"
    zone.mkdir(parents=True)
    (zone / "type").write_text("acpitz")
    (zone / "temp").write_text("20000")
    assert cpu_temperature(root) is None
    (zone / "type").write_text("x86_pkg_temp")
    assert cpu_temperature(root) == (20, "x86_pkg_temp")
    chip = root / "hwmon/hwmon7"
    chip.mkdir(parents=True)
    (chip / "name").write_text("coretemp")
    (chip / "temp3_label").write_text("Package id 0")
    (chip / "temp3_input").write_text("51625")
    assert cpu_temperature(root) == (51.625, "coretemp")
    (chip / "temp3_input").write_text("invalid")
    assert cpu_temperature(root) == (20, "x86_pkg_temp")

assert all(route.methods == {"GET"} for route in app.routes)
PY
echo "MeLE offline checks passed"
