"""Touch-N-Stars status and administrator-approved settings for Ubuntu amd64."""
import hmac
import json
import os
import socket
import subprocess
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Annotated
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Header, Response
from fastapi.middleware.cors import CORSMiddleware

from app import main as upstream
from app.auth import verify_token
import astap
import indi
import protection
import region
import system_actions
import updates
import wifi

# The Vue client ships a shared device token. Never expose privileged operations
# with it. In particular do not inherit the Pi startup jobs or update routes.
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "PUT", "POST"],
                   allow_headers=["Authorization", "Content-Type", "X-Pins-Admin"])
app.get("/health")(upstream.health)
auth = [Depends(verify_token)]
for path, handler in {
    "/wifi/adapters": upstream.list_wifi_adapters,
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


SETTINGS_SOCKET = "/run/pins-mele-settings.sock"
jobs = deque(maxlen=32)


def verify_admin(code):
    directory = os.getenv("CREDENTIALS_DIRECTORY")
    key = read(Path(directory) / "admin") if directory else ""
    if not key or not code or not hmac.compare_digest(key.encode(), code.encode()):
        raise HTTPException(403, "Invalid MeLE admin code / Ungültiger MeLE-Admin-Code")


def protection_enabled():
    try:
        return protection.enabled()
    except OSError as exc:
        raise HTTPException(503, "MeLE admin protection status unavailable") from exc


def admin_socket(x_pins_admin: str | None = Header(default=None)):
    if x_pins_admin is not None:
        verify_admin(x_pins_admin)
        return True
    # None selects interactive terminal approval for legacy Wi-Fi and region clients.
    return None if protection_enabled() else False


AdminSocket = Annotated[bool | None, Depends(admin_socket)]


def open_settings(payload, approved, timeout):
    if approved is None:
        raise HTTPException(403, "MeLE admin code required")
    request = json.dumps({"request": payload, "adminApproved": approved}, ensure_ascii=False).encode() + b"\n"
    if len(request) > 4096:
        raise HTTPException(400, "Settings request is too large")
    conn = socket.socket(socket.AF_UNIX)
    try:
        conn.settimeout(timeout)
        conn.connect(SETTINGS_SOCKET)
        conn.sendall(request)
    except OSError as exc:
        conn.close()
        raise HTTPException(503, "MeLE settings service unavailable") from exc
    return conn


def request_settings(payload, approved, timeout, failure):
    try:
        with open_settings(payload, approved, timeout) as conn, conn.makefile("rb") as stream:
            result = json.loads(stream.readline(4096))
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "MeLE settings service unavailable") from exc
    if result.get("status") != "success":
        raise HTTPException(403 if result.get("status") == "denied" else 409, result.get("error", failure))
    return result


@app.get("/system/admin-protection", dependencies=auth)
def admin_protection(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"enabled": protection_enabled()}


@app.put("/system/admin-protection", dependencies=auth)
def set_admin_protection(request: dict, response: Response, x_pins_admin: str | None = Header(default=None)):
    if request.keys() != {"enabled"} or type(request["enabled"]) is not bool:
        raise HTTPException(400, "Expected an admin protection setting")
    enabled = request["enabled"]
    if not enabled:
        verify_admin(x_pins_admin)
    response.headers["Cache-Control"] = "no-store"
    return request_settings({"adminProtection": enabled}, not enabled, 5, "Could not change admin protection")


def await_approval(conn, job, timeout=230):
    with conn:
        try:
            conn.settimeout(timeout)
            job.update(json.loads(conn.makefile("rb").readline(4096)))
            if job["status"] == "denied":
                job.update(status="failed", errorCode="ADMIN_CODE_REQUIRED")
        except (OSError, ValueError):
            job.update(status="failed", error="Confirmation interrupted. Reload settings.")


def admin_operation(payload, admin, tasks=None):
    conn = open_settings(payload, admin, 5)
    job = dict(jobId=uuid4().hex, status="running")
    if tasks is not None:
        jobs.append(job)
        tasks.add_task(await_approval, conn, job, 1800)
        return job.copy()
    await_approval(conn, job, 110)
    if job["status"] != "success":
        raise HTTPException(403 if job.get("errorCode") == "ADMIN_CODE_REQUIRED" else 409,
                            job.get("error", "Ubuntu could not apply the settings"))
    return job


@app.get("/system/time", dependencies=auth)
async def system_time():
    current = await upstream.get_system_time()
    return dict(current.model_dump(), platform="mele", bootId=read(system_actions.BOOT_ID))


@app.post("/system/time", dependencies=auth)
def set_clock(request: dict, admin: AdminSocket = None):
    if request.keys() != {"timestamp"}:
        raise HTTPException(400, "Expected a Unix timestamp")
    return admin_operation({"clockTimestamp": request["timestamp"]}, admin)


@app.get("/system/swap", dependencies=auth)
def system_swap():
    try:
        return system_actions.swap_status()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, "Swap status unavailable") from exc


@app.put("/system/swap", dependencies=auth, status_code=202)
def set_swap(request: dict, tasks: BackgroundTasks, admin: AdminSocket = None):
    if request.keys() != {"sizeGb"}:
        raise HTTPException(400, "Expected a MeLE swap size")
    return admin_operation({"swapSizeGb": request["sizeGb"]}, admin, tasks)


@app.get("/system/power-status", dependencies=auth)
def power_status():
    return dict(supported=False)


@app.post("/system/power", dependencies=auth, status_code=202)
def system_power(request: dict, admin: AdminSocket = None):
    if request.keys() != {"action"}:
        raise HTTPException(400, "Expected a power action")
    return admin_operation({"powerAction": request["action"]}, admin)


@app.put("/system/localization", dependencies=auth)
def update_localization(request: upstream.SystemLocalizationUpdateRequest, tasks: BackgroundTasks,
                        admin: AdminSocket = None):
    try:
        changes = region.validate(request.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, "Ubuntu localization data unavailable") from exc
    job = {"jobId": uuid4().hex, "status": "success"}
    if changes:
        if admin is None:
            conn = interactive_settings(region.SOCKET, changes, "region-setup")
        else:
            conn = open_settings(changes, admin, 2)
        job["status"] = "running"
        tasks.add_task(await_approval, conn, job)
    jobs.append(job)
    return job.copy()


@app.get("/packages/indi3rdparty", dependencies=auth)
def indi_packages(onlyNotInstalled: bool = False, q: str = ""):
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(), onlyNotInstalled=onlyNotInstalled,
                packages=indi.inventory(onlyNotInstalled, q))


@app.get("/packages/indi3rdparty/registry", dependencies=auth)
def indi_registry():
    entries = indi.entries()
    groups = {}
    for entry in entries:
        groups.setdefault(entry["Type"], []).append(entry)
    return dict(updatedAt=datetime.now(timezone.utc).isoformat(), totalEntries=len(entries), entriesByType=groups)


@app.post("/packages/indi3rdparty/install", dependencies=auth)
def install_indi(request: upstream.IndiPackageInstallRequest, admin: AdminSocket = None):
    if admin is None:
        raise HTTPException(403, "MeLE admin code required")
    package = request.assetName
    if not indi.staged(package):
        raise HTTPException(400, "Unavailable MeLE driver package")
    # The bundle defines the labels and roles. No request metadata reaches the filesystem.
    return request_settings({"indiPackage": package}, admin, 5, "INDI installation failed")


@app.get("/packages/astap/stardatabases", dependencies=auth)
def catalogs(onlyNotInstalled: bool = True, q: str = ""):
    packages = []
    for code in astap.CATALOGS:
        if q.strip().upper() not in code:
            continue
        item = astap.inspect(code, astap.DATA)
        if not onlyNotInstalled or not item["installed"]:
            packages.append(item)
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(), onlyNotInstalled=onlyNotInstalled,
                packages=packages)


catalog_lock = Lock()
catalog_job = None


def follow_catalog(conn, job):
    try:
        with conn, conn.makefile("rb") as stream:
            conn.settimeout(360)
            while line := stream.readline(4096):
                update = json.loads(line)
                job.update(update, progressUpdatedAt=time.time())
                if job["status"] == "denied":
                    job.update(status="failed", errorCode="ADMIN_CODE_REQUIRED")
                if job["status"] in ("success", "failed"):
                    return
    except (OSError, ValueError):
        pass
    finally:
        if job["status"] == "running":
            job.update(status="failed", error="ASTAP installation interrupted")
        job["finishedAt"] = time.time()


@app.post("/packages/astap/stardatabases/install", dependencies=auth)
def install_catalog(request: upstream.AstapStarDatabaseInstallRequest, tasks: BackgroundTasks,
                    admin: AdminSocket = None):
    global catalog_job
    if admin is None:
        raise HTTPException(403, "MeLE admin code required")
    code = request.databaseId.upper()
    with catalog_lock:
        if catalog_job and catalog_job["status"] == "running":
            if catalog_job["databaseId"] == code:
                return catalog_job.copy()
            raise HTTPException(409, "Another ASTAP installation is running")
        try:
            item = astap.preflight(code)
        except FileExistsError as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        conn = open_settings({"databaseId": code}, admin, 3)
        catalog_job = dict(jobId=uuid4().hex, status="running", databaseId=code, startedAt=time.time(),
                           progressPhase="downloading", progressBytes=0, progressTotalBytes=item["downloadBytes"])
        jobs.append(catalog_job)
        tasks.add_task(follow_catalog, conn, catalog_job)
        return catalog_job.copy()


@app.get("/jobs/latest", dependencies=auth)
def latest_job():
    if catalog_job and catalog_job["status"] == "running":
        return catalog_job.copy()
    if not jobs:
        raise HTTPException(404, "No jobs")
    return jobs[-1].copy()


@app.get("/jobs/{job_id}", dependencies=auth)
def region_job(job_id: str):
    if catalog_job and catalog_job["jobId"] == job_id:
        return catalog_job.copy()
    for job in jobs.copy():
        if job["jobId"] == job_id:
            return job.copy()
    raise HTTPException(404, "Unknown job")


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


@app.post("/samba", dependencies=auth, status_code=202)
def set_samba(request: dict, tasks: BackgroundTasks, admin: AdminSocket = None):
    return admin_operation({"samba": request}, admin, tasks)


@app.get("/updates/check", dependencies=auth)
def check_updates(channel: str = "stable"):
    try:
        return updates.check(channel)
    except updates.UpdateError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise HTTPException(502, "Could not check the PINS GitHub release feed") from exc


@app.get("/updates/status", dependencies=auth)
def update_status():
    job = updates.latest_job()
    return {"job": updates.public_job(job) if job else None}


@app.post("/updates/install", dependencies=auth, status_code=202)
def install_update(request: dict, admin: AdminSocket = None):
    if admin is None:
        raise HTTPException(403, "MeLE admin code required")
    if request.keys() != {"tag", "channel"} or not isinstance(request["tag"], str) or not (
        updates.version(request["tag"]) and request["channel"] in ("stable", "prerelease")
    ):
        raise HTTPException(400, "Invalid release or update channel")
    payload = {"updateTag": request["tag"], "channel": request["channel"]}
    result = request_settings(payload, admin, 12, "Could not queue the update")
    return result["job"]


@app.get("/repository", dependencies=auth)
def apt_repository_disabled():
    raise HTTPException(501, "MeLE uses Ubuntu-specific release archives from GitHub")


def network_call(action, *args):
    try:
        return action(*args)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, "NetworkManager or Wi-Fi unavailable") from exc


@app.get("/wifi/interfaces", dependencies=auth)
def interfaces():
    name = network_call(wifi.device)
    return dict(client_interface=name, hotspot_interface=name)


@app.get("/wifi/scan", dependencies=auth)
def scan_wifi():
    return network_call(wifi.scan, network_call(wifi.device))


@app.get("/wifi/status", dependencies=auth)
async def wifi_status():
    status = await upstream.get_wifi_status()
    status.desiredMode = "hotspot" if wifi.MODE.exists() else "auto"
    return status


@app.get("/wifi/mode", dependencies=auth)
async def wifi_mode():
    status = await wifi_status()
    return upstream.WifiModeStatusResponse(desiredMode=status.desiredMode, observedMode=status.observedMode)


@app.get("/wifi/hotspot/settings", dependencies=auth)
def hotspot():
    return network_call(wifi.hotspot_settings, network_call(wifi.device))


def interactive_settings(path, payload, command):
    conn = socket.socket(socket.AF_UNIX)
    try:
        conn.settimeout(2)
        conn.connect(path)
        conn.sendall(json.dumps(payload).encode() + b"\n")
    except OSError as exc:
        conn.close()
        raise HTTPException(403, f"SSH: sudo pins-mele {command} — erneut anwenden und im Terminal bestätigen / "
                                "apply again and confirm in the terminal") from exc
    return conn


def submit_wifi(payload, tasks=None, admin=None):
    data = network_call(wifi.validate, payload)
    interface = data.pop("interface")
    data["client_interface" if data["operation"] == "connect" else "hotspot_interface"] = interface
    conn = (interactive_settings(wifi.SOCKET, data, "wifi-setup") if admin is None
            else open_settings(data, admin, 2))
    job = dict(jobId=uuid4().hex, status="running")
    if tasks is None:
        await_approval(conn, job)
        if job["status"] != "success":
            raise HTTPException(403 if job.get("errorCode") == "ADMIN_CODE_REQUIRED" else 409,
                                job.get("error", "Hotspot settings failed"))
        return dict(status="success", configured=True, message="Saved", band=data["band"],
                    channel=data["channel"], appliedToActiveHotspot=job["appliedToActiveHotspot"])
    tasks.add_task(await_approval, conn, job)
    jobs.append(job)
    return job.copy()


@app.post("/wifi/connect", dependencies=auth)
def connect_wifi(request: dict, tasks: BackgroundTasks, admin: AdminSocket = None):
    return submit_wifi(dict(request, operation="connect"), tasks, admin)


@app.post("/wifi/hotspot/settings", dependencies=auth)
def save_hotspot(request: dict, admin: AdminSocket = None):
    return submit_wifi(dict(request, operation="settings"), admin=admin)


@app.put("/wifi/mode", dependencies=auth)
def change_mode(request: upstream.WifiModeRequest, tasks: BackgroundTasks, admin: AdminSocket = None):
    if request.desiredMode not in ("auto", "hotspot"):
        raise HTTPException(400, "Expected auto or hotspot")
    return dict(desiredMode=request.desiredMode, job=submit_wifi(dict(operation=request.desiredMode), tasks, admin))


@app.post("/wifi/disable", dependencies=auth)
def switch_to_hotspot(tasks: BackgroundTasks, admin: AdminSocket = None):
    return submit_wifi(dict(operation="hotspot"), tasks, admin)
