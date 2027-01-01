"""Validated MeLE system operations used by the local settings service."""
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

SWAP_FILE = Path("/var/lib/pins-mele/swapfile")
SWAPS = Path("/proc/swaps")
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")
SWAP_UNIT = "pins-mele-swap.service"
SWAP_OPTIONS = (0, 2, 4, 8)
MIB = 1024 ** 2
POWER_UNIT = "pins-mele-power"
POWER_ACTIONS = {"restart": "reboot", "shutdown": "poweroff"}


def command(*args, timeout=30, **kwargs):
    if not kwargs.get("capture_output"):
        kwargs["stdout"] = subprocess.DEVNULL
    return subprocess.run(args, check=True, timeout=timeout, **kwargs)


def swap_sizes():
    active = total = 0
    for row in SWAPS.read_text().splitlines()[1:]:
        filename, _, size, _, _ = row.split()
        size = int(size) // 1024
        total += size
        if filename == str(SWAP_FILE):
            active = size
    return active, total


def unit_enabled(unit):
    return subprocess.run(["systemctl", "is-enabled", "--quiet", unit],
                          check=False, timeout=5).returncode == 0


def swap_status():
    active, total = swap_sizes()
    enabled = unit_enabled(SWAP_UNIT)
    configured = SWAP_FILE.stat().st_size // MIB if enabled and SWAP_FILE.is_file() else 0
    directory = SWAP_FILE.parent if SWAP_FILE.parent.is_dir() else SWAP_FILE.parent.parent
    return dict(supported=True, backend="systemd", mechanism="swapfile",
                configuredSizeMb=configured, activeFileSizeMb=active, activeSwapSizeMb=total,
                availableBytes=shutil.disk_usage(directory).free, pendingReboot=False,
                optionsGb=list(SWAP_OPTIONS), defaultSizeGb=2)


def stop_swap():
    command("systemctl", "stop", SWAP_UNIT, timeout=210)
    # An administrator could have enabled this same file outside the unit.
    if swap_sizes()[0]:
        command("swapoff", str(SWAP_FILE), timeout=180)


def configure_swap(size):
    if type(size) is not int or size not in SWAP_OPTIONS:
        raise ValueError("Swap size must be 0, 2, 4, or 8 GiB")
    SWAP_FILE.parent.mkdir(parents=True, exist_ok=True)
    if SWAP_FILE.is_symlink() or (SWAP_FILE.exists() and not SWAP_FILE.is_file()):
        raise ValueError("The MeLE swap path is not a regular file")
    if not size:
        stop_swap()
        command("systemctl", "disable", SWAP_UNIT)
        SWAP_FILE.unlink(missing_ok=True)
        return {}

    state = swap_status()
    if state["configuredSizeMb"] == size * 1024 and state["activeFileSizeMb"]:
        return {}

    with TemporaryDirectory(dir=SWAP_FILE.parent, prefix="swap-") as directory:
        stage = Path(directory) / "new"
        previous = Path(directory) / "previous"
        replacing = not SWAP_FILE.exists() or SWAP_FILE.stat().st_size != size * 1024 * MIB
        was_enabled = unit_enabled(SWAP_UNIT)
        if replacing:
            if state["availableBytes"] < size * 1024 * MIB:
                raise ValueError("Insufficient free space for the MeLE swap file")
            stage.touch(mode=0o600)
            command("dd", "if=/dev/zero", f"of={stage}", "bs=1M", f"count={size * 1024}",
                    "conv=fsync", "status=none", timeout=1200)
            command("mkswap", str(stage))
            if SWAP_FILE.exists():
                os.link(SWAP_FILE, previous)
            stop_swap()
        replaced = False
        try:
            if replacing:
                stage.replace(SWAP_FILE)
                replaced = True
            command("systemctl", "enable", SWAP_UNIT)
            command("systemctl", "start", SWAP_UNIT)
            if not swap_sizes()[0]:
                raise ValueError("Ubuntu did not activate the MeLE swap file")
        except (OSError, ValueError, subprocess.SubprocessError):
            if replaced:
                stop_swap()
                if previous.exists():
                    previous.replace(SWAP_FILE)
                else:
                    SWAP_FILE.unlink(missing_ok=True)
            if replacing and state["activeFileSizeMb"]:
                command("systemctl", "start", SWAP_UNIT)
            if not was_enabled:
                command("systemctl", "disable", SWAP_UNIT)
            raise
    return {}


def synchronize_clock(timestamp):
    if type(timestamp) is not int or not 946684800 <= timestamp < 4102444800:
        raise ValueError("Expected a Unix timestamp between 2000 and 2100")
    ntp = command("timedatectl", "show", "--property=NTP", "--value",
                  capture_output=True, text=True, timeout=5).stdout.strip() == "yes"
    if ntp:
        command("timedatectl", "set-ntp", "false")
    try:
        command("timedatectl", "set-time", f"@{timestamp}")
    finally:
        if ntp:
            command("timedatectl", "set-ntp", "true")
    return {}


def power_pending():
    return subprocess.run(["systemctl", "is-active", "--quiet", f"{POWER_UNIT}.timer"],
                          check=False, timeout=5).returncode == 0


def schedule_power(action):
    if not isinstance(action, str) or action not in POWER_ACTIONS:
        raise ValueError("Unknown power action")
    if power_pending():
        raise ValueError("A power action is already scheduled")
    # The timer gives the API time to acknowledge the accepted request.
    command("systemd-run", "--quiet", "--collect", f"--unit={POWER_UNIT}", "--on-active=4s",
            "--timer-property=AccuracySec=1s", "--timer-property=RemainAfterElapse=no",
            "/usr/bin/systemctl", "--no-block", POWER_ACTIONS[action], timeout=8)
    return {}


def configure_samba(payload):
    if not isinstance(payload, dict) or set(payload) != {"enabled", "directory", "password"}:
        raise ValueError("Invalid Samba settings")
    enabled, directory, password = (payload[key] for key in ("enabled", "directory", "password"))
    if type(enabled) is not bool or not isinstance(directory, str) or len(directory) > 1024:
        raise ValueError("Invalid Samba directory or state")
    if not isinstance(password, str) or len(password) > 128 or any(ord(char) < 32 for char in password):
        raise ValueError("Invalid Samba password")
    if enabled:
        result = subprocess.run(["/usr/sbin/pins-mele", "samba-browser-on", directory],
                                input=password + "\n", text=True, stdout=subprocess.DEVNULL, timeout=1200)
    else:
        result = subprocess.run(["/usr/sbin/pins-mele", "samba-browser-off"],
                                stdout=subprocess.DEVNULL, timeout=60)
    if result.returncode:
        raise ValueError("Could not configure the image share. Check the directory and Samba account.")
    return {}
