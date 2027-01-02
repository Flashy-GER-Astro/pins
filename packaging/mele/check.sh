#!/usr/bin/env bash
# Run from the repository root on Ubuntu 24.04 or 26.04 with pins-mele-system installed.
# This check never changes the host network, credentials or sensor files.
set -euo pipefail
source packaging/mele/pins-mele

# Stop at the first side effect. Never create a directory or modify Samba.
(
  cat() { echo testuser; }
  head() { echo testuser; }
  getent() { echo 'testuser:x:1000:1000::/home/testuser:/bin/bash'; }
  runuser() { echo "${!#}"; exit 0; }
  [[ "$(samba samba-on /home/testuser/Images/)" == /home/testuser/Images ]]
  if (samba samba-on /home/testuser/../outside) 2>/dev/null; then exit 1; fi
)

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
  adapters=$'wlp2s0:wifi:disconnected\nwlan1:wifi:unmanaged'
  address=""
  nmcli() {
    case "$*" in
      "-t -f DEVICE,TYPE,STATE device status") echo "$adapters" ;;
      "connection up id PINS-MeLE ifname wlp2s0") echo started ;;
      *) exit 2 ;;
    esac
  }
  ip() {
    case "$*" in
      "-4 route show default") echo "$test_route" ;;
      "-o link show dev eth0") echo '<UP,LOWER_UP>' ;;
      "-o -4 addr show dev eth0") echo "$address" ;;
      *) exit 2 ;;
    esac
  }
  cat() { echo wlp2s0; }

  [[ "$(wifi_device)" == wlp2s0 ]]
  if wifi_device wlan1; then exit 1; fi
  [[ "$(fallback)" == started ]]
  adapters=$'wlp2s0:wifi:disconnected\nwlan1:wifi:connecting (configuring)'
  [[ -z "$(fallback)" ]]
  adapters=$'wlp2s0:wifi:disconnected\neth0:ethernet:connected'
  [[ -z "$(fallback)" ]]
  adapters=$'wlp2s0:wifi:disconnected\neth0:ethernet:unmanaged'
  address="2: eth0 inet 169.254.1.1/16 scope link eth0"
  [[ -z "$(fallback)" ]]
  address=""
  [[ "$(fallback)" == started ]]
  test_route="default via 192.0.2.1 dev eth0"
  [[ -z "$(fallback)" ]]
  test_route=""
  (cat() { return 1; }; fallback)
  adapters=""
  [[ -z "$(fallback)" ]]
)

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/pins-mele python3 - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from subprocess import TimeoutExpired
from fastapi import HTTPException
from mele import cpu_temperature, app, samba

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
    (zone / "temp").unlink()
    (chip / "temp1_label").write_text("Core 0")
    (chip / "temp1_input").write_text("40000")
    (chip / "temp2_label").write_text("Core 1")
    (chip / "temp2_input").write_text("45000")
    assert cpu_temperature(root) == (45, "coretemp-core")
    for driver in ("k10temp", "zenpower"):
        (chip / "name").write_text(driver)
        (chip / "temp1_label").write_text("Tctl")
        (chip / "temp2_label").write_text("Tdie")
        assert cpu_temperature(root) == (45, driver + "-Tdie")
        (chip / "temp2_label").write_text("unrelated")
        assert cpu_temperature(root) == (40, driver + "-Tctl")

for error in (TimeoutExpired("systemctl", 4), OSError()):
    with patch.object(Path, "is_file", return_value=True), patch("mele.subprocess.run", side_effect=error):
        try:
            samba()
        except HTTPException as exc:
            assert exc.status_code == 503
        else:
            raise AssertionError("Expected HTTP 503")

assert [(r.path, r.methods) for r in app.routes if r.methods != {"GET"}] == [
    ("/system/admin-protection", {"PUT"}),
    ("/system/time", {"POST"}),
    ("/system/swap", {"PUT"}),
    ("/system/power", {"POST"}),
    ("/system/localization", {"PUT"}),
    ("/packages/indi3rdparty/install", {"POST"}),
    ("/packages/astap/stardatabases/install", {"POST"}),
    ("/samba", {"POST"}),
    ("/updates/install", {"POST"}),
    ("/wifi/connect", {"POST"}),
    ("/wifi/hotspot/settings", {"POST"}),
    ("/wifi/mode", {"PUT"}),
    ("/wifi/disable", {"POST"}),
]
PY
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/pins-mele python3 packaging/mele/check-region.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/pins-mele python3 packaging/mele/check-wifi.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/pins-mele python3 packaging/mele/check-astap.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/pins-mele python3 packaging/mele/check-indi.py
PYTHONDONTWRITEBYTECODE=1 python3 packaging/mele/check-updates.py
PYTHONDONTWRITEBYTECODE=1 python3 packaging/mele/check-system-actions.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/pins-mele python3 packaging/mele/check-admin-protection.py
echo "MeLE offline checks passed"
