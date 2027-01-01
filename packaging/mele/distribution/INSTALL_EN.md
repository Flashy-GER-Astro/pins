# PINS on Ubuntu Server 24.04 or 26.04 LTS (amd64)

Use standard amd64 on the MeLE Quieter 3Q with Intel N5105. Setup requires systemd, a regular sudo-enabled account and Internet access for Ubuntu packages and the ASTAP D20 catalogue. It installs services, USB rules and network packages. Back up profiles and images first. Keep Ethernet and a local console available.

Follow these steps in Bash on the MeLE for either Ubuntu version. Public downloads require no GitHub account.

## 1. Prepare Ubuntu

```bash
grep PRETTY_NAME /etc/os-release
dpkg --print-architecture
whoami
sudo apt update
sudo apt install -y curl
```

Check for Ubuntu 24.04.x or 26.04.x, `amd64` and a user other than `root`. Use the same account for upgrades. Stop on any error.

## 2. Download the archive and checksums

The block selects the archive for your installed Ubuntu version. For another [release](https://github.com/Flashy-GER-Astro/pins/releases), change `tag`. Run steps 2 through 4 in the same terminal.

```bash
tag=v1.1.0-x64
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

Both services should report `active`. On the local network open `http://<MeLE-LAN-IP>:5000/`, for example `http://192.168.1.50:5000/`.

### Regional settings in the wizard

With `pins-mele-system` 1.0.7 or later, select all four values in step 4. Choose the Wi-Fi country where the device is operating. Stay connected via Ethernet and run the following over SSH or on the console.

```bash
sudo pins-mele region-setup
```

Within three minutes click **Apply changes** and acknowledge any Wi-Fi warning. Check the proposed values in the terminal and type `yes` within 90 seconds to confirm. Repeat the command for each new attempt. The keyboard layout applies to the local console after reboot.

### Wi-Fi and hotspot with pins-mele-system 1.0.8 or later

Stay connected over Ethernet. Check for a managed Wi-Fi adapter with `nmcli device status`. The UI sends passwords in clear text over HTTP. Use an isolated, trusted network. Alternatively join via SSH with `sudo pins-mele wifi "Home SSID"`.

1. In step 5 scan for networks, select a WPA Personal network, enter its password and choose whether to connect automatically.
2. Run `sudo pins-mele wifi-setup` over SSH before connecting. Within three minutes click Connect. Check the operation, adapter and network in the terminal and type `yes` within 15 seconds.
3. In the network panel first save a password (8–63 bytes) for **PINS-MeLE**, optionally selecting a band and channel. Then switch to hotspot mode. **Repeat step 2 with fresh approval for each action.** Switching disconnects Wi-Fi on the same adapter.
4. Manual hotspot mode lasts for the session. **Auto** enables persistent hotspot fallback when neither Ethernet nor Wi-Fi is connected. Disable the timer with `sudo pins-mele fallback-off`.

If networks are missing check the adapter and `nmcli device wifi list`. The UI may use cached results.

## 6. Test automatic startup

When no capture is running, reboot the MeLE. This disconnects SSH.

```bash
sudo reboot
```

Sign in again and repeat step 5. If a service fails, check the logs.

```bash
sudo journalctl -b -u pins -u sysupdate-api -n 100 --no-pager
```

Before field use, test the simulators first, then the camera, mount, focuser and network.
