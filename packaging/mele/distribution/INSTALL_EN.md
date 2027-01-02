# P.I.N.S for Mini-PCs x64 on Ubuntu Server 24.04 or 26.04 LTS (amd64)

Use Ubuntu Server 24.04 or 26.04 LTS (`amd64`) on an Intel or AMD Mini-PC with x86-64-v2 support.

- **Minimum performance target** — Intel Celeron N5105 or equivalent.
- **Recommended** — Intel N100 or faster, or a comparable AMD processor.

Setup requires systemd, a regular sudo-enabled account and Internet access for Ubuntu packages and the ASTAP D20 catalogue. It installs services, USB rules and network packages. Back up profiles and images first. Keep Ethernet and a local console available.

Follow these steps in Bash on the Mini-PC for either Ubuntu version. Public downloads require no GitHub account.

## 1. Prepare Ubuntu

```bash
grep PRETTY_NAME /etc/os-release
dpkg --print-architecture
whoami
sudo apt update
sudo apt install -y curl
```

Check for Ubuntu 24.04.x or 26.04.x, `amd64` and a user other than `root`. Use the same account for upgrades. Stop on any error.

For Beta 1, use INSTALL_EN.md from the release assets. The repository template points to an older version without the new browser features.

## 2. Download the archive and checksums

The block selects the archive for your installed Ubuntu version. For another [release](https://github.com/Flashy-GER-Astro/pins/releases), change `tag`. Run steps 2 through 4 in the same terminal.

```bash
tag=v1.1.2-x64
. /etc/os-release
archive="pins-${tag#v}-ubuntu${VERSION_ID}-amd64.tar.gz"
url="https://github.com/Flashy-GER-Astro/pins/releases/download/$tag"
work=$(mktemp -d "$HOME/pins-install.XXXXXXXX")
(
  set -e
  [[ "$ID" == ubuntu && ( "$VERSION_ID" == 24.04 || "$VERSION_ID" == 26.04 ) ]]
  [[ "$(dpkg --print-architecture)" == amd64 && "$EUID" != 0 ]]
  cd "${work:?}"
  curl -fLO "$url/$archive"
  curl -fLO "$url/SHA256SUMS"
)
```

If you already have both files, skip the download block, change to their directory and run the following instead.

```bash
work="$PWD"
. /etc/os-release
archive=$(find . -maxdepth 1 -name "pins-*-x64-ubuntu${VERSION_ID}-amd64.tar.gz" -printf '%f\n')
```

Keep only one matching archive in this directory.

## 3. Verify the checksum

```bash
check_pins() (
  set -eo pipefail
  cd "${work:?}"
  grep -Fx -- "$(sha256sum "${archive:?}")" SHA256SUMS | sha256sum -c -
)
check_pins
```

Continue only if the archive name appears with `OK`. Otherwise download both files again from the same release.

## 4. Install PINS

```bash
(
  set -e
  check_pins
  cd "${work:?}"
  dest="${archive%.tar.gz}"
  [[ ! -e "$dest" ]]
  tar -xzf "$archive"
  cd "$dest"
  bash install.sh
)
```

Run as a regular user. The installer prompts for sudo when needed. Use a fresh directory for a retry.

The installer checks ten DEB packages including OpenCV and LibXISF and starts PINS as the login user. No compiler or .NET SDK is required. On Ubuntu 26.04 the OpenCV 4.11 build omits the FFmpeg video backend.

## 5. Check services and Touch-N-Stars

```bash
systemctl is-active pins sysupdate-api
hostname -I
```

Both services should report `active`. On the local network open `http://<LAN-IP>:5000/`, for example `http://192.168.1.50:5000/`.

### Region, Wi-Fi and hotspot in the browser

Admin code protection starts off on fresh installations. Upgrades preserve the existing setting. Use **Higher security** early in the setup assistant to choose whether system changes require an admin code. You can change this under **Settings → System → Admin code protection**. The browser shows the code once when you turn protection on. Turning it off requires the current code. Recover it locally with `sudo pins-mele admin-code`. Reload the page after upgrading.

Stay on Ethernet. Use an isolated, trusted network because HTTP transmits the code and Wi-Fi passwords in clear text. With protection on, browser approval lasts up to 15 minutes for this device or until you reload the page.

1. In **Regional settings**, choose the time zone, locale, keyboard and actual Wi-Fi country. Click **Apply changes**. The console keyboard layout applies after reboot.
2. In **Wi-Fi**, optionally choose a WPA Personal network, enter its password, select automatic connection if desired and connect.
3. In **PINS Management** select **Field hotspot**. One AP-capable Wi-Fi adapter managed by NetworkManager is enough. Wi-Fi scanning can stay off. On first use save a **PINS-MeLE** password (8–63 bytes), optionally selecting band and channel. The hotspot then starts. This disconnects the Wi-Fi client on that radio and leaves Ethernet available.
4. Select **Automatic fallback** to switch back. Automatic mode persists across restarts. Wi-Fi may show as disconnected while Ethernet is connected. Without Ethernet or Wi-Fi the fallback hotspot starts. Manual field mode lasts until restart or a mode change.

### Select INDI devices

Select an available driver in the wizard or choose a simulator for testing.
To enable additional drivers, search by manufacturer and enter the admin
code if protection is on. Atik and Starlight Xpress each enable both camera and filter wheel drivers.
Bee Focuser, Bresser EXOS-2 and Celestron AUX are also included offline.
Choose the driver from the refreshed list. Flat panels use the existing INDI
drivers. The list shows available drivers even when no device is connected.

### ASTAP star databases

**Star map** and the plate solver settings show the detected catalogs. D20 is included in a standard installation. Enter the focal length, pixel size and sensor dimensions in the profile for a recommendation. To install a missing or incomplete catalog, select it and enter the admin code if protection is on. The Mini-PC needs internet access and the indicated free space. You can continue to the next step while installation runs.

### Guiding and system controls

The wizard prefers Internal Guider. Add a dither instruction or trigger to your sequence to use dithering. PHD2 is optional and runs separately. Under **PINS → System**, sync the clock from your browser or adjust swap in expert mode. Finish captures and park the mount before restarting or shutting down.

### Update PINS

Choose **Pre-Release** for beta builds. For source installations and older packages without a recorded release tag, install a current matching archive once using steps 2 through 4.

In the wizard or **PINS → Upgrade**, choose **Stable** or **Pre-Release**.
The updater shows the archive matching Ubuntu. Stop active captures and
sequences before starting the update and authorize it with the admin
code if protection is on. The installation log reappears after reconnecting. Choose **Manual**
to install over SSH. For the full log on failure, run
`sudo journalctl -u pins-mele-update.service`.

## 6. Test automatic startup

When no capture is running, reboot the Mini-PC. This disconnects SSH.

```bash
sudo reboot
```

Sign in again and repeat step 5. If a service fails, check the logs.

```bash
sudo journalctl -b -u pins -u sysupdate-api -n 100 --no-pager
```

Before field use, test the simulators first, then the camera, mount, focuser and network.
