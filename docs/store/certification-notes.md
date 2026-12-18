# Hinweise für die Zertifizierung (Partner Center › Einreichung › „Notes for certification“)

Den englischen Block unten unverändert in das Feld „Notes for certification“ kopieren (max. 2000 Zeichen).

Partner Center fragt bei der Einreichung zusätzlich separat nach einer Begründung für „runFullTrust“: dort den Absatz „Restricted capability runFullTrust“ allein einfügen.

---

This app shows live WAN statistics of a UniFi Dream Machine router on the local network. Testers will usually not have such a router, so the app includes a built-in demo mode with simulated data.

How to test without a router:
1. Start the app. On first start the Welcome window opens.
2. Click "Try the demo first". A second window starts with simulated lines (download, upload, ping, failover, top devices). Everything in the app can be used there: main window, compact mini window, desktop widget, statistics, settings, themes.
3. The demo runs in a temporary data folder. It writes no settings or history, makes no network connections and enables no autostart. Closing the demo window deletes the folder.

Without demo: the app needs the address of a UniFi router plus a local read-only account or API key. Credentials are stored only locally, encrypted with Windows DPAPI. Before credentials are sent for the first time, the user must confirm the router's TLS certificate fingerprint.

Network access: only the user's own router; a ping target for latency (Windows ping.exe) (default 1.1.1.1, configurable, can be switched off); DNS servers of Cloudflare, Google and Quad9 only when the user starts the DNS check. Webhook, MQTT and Prometheus are off until the user configures them. The Store version contains no self-updater and creates no Run key.

Restricted capability runFullTrust: the app is a classic Win32 desktop program (Python/Tk) in a desktop bridge MSIX that needs the desktop window APIs for its tray icon, always-on-top mini window and desktop widget. It requests no other restricted capabilities.

No account, sign-in, purchase or cloud service is required. Privacy policy: https://radler-labs.de/datenschutz.html
Source code (GPL-3.0): https://github.com/maxxxxter/udm-wan-speed-monitor
