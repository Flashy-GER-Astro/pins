# PI.N.S. (PI 'N' Stars)

[![License: MPL 2.0](https://img.shields.io/badge/License-MPL%202.0-brightgreen.svg)](https://www.mozilla.org/en-US/MPL/2.0/)

This repository contains the source code for **PI.N.S. (PI 'N' Stars)**, a Linux port and fork of the original [N.I.N.A. - Nighttime Imaging 'N' Astronomy](https://github.com/Isbeorn/N.I.N.A.) imaging software.

PI.N.S. aims to bring the powerful features of N.I.N.A. to Linux users.

---

## 🧭 About

**PI.N.S. (PI 'N' Stars)** is a modular astrophotography suite for Linux, designed to simplify and streamline image acquisition. It is based on the N.I.N.A. project, with modifications and improvements for Linux compatibility.

**Project Goal:** Make PI.N.S. run efficiently on a Raspberry Pi, enabling affordable and portable astrophotography setups.

The x64 profile (`PINS_PROFILE=mele`) targets Intel and AMD Mini-PCs running **Ubuntu Server 24.04 and 26.04 LTS (`amd64`)** alongside the Raspberry Pi build (`linux-arm64`). WSL tests cover installation, service restarts and INDI simulator capture on both releases. Physical hardware tests are pending.

The minimum target is an x86-64-v2 processor with Intel Celeron N5105 performance. We recommend an Intel N100 or faster, or a comparable AMD processor.

**[Download Beta 1 (v1.2.0-x64)](https://github.com/Flashy-GER-Astro/pins/releases/tag/v1.2.0-x64)** · [Release notes and known limitations](packaging/mele/BETA_1.md)

This fork is not affiliated with the original N.I.N.A. authors. Please see [N.I.N.A.](https://github.com/Isbeorn/N.I.N.A.) for the official Windows version.

---

## 🛠️ Building & Platform Guides

- Install Beta 1 on a Mini-PC — [English](packaging/mele/distribution/INSTALL_EN.md) · [Deutsch](packaging/mele/distribution/INSTALL_DE.md).

- [BUILD_PINS.md](BUILD_PINS.md) — Automated Ubuntu 24.04 or 26.04 x64 (`amd64`) builds (`build-and-install-pins-x64.sh`) and manual Raspberry Pi (`linux-arm64`) packaging.
- [packaging/mele/README.md](packaging/mele/README.md) — Quick reference for the Mini-PC Ubuntu 24.04 or 26.04 `amd64` profile (build options, drivers/USB, networking, Samba, checks).
- [packaging/mele/fieldtest.md](packaging/mele/fieldtest.md) — Step-by-step Mini-PC installation and hardware test guide ([Deutsche Version](packaging/mele/Feldtest_DE.md)).

---

## ✅ Already Tested Devices

PI.N.S. supports a wide range of astronomy equipment. Here is a list of tested devices:

### 📷 **Cameras**
- QHY (some users report timing issues)
- ToupTek
- ZWO

### 🔍 **Filter Wheels**
- Astroasis
- ToupTek
- ZWO

### 🎯 **Focusers**
- Astroasis
- Gemini (indi\_myfocuserpro2\_focus)
- Nitecrawler
- QHY
- ToupTek
- ZWO

The optional [Predictive Focus plugin](https://github.com/nitr57/pins.PredictiveFocus) learns focus drift from temperature readings and autofocus results. Touch-N-Stars shows its predictions and measured errors.

### 🔄 **Rotators**
- Nitecrawler
- Wanderer

### 🔭 **Mounts**
- 10Micron
- iOptron
- OnStep
- SkyWatcher
- ZWO

### 🌟 **Flat Panels**
- Gemini
- Wanderer

### 🔌 **Switches**
- Svbony

### 🛠️ **Other Accessories**
- ToupTek-a-like
- Wanderer ETA
- ZWO Seestar (Alpaca)

---

## 🤖 AI Assistant Control (MCP)

PINS includes an MCP (Model Context Protocol) server at `http://<pins-host>:4782/mcp`, so AI clients such as Claude Code can read the equipment state, control the devices and build, start and stop sequences. Without a token it is read-only, apart from the stop tools (`stop_all`, `cancel_job`); set `PINS_MCP_TOKEN` to allow hardware control. Setup and configuration: [NINA.Mcp/ARCHITECTURE.md](NINA.Mcp/ARCHITECTURE.md#configuration).

---

## 💬 Community & Support

Questions or need help? Join the [Touch-N-Stars Discord](https://discord.com/invite/4gZJEMWFcN) — the frontend used by PI.N.S. — for support and discussion.

[![](https://dcbadge.limes.pink/api/server/4gZJEMWFcN)](https://discord.com/invite/4gZJEMWFcN)

---

## 🤝 Contributing

Contributions, bug reports, and feature requests are welcome! Please open an issue or pull request on GitHub.

---

## ⚖ License

This project is licensed under the **Mozilla Public License 2.0 (MPL 2.0)**.
See the [`LICENSE.txt`](./LICENSE.txt) file for details.

If you use or modify this code, you must comply with the terms of the MPL. For more information, see the [Mozilla Public License 2.0 FAQ](https://www.mozilla.org/en-US/MPL/2.0/FAQ/).

---

## 💖 Early Supporters

We are grateful to the following companies for their early support of the PI.N.S. project:

[![ToupTek Astro](docs/sponsors/touptekastro.jpg)](https://www.touptekastro.com/)

[**ToupTek Astro**](https://www.touptekastro.com/) is a dedicated brand crafting astrophotography equipment for stargazers. From beginners to pros, ToupTek Astro provides the tools to capture the cosmos.

---

## 🙏 Attribution

PI.N.S. is a fork of [N.I.N.A. - Nighttime Imaging 'N' Astronomy](https://github.com/Isbeorn/N.I.N.A.), copyright (c) Stefan Berg.
All original credits and license terms are retained.
We welcome all kinds of contributions — from small fixes to large feature proposals.

---
