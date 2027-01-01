"""Ubuntu regional settings. The privileged entry point runs only from a local console/SSH."""
import json
import os
from contextlib import ExitStack
from pathlib import Path
import pwd
import re
import select
import socket
import subprocess
import sys
import tempfile
import time


SOCKET = "/run/pins-mele-region.sock"
COUNTRY = Path("/etc/pins-mele/wifi-country")
KEYBOARD = Path("/etc/default/keyboard")
TIMEZONE = Path("/etc/timezone")
LOCALE = Path("/etc/locale.conf")


def run(*args, timeout=10):
    return subprocess.run(args, check=True, capture_output=True, text=True,
                          timeout=timeout, env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
                                                "LC_ALL": "C.UTF-8"}).stdout.strip()


def read(path):
    try:
        return path.read_text().strip()
    except FileNotFoundError:
        return ""


def assignment(path, name):
    match = re.search(rf"^{name}=(.*)$", read(path), re.M)
    return match.group(1).strip().strip('"\'') if match else ""


def options():
    locales = {"C.UTF-8"}
    for line in Path("/usr/share/i18n/SUPPORTED").read_text().splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == "UTF-8":
            locales.add(parts[0])
    countries = []
    for line in Path("/usr/share/zoneinfo/iso3166.tab").read_text().splitlines():
        code, _, name = line.partition("\t")
        if re.fullmatch("[A-Z]{2}", code):
            countries.append({"code": code, "name": name})
    layouts = []
    section = ""
    for line in Path("/usr/share/X11/xkb/rules/base.lst").read_text().splitlines():
        if line.startswith("!"):
            section = line[1:].strip()
        elif section == "layout" and line.strip():
            code, name = line.split(None, 1)
            layouts.append({"code": code, "name": name})
    zones = run("timedatectl", "list-timezones").splitlines()
    if not (countries and layouts and zones and len(locales) > 1):
        raise ValueError("Incomplete Ubuntu localization data")
    return dict(locales=sorted(locales), timezones=sorted(set(zones) | {"UTC"}),
                wifiCountries=sorted(countries, key=lambda x: x["name"]),
                keyboardLayouts=[item["code"] for item in layouts],
                keyboardLayoutOptions=layouts)


def radio_country():
    try:
        data = run("iw", "reg", "get", timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"^country ([A-Z]{2}):", data.split("phy#")[0], re.M)
    return match[1] if match else None


def status():
    saved = read(COUNTRY) or None
    live = radio_country()
    zone = Path("/etc/localtime").resolve()
    try:
        name = str(zone.relative_to("/usr/share/zoneinfo"))
    except ValueError:
        name = read(TIMEZONE) or run("timedatectl", "show", "-p", "Timezone", "--value")
    return dict(locale=assignment(LOCALE, "LANG") or assignment(Path("/etc/default/locale"), "LANG") or "C.UTF-8",
                timezone=name, keyboardLayout=assignment(KEYBOARD, "XKBLAYOUT") or "us",
                wifiCountry=saved or live, wifiCountryPersistent=saved, wifiCountryBoot=saved,
                wifiCountryRuntime=live, wifiCountryConsistent=bool(saved and live == saved))


def validate(request):
    choices = options()
    allowed = {"locale": choices["locales"], "timezone": choices["timezones"],
               "keyboardLayout": choices["keyboardLayouts"],
               "wifiCountry": [c["code"] for c in choices["wifiCountries"]]}
    if not isinstance(request, dict) or not request or not request.keys() <= allowed.keys():
        raise ValueError("Invalid regional settings")
    current = status()
    changes = {}
    for key, value in request.items():
        if not isinstance(value, str) or not value:
            raise ValueError(f"Invalid {key}")
        if key == "wifiCountry":
            value = value.upper()
        elif value == current[key]:
            # The wizard sends all fields, including unchanged custom layouts.
            continue
        if value not in allowed[key]:
            raise ValueError(f"Unsupported {key}")
        if key == "wifiCountry" and current["wifiCountryPersistent"] == value:
            if current["wifiCountryRuntime"] == value or not has_radio():
                continue
        changes[key] = value
    return changes


def write(path, text):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        tmp.write(text)
    try:
        os.chmod(tmp.name, 0o644)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def has_radio():
    return any(Path("/sys/class/ieee80211").glob("phy*"))


def set_radio(code):
    if not re.fullmatch("[A-Z]{2}", code) or not any(
        line.startswith(code + "\t")
        for line in Path("/usr/share/zoneinfo/iso3166.tab").read_text().splitlines()
    ):
        raise ValueError("Invalid regulatory country")
    run("iw", "reg", "set", code)
    for _ in range(10):
        if radio_country() == code:
            return
        time.sleep(0.2)
    raise ValueError("Wi-Fi regulatory country was not confirmed by the kernel")


def remember_file(undo, path):
    if path.exists():
        undo.callback(write, path, path.read_text())
    else:
        undo.callback(path.unlink, missing_ok=True)


def apply(changes):
    # Restore the selected defaults if a later tool fails. A generated locale
    # may remain available, but must not become the default on failure.
    with ExitStack() as undo:
        apply_checked(changes, undo)
        undo.pop_all()


def apply_checked(changes, undo):
    if "locale" in changes:
        lang = changes["locale"]
        if lang != "C.UTF-8":
            run("locale-gen", lang, timeout=75)
        remember_file(undo, LOCALE)
        run("update-locale", "LANG=" + lang)
    if "timezone" in changes:
        previous = status()["timezone"]
        if TIMEZONE.is_file() and not TIMEZONE.is_symlink():
            remember_file(undo, TIMEZONE)
        run("timedatectl", "set-timezone", changes["timezone"])
        undo.callback(run, "timedatectl", "set-timezone", previous)
        if TIMEZONE.is_file() and not TIMEZONE.is_symlink():
            write(TIMEZONE, changes["timezone"] + "\n")
    if "keyboardLayout" in changes:
        before = KEYBOARD.read_text()
        lines = [line for line in before.splitlines()
                 if not line.startswith(("XKBLAYOUT=", "XKBVARIANT="))]
        lines.extend([f'XKBLAYOUT="{changes["keyboardLayout"]}"', 'XKBVARIANT=""'])
        undo.callback(run, "setupcon", "--keyboard-only", "--save-only", timeout=20)
        undo.callback(write, KEYBOARD, before)
        write(KEYBOARD, "\n".join(lines) + "\n")
        run("setupcon", "--keyboard-only", "--save-only", timeout=20)
    if "wifiCountry" in changes:
        remember_file(undo, COUNTRY)
        write(COUNTRY, changes["wifiCountry"] + "\n")
        if has_radio():
            previous = radio_country()
            if previous:
                undo.callback(set_radio, previous)
            set_radio(changes["wifiCountry"])
    saved = status()
    for key, value in changes.items():
        if key == "timezone":
            if not Path("/etc/localtime").samefile(Path("/usr/share/zoneinfo") / value):
                raise ValueError("Timezone change not confirmed")
        elif saved[key] != value:
            raise ValueError(f"{key} change not confirmed")


def approve(payload):
    changes = validate(payload)
    if not changes:
        return
    print(json.dumps(changes, indent=2), flush=True)
    print("Apply these values? / Diese Werte anwenden? [yes/ja] ", end="", flush=True)
    if not select.select([sys.stdin], [], [], 90)[0] or sys.stdin.readline().strip() not in ("yes", "ja"):
        raise ValueError("Not confirmed / Nicht bestätigt")
    apply(changes)


def serve_once(address=SOCKET, handler=approve):
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive console or SSH session")
    import fcntl
    with open(address + ".lock", "w") as lock, socket.socket(socket.AF_UNIX) as server:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        Path(address).unlink(missing_ok=True)
        old_mask = os.umask(0o117)
        try:
            server.bind(address)
        finally:
            os.umask(old_mask)
        try:
            os.chown(address, 0, pwd.getpwnam("pins-mele-api").pw_gid)
            server.listen(1)
            server.settimeout(180)
            print("Touch-N-Stars: Apply changes / Änderungen anwenden (180 s)", flush=True)
            try:
                conn, _ = server.accept()
            except TimeoutError:
                raise SystemExit("No request received / Keine Anfrage erhalten")
        finally:
            Path(address).unlink(missing_ok=True)
        with conn:
            conn.settimeout(5)
            try:
                data = conn.makefile("rb").readline(1025)
                if len(data) > 1024:
                    raise ValueError("Request too large")
                result = handler(json.loads(data))
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                print(exc, file=sys.stderr)
                conn.sendall(json.dumps({"status": "failed", "error": str(exc)}).encode())
                raise SystemExit(1)
            conn.sendall(json.dumps({"status": "success", **(result or {})}).encode())
            print("Saved / Gespeichert")


if __name__ == "__main__":
    if sys.argv[1:] == ["boot"]:
        set_radio(read(COUNTRY))
    elif sys.argv[1:] == ["approve"]:
        serve_once()
    else:
        raise SystemExit(2)
