#!/usr/bin/env bash
# Test the extracted release, not the build host's installation.
set -euo pipefail
root="$(realpath -e "${1:?extracted package root required}")"
core="$root/usr/lib/pins-mele/core"
libs="$root/opt/pins-native/lib:$root/usr/lib/pins-indi:$root/usr/lib/x86_64-linux-gnu:$root/usr/lib"
emulate=(qemu-x86_64 -cpu Nehalem -E "LD_LIBRARY_PATH=$libs")
ulimit -c 0
"${emulate[@]}" "$root/usr/lib/pins-indi/fxload" -V

# A dark exposure exercises FITS output without a star catalogue or hardware.
python3 - "${emulate[@]}" "$root/usr/bin/indi_simulator_ccd" <<'PY'
import base64
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

with tempfile.TemporaryDirectory() as home, subprocess.Popen(
    ["timeout", "60", *sys.argv[1:]], cwd=home, env=dict(os.environ, HOME=home),
    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
) as driver:
    driver.stdin.write(b"""
<getProperties version="1.7"/>
<newSwitchVector device="CCD Simulator" name="CONNECTION"><oneSwitch name="CONNECT">On</oneSwitch></newSwitchVector>
<newSwitchVector device="CCD Simulator" name="CCD_FRAME_TYPE"><oneSwitch name="FRAME_DARK">On</oneSwitch></newSwitchVector>
<newNumberVector device="CCD Simulator" name="CCD_EXPOSURE"><oneNumber name="CCD_EXPOSURE_VALUE">0.1</oneNumber></newNumberVector>
""")
    driver.stdin.flush()
    # Keep stdin open until the asynchronous exposure finishes.
    xml = bytearray()
    for line in driver.stdout:
        if line.startswith(b"<setBLOBVector") or xml:
            xml.extend(line)
        if b"</setBLOBVector>" in line:
            break
    driver.communicate()
    # The driver returns 1 for EOF. Signals and timeouts must still fail.
    if driver.returncode not in (0, 1) or not xml:
        raise SystemExit(f"CCD Simulator failed (status {driver.returncode})")
    frame = ET.fromstring(xml)
    blob = frame.find("oneBLOB")
    if frame.get("state") != "Ok" or blob is None or blob.get("format") != ".fits":
        raise SystemExit("CCD Simulator did not return a FITS image")
    image = base64.b64decode("".join(blob.text.split()), validate=True)
    if len(image) != int(blob.get("size")) or not image.startswith(b"SIMPLE  ="):
        raise SystemExit("Invalid CCD Simulator image")
    print(f"CCD Simulator returned {len(image)} FITS bytes")
PY

# Shared objects often lack a GNU ISA note. Exercise actual native entry points.
"${emulate[@]}" /usr/bin/python3 - "$core" <<'PY'
import ctypes as c
from pathlib import Path
import sys

core = Path(sys.argv[1])
external = core / "External/linux-x64"
for library, symbol in [("SOFA/libsofa_c.so", "iauAnp"), ("NOVAS/libnovas_c.so", "norm_ang")]:
    print(f"Testing {symbol}", flush=True)
    func = getattr(c.CDLL(str(external / library)), symbol)
    func.argtypes = [c.c_double]
    func.restype = c.c_double
    if func(1.0) != 1.0:
        raise SystemExit(f"{symbol} failed")

cv = c.CDLL(str(core / "libOpenCvSharpExtern.so"))
matrix = c.c_void_p()
if cv.core_Mat_new1(c.byref(matrix)) or not matrix or cv.core_Mat_delete(matrix):
    raise SystemExit("OpenCvSharp Mat allocation failed")
print("MeLE native smoke tests passed without AVX")
PY
