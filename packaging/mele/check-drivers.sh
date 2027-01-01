#!/bin/bash
# No hardware access. Check driver resolution with the PINS service environment.
set -euo pipefail
env_line="$(systemctl show pins.service -p Environment --value)"
export LD_LIBRARY_PATH="${env_line#*LD_LIBRARY_PATH=}"
LD_LIBRARY_PATH="${LD_LIBRARY_PATH%% *}"
python3 - <<'PY'
import ctypes

# Match the .NET host's C++ runtime and IoCBindings' unversioned HID preload.
ctypes.CDLL("libstdc++.so.6", mode=ctypes.RTLD_GLOBAL)
ctypes.CDLL("libhidapi-hidraw.so", mode=ctypes.RTLD_GLOBAL)
ctypes.CDLL("liboasisfocuser.so")

for sdk in ("atikcameras", "altaircam", "mallincam", "nncam", "ogmacam",
            "omegonprocam", "svbonycam", "qhyccd", "PlayerOneCamera",
            "PlayerOnePW"):
    ctypes.CDLL(f"lib{sdk}.so")

# Match SVBonyPInvoke: this SDK needs the libusb symbols in the global scope.
ctypes.CDLL("libusb-1.0.so.0", mode=ctypes.RTLD_GLOBAL)
ctypes.CDLL("libSVBCameraSDK.so")
PY
groups="$(systemctl show pins.service -p SupplementaryGroups --value)"
for group in dialout plugdev; do
  getent group "$group" >/dev/null
  grep -qw "$group" <<< "$groups" || { echo "Missing PINS group: $group" >&2; exit 1; }
done
for driver in asi_ccd qhy_ccd playerone_ccd svbony_ccd toupcam_ccd gphoto_ccd eqmod_telescope oasis_focuser; do
  [[ -x "/usr/bin/indi_$driver" ]] || { echo "Missing indi_$driver" >&2; exit 1; }
done
count=0
while read -r driver; do
  [[ "$driver" == /usr/bin/indi_* || "$driver" == /usr/lib/pins-indi/optional/*/indi_* ]] || continue
  deps="$(LC_ALL=C ldd -r "$driver" 2>&1)" || { echo "$driver: $deps" >&2; exit 1; }
  if grep -Eq 'not found|undefined symbol:' <<< "$deps"; then
    echo "$driver: $deps" >&2
    exit 1
  fi
  ((count+=1))
done < <(dpkg-query -L pins-mele-indi)
((count >= 8))
udevadm verify /usr/lib/udev/rules.d/{85-pins-qhy,99-pins-astro}.rules
/usr/lib/pins-indi/fxload -V
echo "MeLE driver checks passed ($count executables and aliases)"
