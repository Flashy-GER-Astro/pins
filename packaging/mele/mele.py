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
    candidates = []
    for chip in root.glob("hwmon/hwmon*"):
        if read(chip / "name") == "coretemp":
            for label in sorted(chip.glob("temp*_label")):
                if read(label).startswith("Package id"):
                    candidates.append((label.with_name(label.name.replace("_label", "_input")), "coretemp"))
    for zone in root.glob("thermal/thermal_zone*"):
        if read(zone / "type") == "x86_pkg_temp":
            candidates.append((zone / "temp", "x86_pkg_temp"))
    for sensor, source in candidates:
        try:
            return int(read(sensor)) / 1000, source
        except ValueError:
            continue
    return None


@app.get("/system/temperature", dependencies=auth)
def temperature():
    sample = cpu_temperature(Path("/sys/class"))
    if sample is None:
        raise HTTPException(503, "No CPU package sensor available")
    degrees, source = sample
    return upstream.PiTemperatureResponse(
        celsius=degrees, fahrenheit=degrees * 1.8 + 32, source=source)


@app.get("/samba", dependencies=auth)
def samba():
    enabled = Path("/etc/samba/pins-mele.conf").is_file() and subprocess.run(
        ["systemctl", "is-active", "--quiet", "smbd.service"], timeout=4).returncode == 0
    return upstream.SambaStatus(enabled=enabled)


@app.get("/updates/check", dependencies=auth)
@app.get("/repository", dependencies=auth)
def updates_disabled():
    raise HTTPException(501, "MeLE uses local amd64 packages. No update feed is configured.")
