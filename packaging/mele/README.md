# MeLE Quieter 3Q on Ubuntu Server 24.04 amd64

[Deutsche Schritt-für-Schritt-Anleitung und Hardwaretests](Phase-4-DE.md)

Run from a dedicated Linux checkout as the intended login user with sudo access.
The installer replaces its external SDK and plugin checkouts. The generated
packages refer to this user's account and home directory.

```bash
PINS_PROFILE=mele bash build-and-install-pins-x64.sh
```

Open Touch-N-Stars on port 5000. The backend, ninaAPI and system status service
use 4782, 1888 and 8000 respectively. Use a trusted local network. The frontend
uses a shared device token, so the MeLE daemon only exposes read operations.
The Pi update, firmware and repository operations are unavailable. Install new
amd64 packages by rerunning the build. Use SSH or the local console for
`sudo reboot` and `sudo poweroff`. The MeLE installer does not grant passwordless
sudo to the Touch-N-Stars power buttons. An existing Pi daemon conflicts with
this package and will not be removed automatically.

## Network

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

## Images

Enable the read-only SMB share with the actual capture directory under your
home. The command installs Samba if needed, prompts for a Samba password on
first use and adds a dedicated include to smb.conf. Connect to
`\\<host>\PINS-Images` with the installation username and Samba password.
Disabling the share leaves other shares, the Samba account and service intact.

```bash
sudo pins-mele samba-on "$HOME/Documents/N.I.N.A"
sudo pins-mele samba-off
```

Ubuntu supplies `astap-cli`. The installer verifies and extracts the D20
catalogue into `/usr/share/astap/data`. Use `SETUP_ASTAP=false` to skip the
catalogue download or set `MELE_D20_DEB` to a local archive with the same
checksum. Set existing profiles to `/usr/bin/astap_cli` if needed.

## Checks

```bash
bash packaging/mele/check.sh
systemctl status pins sysupdate-api NetworkManager
curl -fsS http://127.0.0.1:8000/health
journalctl -u sysupdate-api -u pins -n 100
```

The offline checks exercise NetworkManager keyfile parsing, fallback decisions
and simulated Intel sensors. Test Wi-Fi client association, AP mode, DHCP and
CPU temperature on the physical machine. With no supported CPU sensor or
wireless interface the corresponding API reports HTTP 503.
