"""NetworkManager support for the MeLE wizard, settings service and one-shot SSH helper."""
import csv
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
import uuid

if __name__ == "__main__":
    sys.path.insert(0, "/opt/pins-mele")
from region import run, serve_once

SOCKET = "/run/pins-mele-wifi.sock"
PROFILES = Path("/etc/NetworkManager/system-connections")
AP = PROFILES / "pins-mele.nmconnection"
MODE = Path("/run/pins-mele-hotspot")
BANDS = {"2.4GHz": "bg", "5GHz": "a"}


def nm(*args, timeout=8):
    return run("nmcli", *args, timeout=timeout)


def rows(output):
    return csv.reader(output.splitlines(), delimiter=":", escapechar="\\", quoting=csv.QUOTE_NONE)


def device(requested=None):
    for name, kind, state in rows(nm("-t", "-f", "DEVICE,TYPE,STATE", "device", "status")):
        if kind == "wifi" and state not in ("unmanaged", "unavailable") and requested in (None, name):
            return name
    raise ValueError("No managed Wi-Fi adapter / Kein verfügbarer WLAN-Adapter")


def scan(interface):
    args = ("-t", "-f", "SIGNAL,CHAN,SECURITY,SSID", "device", "wifi", "list", "ifname", interface, "--rescan")
    try:
        output = nm(*args, "yes", timeout=9)
    except subprocess.SubprocessError:
        # A headless service may only read NetworkManager's scan cache.
        output = nm(*args, "no", timeout=3)
    found = []
    for signal, channel, security, ssid in rows(output):
        if ssid and signal.isdigit():
            found.append(dict(ssid=ssid, signal_strength=int(signal),
                              channel=int(channel) if channel.isdigit() else None,
                              encrypted=security not in ("", "--")))
    return sorted(found, key=lambda x: -x["signal_strength"])


def channels(interface):
    result = {key: [] for key in BANDS}
    match = re.search(r"\bwiphy (\d+)", run("iw", "dev", interface, "info"))
    if match:
        for line in run("iw", "phy", "phy" + match[1], "channels").splitlines():
            item = re.search(r"(\d+) MHz \[(\d+)\]", line)
            if item and not re.search("disabled|no IR|radar", line, re.I):
                freq = int(item[1])
                if 2400 <= freq < 2500 or 5000 <= freq < 5925:
                    result["2.4GHz" if freq < 2500 else "5GHz"].append(int(item[2]))
    return result


def hotspot_settings(interface):
    info = dict(configured=False, source="default", hotspotInterface=interface,
                supportedChannels=channels(interface))
    try:
        args = ("connection", "show", "id", "PINS-MeLE")
        band = nm("-g", "802-11-wireless.band", *args)
        channel = nm("-g", "802-11-wireless.channel", *args)
    except subprocess.CalledProcessError:
        return info
    info.update(configured=True, source="configured", band={"bg": "2.4GHz", "a": "5GHz"}.get(band),
                channel=int(channel) if channel.isdigit() and int(channel) else None)
    return info


def valid_text(value, low, high):
    return isinstance(value, str) and value.isprintable() and low <= len(value.encode()) <= high


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid request")
    op = data.get("operation")
    if op not in ("connect", "settings", "auto", "hotspot"):
        raise ValueError("Invalid operation")
    interface = device(data.get("client_interface" if op == "connect" else "hotspot_interface"))
    result = dict(operation=op, interface=interface)
    if op != "connect" and nm("-g", "WIFI-PROPERTIES.AP", "device", "show", interface) != "yes":
        raise ValueError("Access point mode unsupported")
    if op in ("auto", "hotspot"):
        # The public service cannot inspect the root-only keyfile.
        if os.geteuid() == 0 and not AP.is_file():
            raise ValueError("Save hotspot settings first")
        return result
    password = data.get("password")
    band = data.get("band")
    if band is not None and band not in tuple(BANDS):
        raise ValueError("Unsupported band")
    if op == "connect":
        ssid = data.get("ssid")
        auto = data.get("auto_connect", False)
        priority = data.get("priority", 0)
        if not valid_text(ssid, 1, 32) or type(auto) is not bool:
            raise ValueError("Invalid SSID or auto_connect")
        if type(priority) is not int or not -999 <= priority <= 999:
            raise ValueError("Invalid priority")
        result.update(ssid=ssid, auto_connect=auto, priority=priority)
    else:
        channel = data.get("channel")
        if channel is not None:
            if type(channel) is not int or not band or channel not in channels(interface)[band]:
                raise ValueError("Select an allowed band and channel")
        result.update(channel=channel)
    if not valid_text(password, 8, 63):
        raise ValueError("WPA personal password required (8–63 bytes)")
    return dict(result, band=band, password=password)


def profile(data, identifier):
    ap = data["operation"] == "settings"
    ssid = "PINS-MeLE" if ap else data["ssid"]
    # Numeric SSID bytes and keyfile escaping keep input out of directives and argv.
    encoded = "".join(f"{n};" for n in ssid.encode())
    secret = data["password"].replace("\\", "\\\\").replace(" ", "\\s")
    lines = ["[connection]", "id=" + ("PINS-MeLE" if ap else "PINS-Client-" + ssid.encode().hex()),
             "uuid=" + identifier, "type=wifi", "autoconnect-priority=" + str(data.get("priority", 0)),
             "[wifi]", "mode=" + ("ap" if ap else "infrastructure"), "ssid=" + encoded]
    if data["band"]:
        lines.append("band=" + BANDS[data["band"]])
    if data.get("channel"):
        lines.append("channel=" + str(data["channel"]))
    lines += ["[wifi-security]", "key-mgmt=wpa-psk", "psk=" + secret]
    if ap:
        lines += ["proto=rsn;", "[ipv4]", "method=shared", "address1=10.42.0.1/24", "[ipv6]", "method=disabled"]
    return subprocess.run(["nmcli", "--offline", "connection", "modify", "connection.autoconnect",
                           "yes" if data.get("auto_connect") else "no"],
                          input=("\n".join(lines) + "\n").encode(), capture_output=True,
                          check=True, timeout=5).stdout


def write_profile(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    os.replace(tmp.name, path)
    nm("connection", "load", str(path))


def activate(key, value, interface):
    nm("-w", "25", "connection", "up", key, value, "ifname", interface, timeout=28)


def apply(data):
    interface, op = data["interface"], data["operation"]
    previous = nm("-g", "GENERAL.CON-UUID", "device", "show", interface)
    active_ap = nm("-g", "GENERAL.CONNECTION", "device", "show", interface) == "PINS-MeLE"
    if op == "auto":
        run("/usr/sbin/pins-mele", "fallback-on", interface, timeout=20)
        if active_ap:
            nm("connection", "down", "uuid", previous)
            nm("device", "set", interface, "autoconnect", "yes")
        MODE.unlink(missing_ok=True)
        return {}
    if op == "hotspot":
        try:
            activate("id", "PINS-MeLE", interface)
        except (OSError, subprocess.SubprocessError):
            if previous and previous != "--":
                activate("uuid", previous, interface)
            raise
        MODE.write_text(interface)
        return {}

    ap = op == "settings"
    path = AP if ap else PROFILES / ("pins-client-" + data["ssid"].encode().hex() + ".nmconnection")
    old = path.read_bytes() if path.exists() else None
    match = re.search(rb"(?m)^uuid=(.+)$", old or b"")
    identifier = str(uuid.UUID(match[1].decode()) if match else uuid.uuid4())
    content = profile(data, identifier)
    try:
        write_profile(path, content)
        if not ap or active_ap:
            activate("uuid", identifier, interface)
    except (OSError, subprocess.SubprocessError):
        if old is not None:
            write_profile(path, old)
        else:
            path.unlink(missing_ok=True)
            nm("connection", "reload")
        if previous and previous != "--":
            activate("uuid", previous, interface)
        raise
    if not ap:
        MODE.unlink(missing_ok=True)
    return dict(appliedToActiveHotspot=active_ap and ap)


def approve(payload):
    data = validate(payload)
    if data["operation"] == "auto":
        print("Enable persistent hotspot fallback / Dauerhaften Hotspot-Fallback aktivieren")
    print(json.dumps({k: v for k, v in data.items() if k != "password"}, indent=2))
    print("Network may disconnect / Verbindung kann abbrechen. [ja/yes] ", end="", flush=True)
    if not select.select([sys.stdin], [], [], 15)[0] or sys.stdin.readline().strip() not in ("ja", "yes"):
        raise ValueError("Not confirmed / Nicht bestätigt")
    return apply(data)


if __name__ == "__main__":
    serve_once(SOCKET, approve)
