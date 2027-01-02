# Field test – P.I.N.S for Mini-PCs x64

[Deutsche Version](Feldtest_DE.md) · [Quick reference](README.md)

Use Ubuntu Server 24.04 or 26.04 LTS (`amd64`) on an Intel or AMD Mini-PC with x86-64-v2 support.

- **Minimum performance target** — Intel Celeron N5105 or equivalent.
- **Recommended** — Intel N100 or faster, or a comparable AMD processor.

This guide starts from an installed Ubuntu system. For initial setup, connect
Ethernet with internet access, a monitor, and a keyboard. Leave astronomy
accessories unplugged at first. Keep a smartphone or laptop on the same
network ready. All tests below are still open on the Mini-PC hardware.

After step 2, if you have a PINS archive for your Ubuntu release, follow the
[archive installation guide](distribution/INSTALL_EN.md) and continue at step 5.
Otherwise use steps 3 and 4 to build from source.

## 1. Prepare Ubuntu – on the Mini-PC console

Use a regular user account with `sudo` privileges that should also own the
captured images. Back up any existing profiles, images, and network files
externally. The installer installs packages and services system-wide. A fresh
system without the Pi daemon is easiest.

```bash
grep PRETTY_NAME /etc/os-release
dpkg --print-architecture
whoami
free -h
swapon --show
df -h / /home /tmp
sudo apt update
sudo apt install git git-lfs openssh-server curl tmux usbutils pciutils
sudo systemctl enable --now ssh
ip -br -4 addr
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

Expected: Ubuntu 24.04 or 26.04.x, `amd64`, and a non-root user. Reserve at least
30 GB of free disk space for the source build, plus space for images. With
8 GB RAM, 2–4 GB of swap is recommended as headroom. If memory is tight, run
with `BUILD_JOBS=1`. Note your username, LAN IP, and SSH fingerprint. Work
only on a trusted local network and do not forward ports to the internet.

## 2. Sign in on the Mini-PC

Continue directly at Step 3 on the local console, or connect via SSH from
Windows PowerShell. Adjust the username and IP address. On first connect,
compare the SSH host fingerprint with the one noted in Step 1.

```powershell
ssh username@ipadress
```

All remaining shell commands run in Bash on the Mini-PC.

## 3. Clone PINS from GitHub

For the initial installation, use the
[develop branch of Flashy-GER-Astro/pins](https://github.com/Flashy-GER-Astro/pins/tree/develop).
Git LFS downloads the large files during cloning. The public repository can
be read without signing in to GitHub.

Use a dedicated, clean directory. The build replaces external SDK and plugin
directories inside the working tree. If `~/pins-mele-src` already exists,
choose another free name and update Step 4 accordingly.

```bash
git lfs install &&
git clone --branch develop https://github.com/Flashy-GER-Astro/pins.git "$HOME/pins-mele-src" &&
cd "$HOME/pins-mele-src" &&
git lfs fsck &&
git remote get-url origin &&
git status -sb &&
git rev-parse HEAD &&
bash -n build-and-install-pins-x64.sh &&
ls packaging/mele/{build.sh,drivers.sh,pins-mele,mele.py}
```

Only proceed if every command succeeded. Expected: `Git LFS fsck OK`, the
GitHub URL above, and `## develop...origin/develop` with no local changes.
Record the commit ID in the acceptance checklist. If LFS fails in the cloned
directory, run `git lfs pull` and then `git lfs fsck`.

## 4. Build and install

```bash
cd "$HOME/pins-mele-src" && tmux new -s pins
```

Run inside the new `tmux` session as the regular login user. The script
prompts for `sudo` when required. The `mele` profile uses two parallel build
jobs and sets up INDI, native camera SDKs, ASTAP, and the D20 star database,
among other components.

```bash
cd "$HOME/pins-mele-src" || exit
set -o pipefail
PINS_PROFILE=mele AUTO_CLONE_PINS_REPO=false bash build-and-install-pins-x64.sh 2>&1 | tee "$HOME/pins-build.log"
echo "Build status $?"
```

Useful optional environment variables (prefix before `PINS_PROFILE=mele` or
export beforehand):

- `MELE_D20_DEB="$HOME/d20_star_database.deb"`: reuse a local D20 archive
  instead of downloading it (adjust the path; the installer verifies the same
  SHA-256 checksum and skips installation if all 1,476 tiles are already
  present).
- `SETUP_ASTAP=false`: skip downloading/extracting the D20 star catalogue.
- `MELE_SUDO_KEEPALIVE=false`: disable the per-minute `sudo` ticket refresh
  during the build (reattach to the session when prompted later).
- `MELE_OFFLINE_SKY_MAP=true`: download the optional Offline Sky Map Cache
  (`FramingAssistantCache`), replacing any existing cache. ASTAP and D20 are
  independent of this setting.
- `REUSE_SUCCESSFUL_BUILD=false`: force a fresh package rebuild instead of
  reusing cached `.deb` artifacts.
- `BUILD_JOBS=1`: reduce memory pressure on 8 GB hosts if an out-of-memory
  error occurs.

Only proceed if the build exits with status `0`. If SSH disconnects, reconnect
and run `tmux attach -t pins`. Do not start a second build in parallel. On
failure, inspect `tail -n 100 ~/pins-build.log` first. If memory exhaustion
is confirmed, save the previous log and rerun with `BUILD_JOBS=1`.

## 5. Verify services, time, installation, and reboot

For the checks in steps 5 and 7, enter the extracted archive directory. For a source build run `cd ~/pins-mele-src` instead. Return to this directory after reboot.

```bash
systemctl is-active pins sysupdate-api NetworkManager
curl -fsS http://127.0.0.1:8000/health
timedatectl
ip -br -4 addr
if [[ -f packaging/mele/check.sh ]]; then bash packaging/mele/check.sh; fi
bash packaging/mele/check-installed.sh
```

Expected: three times `active`, `"ok"` in the JSON response, and passing
results from `check-installed.sh`. Only the source tree includes `check.sh`
and `check-build.sh`. Optionally,
`bash packaging/mele/check-build.sh` runs local regression checks for build
helpers (`mele_source_hash` and the `sudo` refresh loop) without network,
package installation, or a `sudo` ticket.

On a smartphone in the LAN, open `http://192.168.1.50:5000` (using the actual
Mini-PC IP). Touch-N-Stars must load the equipment view. Before field testing,
verify time, time zone, and site coordinates in the profile. With
`pins-mele-system` 1.0.9, change the region in the wizard over Ethernet
and enter the admin code if protection is enabled. With scanning off select
**Field hotspot**, save a password and join PINS-MeLE from a second device.
Switch back to **Automatic fallback** over Ethernet. The LAN page must
remain reachable even with Wi-Fi disconnected. After reboot check `iw reg get`, `timedatectl`, `locale`
and the local keyboard. The SSH client's keyboard is unaffected.

With `pins-mele-system` 1.0.13, sync the clock under **PINS → System** and
check the time, time zone and NTP status with `timedatectl`. In expert mode
enable 2 GiB of PINS swap and verify it with `swapon --show`.

With no active capture, secure the equipment and use **Restart** in
Touch-N-Stars (enter the admin code if prompted). SSH will disconnect. After the reboot,
repeat the service checks and browser load without starting any service
manually. Verify that PINS swap is still active, then disable it. Test
**Shut down** the same way before field use. The console also supports
`sudo reboot` and `sudo poweroff`.

```bash
systemctl show pins sysupdate-api -p ActiveState -p NRestarts
sudo journalctl -b -u pins -u sysupdate-api -n 100 --no-pager
sudo ss -ltnp | grep -E ':(5000|4782|1888|8000)\b'
```

If services respond locally but your phone cannot connect, check guest
networks, client isolation, and the firewall. Do not disable the firewall
blanket-wide.

## 6. Reference capture with simulators

1. Create a dedicated test profile in Touch-N-Stars. Select FITS and a local,
   user-writable capture directory. Create it first with
   `mkdir -p "$HOME/PINS-Test"` and check its full path with
   `realpath "$HOME/PINS-Test"`.
2. In INDI device management, start and connect CCD Simulator and Telescope
   Simulator. Add the focuser and filter wheel simulators if desired. Do not
   start a second `indiserver` alongside PINS.
3. Run one saved 2 s single exposure and a 5 × 5 s series without guiding or
   dithering. Verify preview rendering, file count, and timestamps.
4. Abort a 30 s exposure and immediately capture another 2 s frame. The camera
   must return to ready state and save the new image.

```bash
find "$HOME/PINS-Test" -type f -iname '*.fit*' -printf '%TY-%Tm-%Td %TH:%TM %s %p\n'
```

Expect six distinct, readable images before the abort test. If anything fails
here, investigate the software first. Afterwards disconnect the simulators and
create a separate profile for real hardware.

### Guiding and dithering with the simulator

1. In the test profile select **Internal Guider** under **Equipment → Guider**.
   In the guider settings select **Simulator** as the guide source. This
   simulates both the guide camera and the mount. Reconnect the guider to
   apply the source.
2. On the **Guiding** page start guiding. Check that the calibration finishes,
   the state reaches **Guiding**, and guide steps appear.
3. In the wizard's dither step enter the desired shift in imaging camera
   pixels and apply the result. Check that the guide scope focal length,
   the guide camera pixel size and binning, and the imaging scale match
   the test configuration. Reopen the step and check the saved value.
4. Trigger a dither on the **Guiding** page. Check that settling completes
   and guide corrections resume. Stop guiding and disconnect the simulator
   before switching profiles.

## 7. USB and real hardware one by one

This profile installs INDI Core `2.1.9` with simulators and built-in drivers
such as LX200 and Celestron. The companion package `pins-mele-indi` adds
selected drivers from pinned `indi-3rdparty` `v2.1.9` (`asi`, `playerone`,
`svbony`, `astroasis`, `qhy`, `gphoto`, `eqmod`, and ToupCam-only `toupbase`).

`pins-mele-indi` also stages 13 native vendor SDKs under `/usr/lib/pins-indi`
(`libasi`, `libplayerone`, `libsvbony`, `libtoupcam`, `libastroasis`, `libqhy`,
`libatik`, `libaltaircam`, `libmallincam`, `libnncam`, `libogmacam`,
`libomegonprocam`, and `libsvbonycam`). The `pins.service` unit exposes this
directory through `LD_LIBRARY_PATH` after `/usr/local/lib` for source builds
or `/opt/pins-native/lib` for archive installations. The adapter
`SVBonyPInvoke` preloads `libusb-1.0.so.0` into the global linker scope so
`libSVBCameraSDK.so` can resolve `libusb` symbols.

Connect only **one** access path (either INDI or native SDK) per device in
your equipment profile. Having an SDK present does not guarantee support for
every hardware model.

| Device family | INDI drivers (examples) | Native SDK path in x64 bundle |
| --- | --- | --- |
| ZWO ASI | `indi_asi_ccd`, `indi_asi_wheel`, `indi_asi_focuser` | Native SDK in x64 bundle (ASI) |
| ToupTek | `indi_toupcam_ccd`, `indi_toupcam_wheel` | Native SDK in x64 bundle (ToupTek) |
| QHY | `indi_qhy_ccd`, `indi_qhy_focuser` | INDI recommended (native `libqhyccd.so` also via `/usr/lib/pins-indi`) |
| Player One | `indi_playerone_ccd`, `indi_playerone_wheel` | INDI recommended (native `libPlayerOneCamera.so` / `libPlayerOnePW.so` also via `/usr/lib/pins-indi`) |
| SVBONY | `indi_svbony_ccd` | INDI recommended (native `libSVBCameraSDK.so` also via `/usr/lib/pins-indi`) |
| DSLR | `indi_gphoto_ccd`, e.g. `indi_canon_ccd` | System `libgphoto2` |
| Sky-Watcher | `indi_eqmod_telescope`, `indi_azgti_telescope` | Use INDI |
| Astroasis | `indi_oasis_focuser`, `indi_oasis_filter_wheel` | Native SDK in x64 bundle (Oasis) |
| Atik / ToupTek OEMs | No extra INDI drivers in `pins-mele-indi` | Native SDKs via `/usr/lib/pins-indi` (may need custom udev rules) |
| Nitecrawler, Wanderer | No extra INDI drivers in `pins-mele-indi` | Native SDK in x64 bundle (Nitecrawler, Wanderer) |

The INDI drivers require the matching Core package version; do not install
same-named drivers from other repositories on top of them. A private FX3-capable
`fxload` (built from `libusb` `v1.0.27`) and QHY firmware live under
`/usr/lib/pins-indi`. The pinned SDK is missing `QHY492.img`, so the
automatic firmware rule for `1618:c492` is omitted. For ToupTek devices using
shared Cypress vendor IDs (`0547` / `04b4`), the udev rule also matches the
manufacturer or product string; OEM variants may require an additional rule.

Before connecting hardware, verify the installed drivers, native SDK
loads under the `pins.service` `LD_LIBRARY_PATH`, udev rules, `fxload`, and
the running service groups:

```bash
bash packaging/mele/check-drivers.sh
systemctl show pins -p User -p SupplementaryGroups
grep '^Groups:' "/proc/$(systemctl show pins -p MainPID --value)/status"
getent group dialout plugdev
```

The service receives `dialout` and `plugdev` through its systemd drop-in;
your SSH session's groups remain unchanged. The numeric GIDs from `getent`
must appear in the `Groups:` line. Replug USB devices after installation.
Open a second SSH terminal running `sudo journalctl -kf`, plug in each
device individually using its manufacturer-specified power supply, and
compare output after each connection:

```bash
lsusb
lsusb -t
ls -l /dev/serial/by-id/ 2>/dev/null
```

Prefer the stable `by-id` path for serial devices. On USB errors, substitute
the bus and device numbers from `lsusb`, e.g. `ls -l /dev/bus/usb/001/004`.
Record vendor ID, product ID, device group, and service groups on permission
errors. Never grant world-writable permissions. Only a live connect-and-capture
test confirms hardware support.

| Device (if present) | Test with matching INDI driver | Pass criteria |
| --- | --- | --- |
| Main camera | Cap on, save 10 × 2 s at full resolution | 10 readable files, no USB reset |
| Filter wheel | Move to two populated slots and return | Reported and physical positions match |
| Focuser | Record start value, make a small move away from end stops, and return | Position matches, no end-stop hit |
| Guide camera | Stream live frames during the main camera series | Both cameras deliver images |
| Mount | Connect only first; verify time, site, park state, and coordinates | Values plausible and link stable |

Perform mount slewing tests outdoors with clear sky and unobstructed cable
routing under direct supervision. Verify the park position and emergency stop
first. Issue a small manual move, stop it, and then park. Abort immediately
on wrong direction, cable snag, or implausible coordinates. Do not run
automated GoTo before this check passes.

## 8. Wi-Fi and field operation

Keep Ethernet plugged in for the first test and work at the local console.
Replace `wlp2s0` with the Wi-Fi interface name reported by `nmcli`.

```bash
nmcli device status
iw dev
nmcli -g WIFI-PROPERTIES.AP device show wlp2s0
sudo pins-mele wifi "My-WiFi" wlp2s0
ip -br -4 addr
```

If the adapter shows `unmanaged`, inspect ownership with
`networkctl status wlp2s0`. The installer leaves Netplan untouched. If needed,
hand only the Wi-Fi interface from `networkd` to NetworkManager, test at the
local console with `sudo netplan try`, and keep Ethernet intact. If no
adapter appears, check `lspci -nnk` and
`sudo journalctl -k -b | grep -i firmware`. If AP mode is unsupported, skip
and record the hotspot test.

1. Open Touch-N-Stars over the Wi-Fi IP. Briefly unplug Ethernet, reload the
   page, and trigger a simulator capture. Plug Ethernet back in.
2. Start the hotspot from the console (this disconnects the Wi-Fi client):

```bash
sudo pins-mele hotspot wlp2s0
sudo nmcli -s -g 802-11-wireless-security.psk connection show PINS-MeLE
ip -4 addr show dev wlp2s0
```

3. Connect a smartphone to **PINS-MeLE** (keep the password private and stay
   connected without internet). The phone must receive an IP address. Open the
   Mini-PC IPv4 address (without prefix length) on port `5000` and test a capture.
4. For the automatic fallback test, stop the manual hotspot and enable the
   timer:

```bash
sudo pins-mele hotspot-off
sudo pins-mele fallback-on wlp2s0
systemctl list-timers pins-mele-fallback.timer
```

5. With Ethernet connected, the hotspot must **not** start. Reboot with
   Ethernet unplugged and outside known Wi-Fi networks. Checks start roughly
   90 s after boot and run every minute. Test again from the smartphone after
   two to three minutes. An IPv4 default route or any connected/connecting
   Ethernet or Wi-Fi device suppresses the hotspot. A direct, gateway-free
   Ethernet link to a laptop owned by `networkd` (`unmanaged`) also
   suppresses fallback as long as it has `LOWER_UP` carrier and an IPv4
   address. An already running hotspot stays active.
6. To revert, reconnect Ethernet, run `sudo pins-mele fallback-off`, and run
   `sudo pins-mele hotspot-off` if active. Reconnect to your home Wi-Fi if
   needed, and re-enable the timer later for field use.

## 9. Optional read-only image access from Windows

Run on a trusted LAN using the example directory from Step 6:

```bash
sudo pins-mele samba-on "$HOME/PINS-Test"
```

Open e.g. `\\192.168.1.50\PINS-Images` in Windows Explorer using your Ubuntu
username and the Samba password you set. Copy and open a FITS file. Creating
a new empty test folder must fail. Remove the share again with
`sudo pins-mele samba-off` when no longer needed.

## 10. ASTAP and stress test

```bash
ls -l /usr/bin/astap_cli
find /usr/share/astap/data -maxdepth 1 -name 'd20_*.1476' -xtype f | wc -l
grep -H . /sys/class/hwmon/hwmon*/name
watch -n 5 'free -h; df -h /home; grep -H . /sys/class/hwmon/hwmon*/temp*_input'
```

The D20 catalogue must report exactly `1476` tiles. On Intel, if no package
sensor (`Package id`) or `x86_pkg_temp` zone is readable, PINS falls back to
the hottest readable `Core *` sensor. On AMD (`k10temp` / `zenpower`), PINS
prefers `Tdie` over `Tctl` (`Tctl` is a control value and may carry an
offset). `coretemp` reports temperatures in millidegrees Celsius; match the
right `hwmon` directory via its `name` file. Exit `watch` with `Ctrl+C`.

1. In the profile, select ASTAP at `/usr/bin/astap_cli`. Verify focal
   length, pixel size, and binning. Solve a sharp, star-rich FITS file with a
   known position (without syncing or moving the mount) and compare the solved
   center against the expected field. Dark frames are unsuitable.
2. Stress-test for at least one hour using the final USB hub, storage, and
   power supply. As a baseline, capture 120 × 30 s without dithering using a
   capped main camera and parallel guide camera. Estimate disk usage first
   (measured file size × 120 plus reserve).
3. Monitor temperatures, free disk space, and reachability. Abort on repeated
   USB drops, thermal warnings, or low disk space. Afterwards verify file
   count and inspect the first and last saved frames.

```bash
sudo journalctl -k -b | grep -Ei 'usb.*(reset|disconnect)|throttl|thermal|out of memory|oom-kill'
systemctl show pins sysupdate-api -p ActiveState -p NRestarts
```

Correlate timestamps with the test window and evaluate intentional unplugs
separately. Finally park the mount, warm up any cooled camera per the
manufacturer's instructions, disconnect devices, and run `sudo poweroff`. Only
remove power after full shutdown. Power back on and repeat Step 5. Automatic
power-on after power loss depends on the Mini-PC firmware configuration.

## Acceptance checklist

Record date, Git HEAD, Ubuntu version, kernel (`uname -r`), device names,
drivers, USB hub, power supply, and storage path. Mark each item OK, Failed,
or Not tested. Never include passwords or API tokens in shared logs.

| Check | Result | Measurement or error with timestamp |
| --- | --- | --- |
| Build, services, reboot, and cold boot | open | |
| Simulator capture, abort, and recovery | open | |
| Main camera and guide camera simultaneously | open | |
| Filter wheel, focuser, and mount | open | |
| Wi-Fi client, manual hotspot, and fallback | open | |
| Read-only Samba share | open | |
| ASTAP solve on known star field | open | |
| Stress test | open | Frames, temperature range, USB resets, restarts |

Only move to field deployment after all required components pass. See the
[quick reference](README.md) for additional Mini-PC operational commands.
