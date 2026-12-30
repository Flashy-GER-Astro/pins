"""Read-only Touch-N-Stars system API for the Ubuntu amd64 package."""
import subprocess
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app import main as upstream
from app.auth import verify_token

# The Vue client ships a shared device token. Never expose privileged operations
# with it. In particular do not inherit the Pi startup jobs or update routes.
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"],
                   allow_headers=["Authorization", "Content-Type"])
app.get("/health")(upstream.health)
auth = [Depends(verify_token)]
for path, handler in {
    "/system/time": upstream.get_system_time,
    "/wifi/status": upstream.get_wifi_status,
    "/wifi/adapters": upstream.list_wifi_adapters,
    "/wifi/interfaces": upstream.get_wifi_interfaces,
}.items():
    app.get(path, dependencies=auth)(handler)


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def cpu_temperature(root):
    # hwmon indices change across boots. Prefer the package over individual cores.
    control = hottest = None
    for chip in sorted(root.glob("hwmon/hwmon*")):
        name = read(chip / "name")
        if name not in ("coretemp", "k10temp", "zenpower"):
            continue
        for path in sorted(chip.glob("temp*_label")):
            label = read(path)
            try:
                value = int(read(path.with_name(path.name[:-5] + "input"))) / 1000
            except ValueError:
                continue
            if name == "coretemp":
                if label.startswith("Package id"):
                    return value, name
                if label.startswith("Core ") and (hottest is None or value > hottest[0]):
                    hottest = value, "coretemp-core"
            elif label == "Tdie":
                return value, name + "-Tdie"
            elif label == "Tctl" and control is None:
                control = value, name + "-Tctl"
    for zone in sorted(root.glob("thermal/thermal_zone*")):
        if read(zone / "type") == "x86_pkg_temp":
            try:
                return int(read(zone / "temp")) / 1000, "x86_pkg_temp"
            except ValueError:
                continue
    return control or hottest


@app.get("/system/temperature", dependencies=auth)
def temperature():
    sample = cpu_temperature(Path("/sys/class"))
    if sample is None:
        raise HTTPException(503, "No CPU temperature sensor available")
    degrees, source = sample
    return upstream.PiTemperatureResponse(
        celsius=degrees, fahrenheit=degrees * 1.8 + 32, source=source)


@app.get("/samba", dependencies=auth)
def samba():
    try:
        enabled = Path("/etc/samba/pins-mele.conf").is_file() and subprocess.run(
            ["systemctl", "is-active", "--quiet", "smbd.service"], timeout=4).returncode == 0
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(503, "Samba status unavailable") from exc
    return upstream.SambaStatus(enabled=enabled)


@app.get("/updates/check", dependencies=auth)
@app.get("/repository", dependencies=auth)
def updates_disabled():
    raise HTTPException(501, "MeLE uses local amd64 packages. No update feed is configured.")
