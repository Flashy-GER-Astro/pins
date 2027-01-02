"""Root-owned MeLE admin policy. A missing policy preserves legacy protection."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

POLICY = Path("/var/lib/pins-mele/admin-protection")
ADMIN = Path("/etc/pins-mele/admin")


class CodeRequired(ValueError):
    pass


def enabled():
    try:
        return POLICY.read_bytes().strip() != b"off"
    except FileNotFoundError:
        return True


def set_enabled(value, approved):
    if not value and not approved:
        raise CodeRequired("MeLE admin code required")
    if value == enabled():
        return {"enabled": value}

    details = {"enabled": value}
    if value:
        # Only the request that enables protection receives the existing local code.
        code = ADMIN.read_text().strip()
        if len(code) != 20 or any(character not in "0123456789abcdef" for character in code):
            raise ValueError("MeLE admin code unavailable")
        details["adminCode"] = code

    POLICY.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=POLICY.parent, delete=False) as stream:
        pending = Path(stream.name)
        try:
            stream.write("on\n" if value else "off\n")
            stream.flush()
            pending.chmod(0o644)
            os.replace(pending, POLICY)
        finally:
            pending.unlink(missing_ok=True)
    return details
