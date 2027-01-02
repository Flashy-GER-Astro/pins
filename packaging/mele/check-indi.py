"""Exercise package staging and the real settings protocol without touching the host."""
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import patch

import indi
import mele
import settings

check = TestCase()
with TemporaryDirectory() as tmp:
    root = Path(tmp)
    binaries = root / "usr/bin"
    binaries.mkdir(parents=True)
    dropin = root / "usr/lib/systemd/system/pins.service.d"
    dropin.mkdir(parents=True)
    for entry in indi.entries(False):
        path = binaries / entry["Name"]
        path.touch(mode=0o755)
    indi.stage(root)
    assert json.loads((root / "usr/lib/pins-indi/drivers.json").read_text()) == indi.entries(False)
    for package in indi.EXTRAS:
        assert str(indi.ENABLED / package) in (dropin / "indi-path.conf").read_text()

    indi.OPTIONAL = root / "usr/lib/pins-indi/optional"
    indi.ENABLED = root / "enabled"
    indi.SYSTEM = (binaries,)
    settings.LOCK = str(root / "lock")

    def search(query):
        return {pkg["name"] for pkg in mele.indi_packages(True, query)["packages"]}

    assert search("mount") == {"indi-bresserexos2", "indi-celestronaux"}
    assert search("focus") == {"indi-beefocus"}
    assert search("filter") == search("camera") == {"indi-atik", "indi-sx"}
    assert search("xPress") == {"indi-sx"}
    assert not search("flat")
    assert mele.indi_packages(False, "ZWO")["packages"][0]["installed"]
    request = mele.upstream.IndiPackageInstallRequest
    with check.assertRaises(mele.HTTPException) as error:
        mele.install_indi(request(assetName="indi-atik"))
    assert error.exception.status_code == 403
    for invalid in ("../indi-atik", "/bin/sh", "indi-asi", "indi-atik;id"):
        with check.assertRaises(ValueError):
            settings.dispatch({"indiPackage": invalid})
        with check.assertRaises(mele.HTTPException) as error:
            mele.install_indi(request(assetName=invalid), True)
        assert error.exception.status_code == 400
    assert not indi.ENABLED.exists()

    address = str(root / "socket")
    with socket.socket(socket.AF_UNIX) as server, patch.object(mele, "SETTINGS_SOCKET", address):
        server.bind(address)
        server.listen()

        def respond():
            with server.accept()[0] as conn:
                settings.serve(conn)

        for _ in range(2):
            thread = Thread(target=respond)
            thread.start()
            reply = mele.install_indi(request(assetName="indi-atik", type="telescope", label="wrong"), True)
            thread.join()
            assert reply["status"] == "success"
    assert not search("atik")
    roles = mele.indi_registry()["entriesByType"]
    assert any(d["Name"] == "indi_atik_ccd" for d in roles["camera"])
    assert any(d["Name"] == "indi_atik_wheel" for d in roles["filterwheel"])
    (indi.ENABLED / "indi-sx").mkdir()
    with check.assertRaises(ValueError):
        indi.install("indi-sx")
    (indi.OPTIONAL / "indi-sx/indi_sx_wheel").chmod(0o644)
    assert not search("indi-sx")
    with check.assertRaises(ValueError):
        indi.install("indi-sx")

print("MeLE INDI package and settings checks passed")
