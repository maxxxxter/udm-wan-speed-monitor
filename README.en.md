<p align="center"><a href="https://radler-labs.de"><img src="assets/readme-banner.png" alt="UDM WAN Speed Monitor 2.0 · Radler Labs" width="100%"></a></p>

# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-Latest%20release-3c88fd?style=for-the-badge&logo=windows&logoColor=white&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![Get it from Microsoft Store](https://img.shields.io/badge/-Microsoft%20Store-3c88fd?style=for-the-badge&logo=microsoftstore&logoColor=white&labelColor=080f18)](https://apps.microsoft.com/detail/9NK6ZGQM899R)
[![Build](https://img.shields.io/github/actions/workflow/status/maxxxxter/udm-wan-speed-monitor/build.yml?style=for-the-badge&label=Build&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)
[![GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-3a4c63?style=for-the-badge&labelColor=080f18)](LICENSE)

[Deutsch](README.md) · **English** · [Español](README.es.md) · [Français](README.fr.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Português](README.pt.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [繁體中文](README.zh.md) · [Project page](https://radler-labs.de)

A Windows desktop app that shows live what is going through the internet lines of your UniFi Dream Machine: download, upload and ping per WAN, which line is active, how much of your plan you use, who the top consumers are and when a line went down. Works with UDM, UDM Pro, UDM SE, UDM Pro Max, UCG and UXG. Free, open source, no account, no cloud.

![UDM WAN Speed Monitor 2.0](assets/screenshot-2.0-unifi.png)

## Download

**[⬇ Latest release](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)** · **[Get it from Microsoft Store](https://apps.microsoft.com/detail/9NK6ZGQM899R)**

- **Installer (MSI)**: installs for your user only, no admin rights needed, with Start menu entry and clean uninstall.
- **Portable (ZIP)**: unzip and run. Settings and history stay in the "Daten" folder next to the EXE, ideal for a USB stick.
- **Single EXE**: the program on its own, for scripts and the built-in updater.

The files are not code-signed yet, so Windows SmartScreen may warn on first start: click "More info" and then "Run anyway". Every file can be checked against `SHA256SUMS.txt`.

## Features

- **Live in real time**: download, upload and ping for any number of WANs via the UDM event stream, with polling as fallback. Active, backup and offline status per line.
- **Top consumers**: each row fills with its share of traffic, turns red with a lightning bolt above 50 %, flames for the top 3. The small corner at the bottom right expands three more devices.
- **Honest speedtest**: traffic from other devices during the test is subtracted. Scheduled tests wait for a quiet line. Optional and experimental: a UniFi rule briefly throttles other devices.
- **Bufferbloat, jitter, loss**: grade A+ to F for every test, Smart Queues advisor with before/after comparison and a live congestion warning that names the cause.
- **Outages and alerts**: Windows notifications for outages, failover, a new public IP or a slow line. Optionally via webhook (ntfy, Discord, Home Assistant) with a one-click test.
- **Reports**: plan report following the German regulator's criteria, weekly report, availability in %, heatmap by time of day, monthly volume with limit.
- **Themes**: UniFi (default), metallic Silberpfeil, Neon, Graphite, Light, High contrast, Terminal, Hacker, Radler Labs. Build, import and share your own in the theme editor.
- **Several routers and failover router**: main router plus up to 4 more in one window. Each one runs in parallel or as a standby failover router that reports when it takes over, and can be switched off without deleting it.
- **Open padlock**: a small padlock appears when a device sends a lot of unencrypted traffic (HTTP, FTP, Telnet, plain mail) to the internet. The app never sees content, only what the UDM's traffic identification reports.
- **More**: up to 4 routers, login with API key or view-only account, MQTT with Home Assistant discovery, Prometheus endpoint, pin needle, taskbar display, mini window, DNS check, share card, power saver, automatic updates, 11 languages, portable mode, demo mode (`--demo`).

![Mini · simple · standard · full](assets/readme-modes.png)

![Top consumers expanded](assets/screenshot-2.0-grossverbraucher.png)

![Silberpfeil theme](assets/screenshot-2.0-silberpfeil.png)

![Bufferbloat advisor](assets/screenshot-2.0-ratgeber.png)

![Open padlock with explanation](assets/screenshot-2.0-schloss.png)

![Hacker theme with optional character rain](assets/screenshot-2.0-hacker.png)

## Setup

1. In UniFi Network under *Settings › Control Plane › Integrations* create an **API key**, or under *Admins & Users* create a **local** account with the **View only** role and no 2FA.
2. Start the app and enter the router IP (e.g. `192.168.1.1`) and the key or user and password under *Settings › Connection*.
3. Click **Test connection**, then **Save**.

Password and API key are encrypted with Windows DPAPI and can only be read on your PC. The app changes nothing on your router.

## Privacy

- All measurements stay in a SQLite file on your PC. No account, no cloud, no telemetry.
- Only the ping to your chosen target and the update check on GitHub (can be turned off) go to the internet.
- Webhook, MQTT, Prometheus and DNS check only run if you turn them on.
- Diagnostic and settings exports never contain your password or API key.
- Updates are downloaded only after you confirm and are verified against the release checksums.

## Translations

Each language is one JSON file in [`wanmonitor/locales/`](wanmonitor/locales/). The key is the German source text, the value the translation; keep placeholders such as `{name}`. Drop your own file into the app's data folder under `locales/` and it shows up in the language list. New languages are welcome as pull requests; `python -m pytest tests/test_i18n.py` checks completeness.

## Run from source

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m wanmonitor           # or: python app.py
python -m wanmonitor --demo    # sample data, no router needed
python -m pytest               # run the tests
```

Release EXE: `build_release.ps1`, portable ZIP: `build_portable.ps1`, MSI: `build_msi.ps1`. A git tag `v2.0.10` builds everything in GitHub Actions and publishes it with checksums.

## Verify your download

Compare the SHA256 checksum of your file with `SHA256SUMS.txt` from the release:

```powershell
Get-FileHash .\udm-wan-speed-monitor-2.0.10.exe -Algorithm SHA256
```

## Sibling project

[NightmareCatcher](https://github.com/maxxxxter/NightmareCatcher) digs into lag across your whole home network, with agents on several PCs and a browser dashboard. The Speed Monitor is the window that is always open; NightmareCatcher is the tool for finding the cause.

## License

**GPL-3.0-or-later**, © [Radler Labs](https://radler-labs.de) (Marc Radler). By the community, for the community: use, change, fork and share the app freely. If you distribute your own version, you must publish its source under the GPL as well and credit the author. Versions up to 1.x were released under CC BY 4.0 and stay that way. Not an official Ubiquiti product.

---

<p align="center"><sub><a href="https://radler-labs.de">~/radler-labs</a> · // originals come in blue. copies come in green.</sub></p>

<!-- Looking for green? Hope springs eternal. 💙 -->
