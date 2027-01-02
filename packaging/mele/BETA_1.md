# P.I.N.S for Mini-PCs x64 - Beta 1

This first beta brings setup, equipment selection and system maintenance to Touch-N-Stars on Intel and AMD Mini-PCs.

## System requirements

Use Ubuntu Server 24.04 or 26.04 LTS (`amd64`) on an Intel or AMD Mini-PC with x86-64-v2 support.

- **Minimum performance target** — Intel Celeron N5105 or equivalent.
- **Recommended** — Intel N100 or faster, or a comparable AMD processor.

## What's new

- **Field setup** — Set your region, keyboard, time zone and Wi-Fi country in the browser. Start the field hotspot while Ethernet stays connected, or choose automatic fallback when the wired and wireless connections are unavailable.
- **Equipment** — Select INDI devices or simulators in the wizard. Enable bundled drivers offline, including Atik, Starlight Xpress, Bee Focuser, Bresser EXOS-2 and Celestron AUX. A driver listing alone does not confirm a hardware connection.
- **Plate solving** — Check installed ASTAP catalogs and get a recommendation based on your optics and sensor. Install missing catalogs in the background. Standard setup downloads D20.
- **Guiding** — The wizard prefers Internal Guider and calculates the dither offset in guide camera pixels. Add a dither instruction or trigger to your sequence. PHD2 remains available as a separate application.
- **System controls** — Sync the clock from your browser, manage swap in expert mode, restart or shut down. The wizard keeps location fields editable and provides feedback as settings change.
- **Updates** — Choose Stable or Pre-Release in PINS → Upgrade. The updater selects the matching Ubuntu archive, verifies checksums and restores the progress log after reconnecting.

## Install or upgrade

1. Back up profiles and images. Finish sequences and park the mount. Keep Ethernet and a local console available.
2. Download the archive for your exact Ubuntu release, SHA256SUMS and either INSTALL_EN.md or INSTALL_DE.md from this release. Follow the guide to verify and install the archive with your regular sudo account. Use the same account for upgrades. Internet access is required during setup.
3. Open Touch-N-Stars at `http://<LAN-IP>:5000/`. Reload after upgrading. On installations with a compatible updater and a recorded release tag, you can also select **Pre-Release** to install the beta directly.

**Admin code protection is off by default on fresh installations.** Enable it in the Higher security step or under Settings → System. Save the code when it appears. Upgrades retain the previous setting. Use an isolated, trusted network because HTTP sends credentials in clear text.

## Known limitations and feedback

- On Ubuntu 26.04, OpenCV 4.11 omits the FFmpeg video backend. Plugins that depend on it may be affected.
- Earlier WSL checks covered installation and simulator capture on both Ubuntu versions. Physical USB equipment, wireless transitions, cooling and cold boots still need field testing on the Mini-PC.
- Start with simulators before connecting equipment. When reporting an issue, include the release tag, Ubuntu version, device and driver, steps to reproduce and relevant logs with credentials removed.

- **P.I.N.S plugins** have not yet been tested on x64 Mini-PCs. Many are still optimized for the Raspberry Pi environment and may not work as expected or may fail to load.
- **Touch-N-Stars (TNS) plugins** may also encounter compatibility issues, unexpected behavior or functional limitations on x64 systems.

Plugin compatibility will be evaluated and improved throughout the beta phase. Feedback and detailed bug reports are highly appreciated.
