# PINS on Ubuntu Server 24.04 or 26.04 LTS (amd64)

Use standard amd64 on the MeLE Quieter 3Q with Intel N5105. Setup requires systemd, a regular sudo-enabled account and Internet access for Ubuntu packages and the ASTAP D20 catalogue. It installs services, USB rules and network packages. Back up profiles and images first. Keep Ethernet and a local console available.

## Select the archive

Check `grep PRETTY_NAME /etc/os-release`. Use the archive ending in `ubuntu24.04-amd64.tar.gz` for 24.04.x or `ubuntu26.04-amd64.tar.gz` for 26.04.x. Put the matching archive and its `SHA256SUMS` from the same trusted source in an empty directory. Availability varies by release. GitHub source archives do not include the built packages.

## Verify and install

Run in Bash from the download directory as the intended PINS user. On failure check the release, checksum and extraction directory. Use a fresh directory for a retry.

```bash
(
  set -e
  . /etc/os-release
  [[ "$ID" == ubuntu && ( "$VERSION_ID" == 24.04 || "$VERSION_ID" == 26.04 ) ]]
  [[ "$(dpkg --print-architecture)" == amd64 && "$EUID" != 0 ]]
  shopt -s nullglob
  archives=(pins-*-x64-ubuntu"$VERSION_ID"-amd64.tar.gz)
  [[ ${#archives[@]} == 1 ]]
  archive="${archives[0]}"
  grep -Fqx "$(sha256sum "$archive")" SHA256SUMS
  dest="${archive%.tar.gz}"
  [[ ! -e "$dest" ]]
  tar -xzf "$archive"
  cd "$dest"
  bash install.sh
)
```

The installer checks ten DEB packages including OpenCV and LibXISF and starts PINS as the login user. No compiler or .NET SDK is required. On Ubuntu 26.04 the OpenCV 4.11 build omits the FFmpeg video backend.

## After installation

Check both services with `systemctl is-active pins sysupdate-api`. Find the address with `ip -br -4 addr` and open `http://<MeLE-IP>:5000/` on the LAN. Repeat after reboot. For diagnostics use `sudo journalctl -b -u pins -u sysupdate-api -n 100 --no-pager`.

Test simulators first, then the actual camera, mount, focuser and network on the MeLE. For updates use the same account and an archive for the installed Ubuntu release.
