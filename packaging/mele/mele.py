"""Touch-N-Stars status and locally approved regional settings for Ubuntu amd64."""
import json
import socket
import subprocess
from collections import deque
from pathlib import Path
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app import main as upstream
from app.auth import verify_token
import region

# The Vue client ships a shared device token. Never expose privileged operations
# with it. In particular do not inherit the Pi startup jobs or update routes.
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "PUT"],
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


@app.get("/system/localization", dependencies=auth, response_model=upstream.SystemLocalizationStatusResponse)
def localization():
    return region.status()


@app.get("/system/localization/options", dependencies=auth, response_model=upstream.SystemLocalizationOptionsResponse)
def localization_options():
    try:
        return region.options()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, "Ubuntu localization data unavailable") from exc


jobs = deque(maxlen=32)


def await_approval(conn, job):
    with conn:
        try:
            conn.settimeout(230)
            job.update(json.loads(conn.makefile("rb").readline(4096)))
        except (OSError, ValueError):
            job.update(status="failed", error="Confirmation interrupted. Reload settings.")


@app.put("/system/localization", dependencies=auth)
def update_localization(request: upstream.SystemLocalizationUpdateRequest, tasks: BackgroundTasks):
    try:
        changes = region.validate(request.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, "Ubuntu localization data unavailable") from exc
    job = {"jobId": uuid4().hex, "status": "success"}
    if changes:
        conn = socket.socket(socket.AF_UNIX)
        try:
            conn.settimeout(2)
            conn.connect(region.SOCKET)
            conn.sendall(json.dumps(changes).encode() + b"\n")
        except OSError as exc:
            conn.close()
            raise HTTPException(403, "SSH: sudo pins-mele region-setup — "
                                "erneut anwenden und im Terminal bestätigen / "
                                "apply again and confirm in the terminal") from exc
        job["status"] = "running"
        tasks.add_task(await_approval, conn, job)
    jobs.append(job)
    return job.copy()


@app.get("/jobs/{job_id}", dependencies=auth)
def region_job(job_id: str):
    for job in jobs.copy():
        if job["jobId"] == job_id:
            return job.copy()
    raise HTTPException(404, "Unknown regional settings job")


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
