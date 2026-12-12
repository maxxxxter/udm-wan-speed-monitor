# Datenschutz · Privacy

**Deutsch**

UDM WAN Speed Monitor hat keine Telemetrie, kein Konto und keine Cloud. Messwerte, Einstellungen und Verlauf
bleiben auf deinem PC, außer du schaltest selbst eine Weitergabe ein (siehe unten) (Datenordner unter Einstellungen › System). Passwort und API-Schlüssel sind mit
Windows (DPAPI) für deinen Benutzer verschlüsselt und werden nie exportiert.

Verbindungen nach außen:

| Ziel | Wann | Abschalten |
|---|---|---|
| deine UniFi Dream Machine | dauernd, das ist der Zweck der App | – |
| Ping-Ziel (Standard `1.1.1.1`, Cloudflare) | jede Sekunde ein Ping, für Laufzeit, Jitter, Verlust | Einstellungen › Qualität und Speedtest |
| `api.github.com` und `github.com` | Update-Check beim Start, Download nur nach deiner Bestätigung | Einstellungen › System |
| DNS-Server von Cloudflare, Google, Quad9 | nur wenn du den DNS-Check startest | – |
| Webhook, MQTT-Broker, Prometheus | nur wenn du sie einträgst und einschaltest | jeweils in den Einstellungen |

In der Store-Fassung entfällt der Update-Check, Updates kommen über den Microsoft Store.
Ping, Update-Check und DNS-Check übertragen keine persönlichen Daten außer deiner IP-Adresse, die jede Verbindung
mitbringt. Was du selbst einschaltest, bekommt mehr: MQTT überträgt Messwerte sowie Leitungs- und Rechnernamen,
Webhooks senden Meldungen mit WAN-IP und Gerätenamen, Prometheus stellt die Messwerte im Netz bereit. Diese Ziele
wählst und betreibst du selbst.

**English**

UDM WAN Speed Monitor has no telemetry, no account and no cloud. Measurements, settings and history stay on
your PC unless you switch on sharing yourself (see below). Password and API key are encrypted with Windows (DPAPI) for your user and are never exported.

Outgoing connections: your UniFi Dream Machine (always, that is the app's purpose); the ping target (default
`1.1.1.1`, once per second, can be turned off under Settings › Quality and speed test); `api.github.com`/`github.com` for the
update check at start-up, downloads only after you confirm (Settings › System; not in the Store version); the
DNS servers of Cloudflare, Google and Quad9 only when you start the DNS check; webhook, MQTT broker and
Prometheus only when you configure and enable them. Ping, update check and DNS check send no personal data apart
from the IP address every connection carries. What you enable yourself receives more: MQTT sends measurements
plus link and computer names, webhooks send alerts with the WAN IP and device names, Prometheus exposes the
measurements on your network. You choose and run these targets yourself.

Kontakt · Contact: Marc Radler, marc@radler-labs.de · https://radler-labs.de/impressum.html
