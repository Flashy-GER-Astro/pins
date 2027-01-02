# P.I.N.S for Mini-PCs x64 on Ubuntu Server 24.04 or 26.04 amd64

Use Ubuntu Server 24.04 or 26.04 LTS (`amd64`) on an Intel or AMD Mini-PC with x86-64-v2 support.

- **Minimum performance target** — Intel Celeron N5105 or equivalent.
- **Recommended** — Intel N100 or faster, or a comparable AMD processor.

The MeLE Quieter 3Q with an N5105 and 8 GB RAM is an example of a minimum configuration. The profile name `mele`, package names and hotspot name `PINS-MeLE` apply across vendors.

Ubuntu 24.04.5 and 26.04.1 passed WSL tests for installation, upgrade, restart, removal, reinstallation and simulator capture. Physical USB devices, networking, cooling and cold boot still need verification on the Mini-PC.

Download the archive for your Ubuntu version and `SHA256SUMS` from [Beta 1 (v1.2.0-x64)](https://github.com/Flashy-GER-Astro/pins/releases/tag/v1.2.0-x64). Follow the [English](distribution/INSTALL_EN.md) or [German](distribution/INSTALL_DE.md) installer guide. The installer checks the Ubuntu release and package checksums before invoking sudo. Use the same login for upgrades. Normal package removal preserves user profiles, images and local configuration.

OpenCV 4.11 on Ubuntu 26.04 omits the FFmpeg video backend because FFmpeg 8 removed APIs it uses. Plugins that require this backend may be affected. OpenCV videoio and the INDI camera drivers remain enabled.

### CPU compatibility

The Celeron N5105 supports x86-64-v2 and lacks AVX. Avoid the Ubuntu 26.04
archive from `v1.1.0-x64` on this CPU. Its SOFA library can crash PINS with
`SIGILL`, and its INDI executables require x86-64-v3.

Mini-PC source builds target x86-64-v2 and rebuild OpenCV and LibXISF once if
their CPU target is unknown. Use standard amd64 build dependencies. The
26.04 release job uses a stock Ubuntu container to avoid the runner's
amd64v3 packages. Package installation still runs on a systemd host.

The release build extracts the generated DEBs into a temporary directory.
`check-isa.py` rejects explicit v3/v4 requirements. Since shared libraries
can omit ISA notes, `check-cpu.sh` also runs fxload, the CCD simulator and
native SOFA, NOVAS and OpenCvSharp calls with QEMU's Nehalem CPU model.
These checks do not cover every code path in proprietary camera SDKs.

[Step-by-step installation and hardware test guide (English)](fieldtest.md) · [Deutsche Anleitung](Feldtest_DE.md)

If the D20 download is slow, set `export MELE_D20_DEB=/absolute/path/to/d20_star_database.deb` before installation. The installer checks the file against the pinned SHA256 digest.

See the [Beta 1 release notes](BETA_1.md) for highlights, upgrade instructions and known limitations.

## Build from source

Run from a dedicated Linux checkout as the intended login user with sudo access.
The installer replaces its external SDK and plugin checkouts. Core and plugin
packages stage files under `/usr/lib/pins-mele`. The installer records the
login account and destinations locally in `/etc/pins-mele/target` and creates
`/etc/systemd/system/pins.service.d/target.conf`. Run the installer on each
target before using individual packages. Deployment into the home directory
runs as the login user and requires space for a second copy. The `.NET` SDK version
follows [`global.json`](../../global.json) (`10.0.400`, `rollForward: latestPatch`).

```bash
PINS_PROFILE=mele bash build-and-install-pins-x64.sh
```

Common build options:

- `BUILD_JOBS=1`: lower parallel build memory usage on 8 GB hosts (default: `2`).
- `MELE_SUDO_KEEPALIVE=false`: disable per-minute `sudo` ticket refresh during the build.
- `MELE_OFFLINE_SKY_MAP=true`: download the optional Offline Sky Map Cache (`FramingAssistantCache`).
- `SETUP_ASTAP=false`: skip installing the ASTAP D20 catalogue.
- `MELE_D20_DEB=/path/to/d20_star_database.deb`: reuse a local D20 archive (checksum-verified).
- `REUSE_SUCCESSFUL_BUILD=false`: force a full rebuild instead of reusing cached `.deb` artifacts.

Open Touch-N-Stars on port 5000. The backend, ninaAPI and system status service
use 4782, 1888 and 8000 respectively. Use a trusted local network. The frontend
uses a shared device token. On fresh installations admin code protection is off by default. Enable it in the **Higher security** wizard step or under **Settings → System**.
The browser shows the code when protection is enabled. Turning protection off
requires the code. Upgraded installations keep their existing protection.
The unprivileged API checks its systemd credential and forwards changes over
a group-restricted Unix socket. The settings helper checks the policy again
and serializes changes. Older clients can still use the interactive approval
commands. Only the Mini-PC build applies
`frontend.patch` to the pinned Touch-N-Stars revision before the Vue build.
Mini-PC archive installations use the [GitHub updater](#github-release-updates).
Source installations can be updated by rerunning the build. An existing Pi
daemon conflicts with this package and requires separate removal.

## Regional settings (pins-mele-system 1.0.9 or later)

Keep Ethernet connected. In **Regional settings** choose the actual Wi-Fi country,
time zone, UTF-8 locale and XKB layout. Apply changes and unlock the device
if admin code protection is enabled. To recover the code
use `sudo pins-mele admin-code`. Access lasts 15 minutes or until reload.
Use an isolated network because the web interface uses HTTP.

The keyboard setting is for the local console after reboot. Changing layouts
clears the previous XKB variant. The locale affects new sessions. Without a
radio the country is stored for the next boot or adapter arrival. Check
`iw reg get` on hardware, especially with firmware-managed radios. The app
language, browser keyboard and NINA observing location are separate.

## Network

For the wizard and hotspot controls see [the network setup guide](distribution/INSTALL_EN.md).
The wizard targets one managed Wi-Fi adapter. Selecting a mode without
a hotspot profile prompts for a password before activation. The service reads scan
results from NetworkManager and does not receive sudo privileges. Enterprise
authentication, open networks and dual-radio role assignment are outside
this wizard workflow.

Keep Ethernet available for the first setup. Use `nmcli device status` to find
a managed Wi-Fi adapter. Ubuntu Server installations with Wi-Fi already owned
by networkd need a deliberate handoff to NetworkManager first. The installer
does not rewrite Netplan. Leave the interface argument off to use the first
available managed adapter.

```bash
sudo pins-mele wifi "Home SSID" wlp2s0
sudo pins-mele fallback-on wlp2s0
sudo nmcli -s -g 802-11-wireless-security.psk connection show PINS-MeLE
```

The last command shows the generated hotspot password locally. Keep it private.
The optional timer starts checking 90 seconds after boot and then once a minute.
It starts the WPA2 hotspot only if there is no IPv4 default route and no
connected or connecting Ethernet or Wi-Fi device. Unmanaged Ethernet with
carrier and an IPv4 address also prevents fallback without a gateway.
An active hotspot stays up
until stopped. Switching the same adapter can disconnect an SSH session.

```bash
sudo pins-mele hotspot wlp2s0
sudo pins-mele fallback-off
sudo pins-mele hotspot-off
```

## System controls

With `pins-mele-system` 1.0.13 and the matching Touch-N-Stars build:

- Under **PINS → System**, **Sync now** sets the Mini-PC clock to the browser
  device's time. Ubuntu keeps its configured time zone and returns to the
  previous NTP mode. Mount time synchronization has its own profile switch.
- The expert System tab can add a 2, 4 or 8 GiB PINS swap file or remove it.
  The change applies immediately and survives reboot. The System tab shows
  total active swap, including Ubuntu-managed swap. Resizing needs enough
  free space to create the new file before removing the old one.
- **Restart** and **Shut down** use the existing equipment confirmation and
  ask for the admin code when protection is enabled. The settings service acknowledges the request before
  systemd performs it. Finish captures and park equipment first. SSH and
  the local console also support `sudo reboot` and `sudo poweroff`.

The Mini-PC reports CPU temperature through Linux sensors. Raspberry Pi firmware
voltage and throttling indicators apply to the Pi hardware.

## Images

Under **PINS → Pictures/Services**, enable the read-only SMB share with the
capture directory under your home and enter a Samba password on first use.
The helper installs Samba if needed and adds a dedicated include to smb.conf.
Connect to
`\\<host>\PINS-Images` with the installation username and Samba password.
Disabling the share leaves other shares, the Samba account and service intact.
The same share can be managed on the console:

```bash
sudo pins-mele samba-on "$HOME/Documents/N.I.N.A"
sudo pins-mele samba-off
```

Ubuntu supplies `astap-cli`. The installer verifies and extracts the D20
catalogue into `/usr/share/astap/data`. Use `SETUP_ASTAP=false` to skip the
catalogue download or set `MELE_D20_DEB` to a local archive with the same
checksum. Set existing profiles to `/usr/bin/astap_cli` if needed.

### Star databases in Touch-N-Stars

With `pins-mele-system` 1.0.10 and the matching Mini-PC frontend, wizard step
16 and the ASTAP plate solver settings share the same inventory. It checks
the expected filenames, readable non-empty files (including symlink targets)
and aggregate tile size of each pinned Linux release. This is a completeness
check, not a byte-by-byte integrity check of already installed files.

The installer and the wizard share `astap.py`. The Mini-PC build applies
`astap.patch` only to its pinned Vue checkout. It uses D20 when optics are
unknown and the existing field-of-view calculation otherwise. See the
[ASTAP database guide](https://www.hnsky.org/astap.htm) for field coverage.
The Raspberry Pi image keeps its own defaults.

When protection is enabled, installation requires the admin code. The local helper
checks available space for both the download and extracted files plus
32 MiB, downloads as an unprivileged user, verifies the pinned SHA-256,
and extracts only verified packages without executing package scripts.
The helper publishes only catalog tiles and restores previous entries on
a failed replacement. Reopen the panel to resume monitoring a running job.
Job history is in memory and resets when the API service restarts.

When updating a catalog, verify its official Linux archive, tile naming,
size and digest together. Test against a temporary data directory first.

## Drivers and USB

The installer builds INDI Core `2.1.9` and the companion `pins-mele-indi`
package from pinned `indi-3rdparty` `v2.1.9`:

- Selected INDI drivers: `asi`, `playerone`, `svbony`, `astroasis`, `qhy`,
  `gphoto`, `eqmod`, and ToupCam-only `toupbase`.
- Optional offline packages: Atik and Starlight Xpress (camera and wheel),
  Bee Focuser, Bresser EXOS-2 and Celestron AUX. The Mini-PC build generates
  `/usr/lib/pins-indi/drivers.json` and places the optional executables outside
  the default PATH. The settings service enables a complete package via a
  persistent link under `/var/lib/pins-mele/indi`. Only the PINS service
  includes those directories in PATH. Touch-N-Stars checks for executable
  drivers on each list refresh, including existing user registry entries.
  Install the matching plugin, system and driver packages together.
- Native vendor SDKs staged privately under `/usr/lib/pins-indi`: `libasi`,
  `libplayerone`, `libsvbony`, `libtoupcam`, `libastroasis`, `libqhy`,
  `libatik`, `libaltaircam`, `libmallincam`, `libnncam`, `libogmacam`,
  `libomegonprocam`, and `libsvbonycam`. `pins.service` exposes this directory
  via `LD_LIBRARY_PATH` after `/usr/local/lib` (source) or `/opt/pins-native/lib` (archive), and `SVBonyPInvoke`
  preloads `libusb-1.0.so.0` into the global linker scope for
  `libSVBCameraSDK.so`.
- Private `fxload` (built from `libusb` `v1.0.27` with FX3 support) and QHY
  firmware under `/usr/lib/pins-indi`, excluding `QHY492.img` (missing from the
  pinned SDK).
- udev rules (`85-pins-qhy.rules` and `99-pins-astro.rules`), a systemd drop-in
  granting `SupplementaryGroups=dialout plugdev` to `pins.service`, and
  third-party license notices in `/usr/share/doc/pins-mele-indi`.

## Guiding and dithering

The setup wizard prefers **Internal Guider**. In the guiding step, connect
the guide camera in its own equipment slot and enter the guide scope focal
length. The internal guider uses the mount's pulse guide interface by default.
The dither step uses both cameras' image scales and the guide camera binning
to save the offset in guide camera pixels in the active profile. A sequence
still needs a dither instruction or trigger to apply the offset.

PHD2 is optional. To use it, run a separately installed PHD2 instance with
**Tools → Enable Server** and select PHD2 under **Equipment → Guider**.
Enter its host and port in the guider settings (port 4400 for instance 1).
Configure the camera and mount in PHD2 itself if using the manual camera
option in Touch-N-Stars. For a graphical Ubuntu installation, the
[Open PHD Guiding download page](https://openphdguiding.org/downloads/)
links to the optional Ubuntu packages. On a headless Mini-PC, PHD2 can run
on a separate machine with a graphical session. The extended device
configuration functions in Touch-N-Stars require the PINS PHD2 build.

See the [simulator procedure](fieldtest.md#guiding-and-dithering-with-the-simulator)
for a hardware-free check of calibration, tracking and dither settling.

## GitHub release updates

The setup wizard and **PINS → Upgrade** check
[Flashy-GER-Astro/pins releases](https://github.com/Flashy-GER-Astro/pins/releases)
for the archive matching the installed Ubuntu release and amd64. **Stable**
checks published regular releases. **Pre-Release** checks published previews.
**Manual** shows the local installation and opens the release page without
checking GitHub from the Mini-PC. The installed Debian package version and the
release tag use different version numbers.

Browser updates require a release archive that installed the release tag
marker. For source installations and older archives without the marker,
install a current Mini-PC release once using the
[Ubuntu installation guide](distribution/INSTALL_EN.md). A tagged archive
build records its tag in the `pins` package.

Stop captures and sequences before starting an update. Select the offered
release, confirm the restart and enter the admin code if protection is enabled. The systemd
update service downloads the archive from the fixed repository, verifies
the release and Debian package checksums, and installs the verified package
set through APT. The progress panel and its phase log are restored after
the API restarts or the browser is reopened.

On failure, the panel reports the last job state. For the full download and
installation diagnostics use `sudo journalctl -u pins-mele-update.service`.
If APT failed during installation, resolve the reported package problem
before rerunning the matching release installer.

## Checks

```bash
bash packaging/mele/check.sh
bash packaging/mele/check-installed.sh
bash packaging/mele/check-drivers.sh
bash packaging/mele/check-build.sh
systemctl status pins sysupdate-api NetworkManager
curl -fsS http://127.0.0.1:8000/health
journalctl -u sysupdate-api -u pins -n 100
```

- `check.sh`: offline checks for NetworkManager keyfile parsing, fallback
  decisions, regional settings and approval, ASTAP inventory and installation jobs,
  Samba error handling, and simulated Intel and
  AMD CPU sensors.
- `check-installed.sh`: verifies user directory permissions, `pins` package
  dependencies, `libindi1` SONAME symlinks, and the `ldconfig` trigger (run as
  the installation user).
- `check-drivers.sh`: verifies `pins.service` groups, installed INDI drivers
  (`ldd -r`), loading of native SDKs including the Oasis focuser with the service `LD_LIBRARY_PATH`
  (including the `libusb` preload for `libSVBCameraSDK.so`), udev rules, and
  `fxload`.
- `check-build.sh`: local regression checks for `mele_source_hash` and the
  `sudo` refresh loop (no network, package installation, or `sudo` ticket
  needed).
- `check-updates.py`: offline checks for release selection, job admission,
  persistent progress and archive verification.
- `check-system-actions.py`: offline checks for the PINS swap file, time,
  power action allowlist and Samba credential handling.

Test Wi-Fi client association, AP mode, DHCP and CPU temperature on the
physical machine. With no supported CPU sensor or wireless interface the
corresponding API reports HTTP 503.
