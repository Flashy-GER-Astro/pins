"""Discover and install PINS MeLE release bundles from the fixed GitHub feed."""
import fcntl
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import time
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

REPOSITORY = "Flashy-GER-Astro/pins"
RELEASES = f"https://github.com/{REPOSITORY}/releases"
API = f"https://api.github.com/repos/{REPOSITORY}/releases"
TAG = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)-x64")
CHANNELS = ("stable", "prerelease", "manual")
PACKAGES = (
    "indi-bin", "libindi-data", "libindi-dev", "libindi1", "pins", "pins-mele-indi",
    "pins-mele-native", "pins-mele-system", "pins-plugin-ninaapi", "pins-plugin-touch-n-stars",
)
RELEASE_TAG = Path("/usr/lib/pins-mele/release-tag")
STATE = Path("/var/lib/pins-mele/updates")
UNIT = "pins-mele-update.service"
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")
MIB = 1024 ** 2
MAX_ARCHIVE = 2048 * MIB
MAX_PACKAGES = 4 * MAX_ARCHIVE


class UpdateError(ValueError):
    """Error that can be displayed to the operator."""


class GitHubRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        destination = urlsplit(newurl)
        if destination.scheme != "https" or destination.netloc not in {
            "github.com", "api.github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com",
        }:
            raise UpdateError("GitHub redirected to an unexpected download host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def github(url):
    request = Request(url, headers={"User-Agent": "PINS-MeLE", "Accept": "application/vnd.github+json"})
    return build_opener(GitHubRedirect()).open(request, timeout=15)


def read_bounded(stream, limit):
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise UpdateError("Release metadata is larger than expected")
    return data


def version(tag):
    match = TAG.fullmatch(tag) if isinstance(tag, str) and len(tag) <= 64 else None
    return tuple(map(int, match.groups())) if match else ()


def host():
    info = platform.freedesktop_os_release()
    arch = subprocess.check_output(["dpkg", "--print-architecture"], text=True, timeout=5).strip()
    release = info.get("VERSION_ID")
    if info.get("ID") != "ubuntu" or release not in ("24.04", "26.04") or arch != "amd64":
        raise UpdateError("Updates require Ubuntu 24.04 or 26.04 on amd64")
    return release


def installed():
    result = subprocess.run(["dpkg-query", "-W", "-f=${db:Status-Status}\t${Version}", "pins"],
                            text=True, capture_output=True, timeout=5, check=False)
    status, _, package_version = result.stdout.partition("\t")
    try:
        tag = RELEASE_TAG.read_text().strip()
    except FileNotFoundError:
        tag = ""
    if status != "installed":
        return None, None
    return package_version, tag if version(tag) else None


def release_asset(item, channel, ubuntu):
    tag = item.get("tag_name", "")
    if not version(tag) or item.get("draft") is not False or item.get("prerelease") != (channel == "prerelease"):
        return None
    archive = f"pins-{tag[1:]}-ubuntu{ubuntu}-amd64.tar.gz"
    assets = {asset["name"]: asset for asset in item.get("assets", []) if asset.get("state") == "uploaded"}
    size = assets.get(archive, {}).get("size", 0)
    if type(size) is not int or not 0 < size <= MAX_ARCHIVE or "SHA256SUMS" not in assets:
        return None
    return dict(tag=tag, archive=archive, bytes=size, url=f"{RELEASES}/tag/{tag}")


@lru_cache(maxsize=2)
def releases(_minute):
    with github(f"{API}?per_page=100") as stream:
        items = json.loads(read_bounded(stream, 8 * MIB))
    if not isinstance(items, list):
        raise UpdateError("GitHub did not return a release list")
    return items


def check(channel):
    if channel not in CHANNELS:
        raise UpdateError("Unknown update channel")
    ubuntu = host()
    package_version, tag = installed()
    can_install = bool(tag and Path("/etc/pins-mele/target").is_file())
    current = dict(version=package_version, tag=tag, ubuntu=ubuntu, architecture="amd64")
    candidate = None
    if channel != "manual":
        candidates = [asset for item in releases(int(time.monotonic() // 60))
                      if (asset := release_asset(item, channel, ubuntu))]
        candidate = max(candidates, key=lambda asset: version(asset["tag"]), default=None)
    eligible = bool(can_install and candidate and version(candidate["tag"]) > version(tag))
    return dict(current=current, candidate=candidate, updateAvailable=eligible, manualRequired=not can_install)


def write_job(job, **changes):
    job.update(changes)
    if "phase" in changes:
        job["history"] = [*job.get("history", []), dict(phase=job["phase"], at=int(time.time()))]
    with NamedTemporaryFile(mode="w", dir=STATE, delete=False) as stream:
        path = Path(stream.name)
        try:
            json.dump(job, stream)
            stream.flush()
            path.chmod(0o644)
            path.replace(STATE / "job.json")
        finally:
            path.unlink(missing_ok=True)


def latest_job():
    try:
        job = json.loads((STATE / "job.json").read_text())
    except FileNotFoundError:
        return None
    if job["status"] == "running" and job["bootId"] != BOOT_ID.read_text().strip():
        return dict(job, status="failed", phase="failed", error="Update interrupted by a reboot")
    return job


def queue(tag, channel):
    if not isinstance(tag, str) or not version(tag) or channel not in ("stable", "prerelease"):
        raise UpdateError("Invalid release or update channel")
    _, current = installed()
    host()
    if not current or version(tag) <= version(current) or not Path("/etc/pins-mele/target").is_file():
        raise UpdateError("A newer tagged release and an archive installation are required")
    STATE.mkdir(mode=0o755, parents=True, exist_ok=True)
    with (STATE / "queue.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = latest_job()
        if previous and previous["status"] == "running":
            if previous["tag"] == tag and previous["channel"] == channel:
                return previous
            raise UpdateError("Another release is already being installed")
        state = subprocess.check_output(["systemctl", "show", "-p", "ActiveState", "--value", UNIT],
                                        timeout=5, text=True).strip()
        if state not in ("inactive", "failed"):
            raise UpdateError("The previous installation is still finishing")
        job = dict(jobId=uuid4().hex, tag=tag, channel=channel, bootId=BOOT_ID.read_text().strip())
        write_job(job, status="running", phase="queued")
        try:
            subprocess.run(["systemctl", "--no-block", "start", UNIT], check=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            write_job(job, status="failed", phase="failed", error="Could not start the installation service")
    return job


def public_job(job):
    return {key: value for key, value in job.items() if key != "bootId"}


def checksums(data):
    result = {}
    for line in data.decode("ascii").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([a-zA-Z0-9./_+-]+)", line)
        if not match or match[2] in result:
            raise UpdateError("Invalid release checksum manifest")
        result[match[2]] = match[1]
    return result


def download(asset, archive, job):
    base = f"{RELEASES}/download/{asset['tag']}"
    with github(f"{base}/SHA256SUMS") as stream:
        expected = checksums(read_bounded(stream, 64 * 1024)).get(asset["archive"])
    if not expected:
        raise UpdateError("The Ubuntu archive is missing from SHA256SUMS")
    size = asset["bytes"]
    if shutil.disk_usage(archive.parent).free < size * 4 + 512 * MIB:
        raise UpdateError("Insufficient free space for the update")
    write_job(job, phase="downloading", bytesDownloaded=0, bytesTotal=size)
    digest = hashlib.sha256()
    count = 0
    with github(f"{base}/{asset['archive']}") as response, archive.open("xb") as stream:
        while chunk := response.read(4 * MIB):
            count += len(chunk)
            if count > size:
                raise UpdateError("Archive exceeds the advertised download size")
            stream.write(chunk)
            digest.update(chunk)
            write_job(job, bytesDownloaded=count)
    write_job(job, phase="verifying")
    if count != size or digest.hexdigest() != expected:
        raise UpdateError("The archive size or SHA-256 checksum does not match")


def unpack(archive, directory, prefix, ubuntu):
    package_paths = {f"debs/{name}.deb" for name in PACKAGES}
    expected = package_paths | {"target-os", "packages.sha256"}
    extracted = set()
    (directory / "debs").mkdir()
    remaining = min(MAX_PACKAGES, shutil.disk_usage(directory).free - 512 * MIB)
    with tarfile.open(archive, mode="r|gz") as bundle:
        for member in bundle:
            path = member.name.removeprefix(prefix + "/")
            if path not in expected or not member.name.startswith(prefix + "/"):
                continue
            limit = remaining if path in package_paths else 16 * 1024
            if path in extracted or not member.isfile() or not 0 < member.size <= limit:
                raise UpdateError("Unexpected release archive entry or insufficient space")
            with bundle.extractfile(member) as source, (directory / path).open("xb") as destination:
                shutil.copyfileobj(source, destination, 4 * MIB)
            extracted.add(path)
            remaining -= member.size
    if extracted != expected or (directory / "target-os").read_text().strip() != f"ubuntu:{ubuntu}":
        raise UpdateError("Archive packages or Ubuntu target do not match")
    manifest = checksums((directory / "packages.sha256").read_bytes())
    if manifest.keys() != package_paths:
        raise UpdateError("Archive package list does not match the release contract")
    for relative in sorted(package_paths):
        path = directory / relative
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != manifest[relative]:
                raise UpdateError(f"Package checksum does not match for {path.name}")
        package, arch = subprocess.check_output(
            ["dpkg-deb", "--showformat=${Package}\n${Architecture}\n", "--show", str(path)],
            text=True, timeout=15).splitlines()
        if package != path.stem or arch not in ("amd64", "all"):
            raise UpdateError(f"Unexpected Debian package or architecture for {path.name}")
    return [str(directory / relative) for relative in sorted(package_paths)]


def install_packages(apt, packages, env, job):
    reader, writer = os.pipe()
    with os.fdopen(reader, errors="replace") as events:
        try:
            process = subprocess.Popen(
                [*apt, "-o", f"APT::Status-Fd={writer}", "install", "-y",
                 "--no-remove", "--no-install-recommends", *packages],
                env=env, pass_fds=(writer,))
        finally:
            os.close(writer)
        with process:
            for event in events:
                match = re.match(r"pmstatus:([a-zA-Z0-9+.-]+(?::[a-z0-9-]+)?):([0-9]+(?:\.[0-9]+)?):", event)
                if match:
                    write_job(job, package=match[1], installPercent=min(100, float(match[2])))
            if process.wait():
                raise UpdateError("APT could not install the release. See the installation journal on the MeLE.")


def clean_payloads():
    for path in STATE.glob("bundle-*"):
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)


def wait_services():
    deadline = time.monotonic() + 90
    opener = build_opener(ProxyHandler({}))
    while time.monotonic() < deadline:
        try:
            with opener.open("http://127.0.0.1:8000/health", timeout=3) as response:
                healthy = "pinsdaemon" in response.read(4096).decode("utf-8", errors="replace")
            if healthy and all(
                subprocess.run(["systemctl", "is-active", "--quiet", service], timeout=5).returncode == 0
                for service in ("pins.service", "sysupdate-api.service", "pins-mele-settings.socket")
            ):
                return
        except (OSError, subprocess.SubprocessError):
            pass
        time.sleep(2)
    raise UpdateError("PINS services did not become ready after the installation")


def execute(job):
    write_job(job, phase="checking")
    ubuntu = host()
    tag = job["tag"]
    _, current = installed()
    if not current or version(tag) <= version(current):
        raise UpdateError("The selected release no longer upgrades the installed release")
    with github(f"{API}/tags/{tag}") as response:
        asset = release_asset(json.loads(read_bounded(response, 2 * MIB)), job["channel"], ubuntu)
    if not asset or asset["tag"] != tag:
        raise UpdateError("The requested release is unavailable for this Ubuntu version")
    clean_payloads()
    with TemporaryDirectory(dir=STATE, prefix="bundle-") as work:
        directory = Path(work)
        # APT's _apt account needs to traverse to the public .deb files.
        directory.chmod(0o755)
        archive = directory / asset["archive"]
        download(asset, archive, job)
        packages = unpack(archive, directory, archive.name.removesuffix(".tar.gz"), ubuntu)
        archive.unlink()
        write_job(job, phase="installing")
        env = dict(os.environ, DEBIAN_FRONTEND="noninteractive", LC_ALL="C")
        apt = ["apt-get", "-o", "DPkg::Lock::Timeout=90",
               "-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold"]
        subprocess.run(apt + ["update"], env=env, check=True)
        install_packages(apt, packages, env, job)
    write_job(job, phase="restarting")
    subprocess.run(["systemctl", "restart", "pins.service"], check=True, timeout=90)
    wait_services()
    if installed()[1] != tag:
        raise UpdateError("The installed PINS release does not match the selected release")


def run():
    job = latest_job()
    if not job or job["status"] != "running" or job["phase"] != "queued":
        return
    try:
        execute(job)
    except (UpdateError, URLError, OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as exc:
        print(f"Update failed: {exc}", file=sys.stderr, flush=True)
        error = str(exc) if isinstance(exc, UpdateError) else "Update failed. See the installation journal on the MeLE."
        write_job(job, status="failed", phase="failed", error=error)
        raise SystemExit(1) from exc
    write_job(job, status="success", phase="complete")


def interrupted():
    job = latest_job()
    if job and job["status"] == "running":
        write_job(job, status="failed", phase="failed", error="The installation service was interrupted")
        clean_payloads()


if __name__ == "__main__":
    if sys.argv[1:] == ["interrupted"]:
        interrupted()
    else:
        run()
