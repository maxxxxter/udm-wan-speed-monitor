# Datenschutz · Privacy

**Deutsch**

UDM WAN Speed Monitor hat keine Telemetrie, kein Konto und keine Cloud. Alle Messwerte, Einstellungen und der
Verlauf bleiben auf deinem PC (Datenordner unter Einstellungen › System). Passwort und API-Schlüssel sind mit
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
Übertragen werden dabei keine persönlichen Daten außer deiner IP-Adresse, die jede Verbindung mitbringt.

**English**

UDM WAN Speed Monitor has no telemetry, no account and no cloud. All measurements, settings and history stay
on your PC. Password and API key are encrypted with Windows (DPAPI) for your user and are never exported.

Outgoing connections: your UniFi Dream Machine (always, that is the app's purpose); the ping target (default
`1.1.1.1`, once per second, can be turned off under Settings › Quality and speed test); `api.github.com`/`github.com` for the
update check at start-up, downloads only after you confirm (Settings › System; not in the Store version); the
DNS servers of Cloudflare, Google and Quad9 only when you start the DNS check; webhook, MQTT broker and
Prometheus only when you configure and enable them. No personal data is sent apart from the IP address that
every connection carries.

Kontakt · Contact: Marc Radler, marc@radler-labs.de · https://radler-labs.de/impressum.html
