"""Handle one local systemd socket connection. Never accept commands or paths."""
import fcntl
import json
import socket
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, "/opt/pins-mele")
import region
import wifi

LOCK = "/run/pins-mele-settings.lock"


def dispatch(payload):
    if not isinstance(payload, dict):
        raise ValueError("Invalid settings")
    if "operation" in payload:
        return wifi.apply(wifi.validate(payload))
    changes = region.validate(payload)
    if changes:
        region.apply(changes)
    return {}


def serve(conn):
    conn.settimeout(5)
    try:
        line = conn.makefile("rb").readline(4097)
        if len(line) > 4096 or not line.endswith(b"\n"):
            raise ValueError("Invalid settings request")
        with open(LOCK, "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = dict(status="success", **dispatch(json.loads(line)))
    except BlockingIOError:
        result = dict(status="failed", error="Another settings change is running")
    except ValueError as exc:
        result = dict(status="failed", error=str(exc))
    except (OSError, subprocess.SubprocessError):
        result = dict(status="failed", error="Ubuntu could not apply the settings")
    conn.sendall(json.dumps(result).encode() + b"\n")


if __name__ == "__main__":
    with socket.socket(fileno=0) as connection:
        serve(connection)
