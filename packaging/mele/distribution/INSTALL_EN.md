# PINS for Ubuntu Server 24.04 LTS (amd64)

Use a regular sudo-enabled account on a MeLE Quieter 3Q running systemd. Back up profiles, images and network settings. Setup installs system services, USB rules and network packages. Use Ethernet and keep a local console available.

Download the PINS archive, SHA256SUMS and both INSTALL files from the same GitHub release into an empty directory. Open a terminal there. Ubuntu dependencies and the ASTAP D20 catalogue require Internet access.

```bash
sha256sum -c SHA256SUMS &&
tar -xzf pins-*-x64-ubuntu24.04-amd64.tar.gz &&
cd pins-*-x64-ubuntu24.04-amd64 &&
bash install.sh
```

After verification open `http://<MeLE-IP>:5000/` on the LAN. Use `ip -br -4 addr` to find the address. Test the camera, mount and focuser before observing. For diagnostics run `journalctl -u pins.service -u sysupdate-api.service -n 100`.
