<p align="center"><a href="https://radler-labs.de"><img src="assets/readme-banner.png" alt="UDM WAN Speed Monitor 2.0 · Radler Labs" width="100%"></a></p>

# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-Neueste%20Version-3c88fd?style=for-the-badge&logo=windows&logoColor=white&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![Im Microsoft Store](https://img.shields.io/badge/-Microsoft%20Store-3c88fd?style=for-the-badge&logo=microsoftstore&logoColor=white&labelColor=080f18)](https://apps.microsoft.com/detail/9NK6ZGQM899R)
[![Test und Build](https://img.shields.io/github/actions/workflow/status/maxxxxter/udm-wan-speed-monitor/build.yml?style=for-the-badge&label=Build&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)
[![Lizenz: GPL-3.0](https://img.shields.io/badge/Lizenz-GPL--3.0-3a4c63?style=for-the-badge&labelColor=080f18)](LICENSE)

**Deutsch** · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Português](README.pt.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [繁體中文](README.zh.md) · [Projektseite](https://radler-labs.de)

Desktop-App für Windows, die live zeigt, was über die Internetleitungen deiner UniFi Dream Machine läuft:
Download, Upload und Ping je WAN, welche Leitung gerade aktiv ist, wie viel vom gebuchten Tarif du nutzt
und wann eine Leitung ausgefallen ist. Läuft mit UDM, UDM Pro, UDM SE, UDM Pro Max, UCG und UXG.

![UDM WAN Speed Monitor 2.0, Theme UniFi](assets/screenshot-2.0-unifi.png)

## Download

**[⬇ Neueste Version](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)** · **[Im Microsoft Store](https://apps.microsoft.com/detail/9NK6ZGQM899R)**

- **Installer (MSI)**: installiert nur für deinen Benutzer, ohne Administratorrechte, mit Startmenü-Eintrag und sauberer Deinstallation.
- **Portabel (ZIP)**: entpacken und starten. Einstellungen und Verlauf bleiben im Ordner „Daten“ neben der EXE, ideal für den USB-Stick.
- **Einzelne EXE**: nur das Programm, für Skripte und die eingebaute Update-Funktion.

Die Dateien sind noch nicht signiert. Windows SmartScreen kann deshalb beim ersten Start warnen: „Weitere Informationen“
und dann „Trotzdem ausführen“ klicken. Jede Datei lässt sich mit `SHA256SUMS.txt` prüfen.

## Neu in 2.0

- **Theme-Editor**: jede Farbe, Schrift, Graph-Stil, Layout, Ecken-Radius und Deckkraft live ändern.
  9 eingebaute Themes (UniFi als Standard, Radler Labs im Look von radler-labs.de, Silberpfeil, Neon, Graphit, Hell, Hoher Kontrast, Terminal, Hacker mit abschaltbarem Zeichenregen), eigene Themes speichern,
  als `.udmtheme` importieren und exportieren, Rückgängig mit Strg+Z, Kontrast-Warnung nach WCAG.
  Auf Wunsch folgt das Theme dem hellen oder dunklen Modus von Windows.
- **Beliebig viele WANs**: WAN 1, 2, 3 … werden automatisch erkannt, mit eigenem Namen, Anbieter und Status
  (aktiv, Reserve, offline).
- **Einheiten nach Wahl**: automatisch in kbit/s, Mbit/s, Gbit/s oder in der Schreibweise Mbps/Gbps,
  fest in Mbit/s oder Gbit/s, in MB/s wie im Browser oder binär in MiB/s wie der Windows-Explorer.
- **Tarif-Auslastung**: gebuchte Bandbreite eintragen, dann zeigt jede Leitung „87 % von 1 Gbit/s“ und der Graph eine Tarif-Linie.
- **Ausfall-Erkennung mit Windows-Benachrichtigung**: Leitung offline, wieder online, Umschaltung auf WAN 2,
  UDM nicht erreichbar. Alles landet im Ausfall-Protokoll.
- **Alarme**: Download zu niedrig oder Ping zu hoch für eine einstellbare Zeit, mit Pause zwischen Alarmen.
  Optional zusätzlich per **Webhook** an ntfy, Discord oder Home Assistant.
- **Verlauf über 5 Minuten, 1 Stunde, 24 Stunden, 7 und 30 Tage**, gespeichert lokal in SQLite.
- **Statistik**: Verfügbarkeit pro Monat, Ausfälle mit Dauer, Datenmenge je Tag, Export als CSV.
- **Ping-Verlauf** unter jedem Graphen, Spitze und Durchschnitt für den gewählten Zeitraum.
- **Speedtest** der UDM direkt aus der App starten, Ergebnis landet im Protokoll.
- **Mini-Fenster** zum Anpinnen und **Live-Werte im Infobereich-Symbol**.
- **Sicherer**: Das Zertifikat der UDM wird beim ersten Verbinden gemerkt und danach bei jeder Verbindung geprüft.
  Version 1.x hat die Prüfung komplett abgeschaltet.
- **Oberfläche in 11 Sprachen** (Deutsch, Englisch, Spanisch, Französisch, Italienisch, Niederländisch, Polnisch, Portugiesisch, Japanisch, Koreanisch, Chinesisch), portabler Modus, Diagnose-Export, Einstellungen sichern und übertragen, Update-Hinweis.
- **Anmeldung mit API-Schlüssel** (UniFi Network ab 9) statt Passwort, oder klassisch mit einem Nur-Anzeigen-Konto.
- **Echtzeit** über den Event-Stream der UDM, ohne Dauer-Abfrage. Fällt er aus, fragt die App wie gewohnt ab.
- **Großverbraucher**: Die Zeile füllt sich mit dem Anteil am Verkehr, ab 50 % rot mit Blitz. Flamme neben dem Namen
  bei viel Verkehr (Platz 1 groß, Platz 2 und 3 klein), Gerätesymbole. Das Eckchen unten rechts klappt 3 weitere Geräte auf.
  Symbole lassen sich im Theme abschalten.
- **Verbindungsqualität**: Paketverlust und Jitter laufend gemessen, Alarm bei Verlust.
- **Bufferbloat-Test** mit Note A+ bis F bei jedem Speedtest, dazu ein **Ratgeber** für Smart Queues mit
  Vorher-nachher-Vergleich und eine **Live-Stauwarnung** („Upload voll (NAS Keller), Ping +120 ms“ oder „Engpass beim Anbieter“).
- **Ehrlicher Speedtest**: Laden andere Geräte gerade mit, rechnet die App den fremden Verkehr heraus und zeigt die ganze Leitung.
  Geplante Tests warten auf eine ruhige Leitung. Optional (experimentell): eine UniFi-Regel bremst andere Geräte während des Tests.
- **Tarif-Bericht** als HTML nach den Kriterien der Bundesnetzagentur (ersetzt nicht die offizielle Breitbandmessung).
- **Volumen pro Monat** mit Limit und Warnung bei 80 und 100 %, Abrechnungstag einstellbar.
- **Taskleisten-Anzeige** mit Live-Werten direkt neben der Uhr.
- **Mehrere Router und Ausfall-Router**: Hauptrouter plus bis zu 4 weitere in einem Fenster. Jeder läuft parallel mit
  oder als Ausfall-Router in Bereitschaft, der meldet, wenn er übernimmt. Abschaltbar, ohne ihn zu löschen.
- **Offenes Schloss**: Schickt ein Gerät viel unverschlüsselten Verkehr ins Internet (HTTP, FTP, Telnet, Mail ohne TLS),
  erscheint unten rechts und am Gerät ein kleines Schloss mit Erklärung. Die App sieht keine Inhalte, nur was die
  Verkehrserkennung der UDM meldet.
- **Home Assistant (MQTT mit Auto-Discovery, auf Wunsch per TLS)** und **Prometheus**-Endpunkt für Grafana.
- **Pin-Nadel** in der Titelleiste: Fenster vorne halten oder nach hinten schicken.
- **Theme „Silberpfeil“** in gebürstetem Metall.
- **Verfügbarkeit und Ausfall-Liste**, **Heatmap nach Tageszeit** (wann ist die Leitung langsam?).
- **Wochenbericht** als HTML, **Hinweis bei neuer öffentlicher IP**, **DNS-Check** (Cloudflare, Google, Quad9 im Vergleich).
- **Ergebnis-Karte zum Teilen**: der letzte Speedtest als Bild im Look deines Themes.
- **Stromsparmodus**: im Akkubetrieb oder bei verstecktem Fenster wird seltener gemessen.
- Optional: **Ampel für Videocall und Gaming**, **Warnung bei neuen Geräten**, **Messung der Umschaltzeit** bei Failover.
- **Webhook-Test** per Knopfdruck, mit Antwort des Dienstes direkt daneben.
- **Automatische Updates**: neue Version herunterladen, Prüfsumme kontrollieren, ersetzen. Nur nach deiner Bestätigung.
- **Demo-Modus** zum Ausprobieren ohne Router: `udm-wan-speed-monitor-2.0.10.exe --demo`

Großverbraucher aufgeklappt:

![Mini · simple · standard · full](assets/readme-modes.png)

![Großverbraucher](assets/screenshot-2.0-grossverbraucher.png)

Theme „Radler Labs“, gestaltet wie [radler-labs.de](https://radler-labs.de), mit mitgelieferter Schrift Martian Mono:

![Theme Radler Labs](assets/screenshot-2.0-radler-labs.png)

Theme „Silberpfeil“:

![Theme Silberpfeil](assets/screenshot-2.0-silberpfeil.png)

Theme-Editor:

![Theme-Editor](assets/screenshot-2.0-theme-editor.png)

Bufferbloat-Ratgeber und Heatmap:

![Bufferbloat-Ratgeber](assets/screenshot-2.0-ratgeber.png)
![Heatmap nach Tageszeit](assets/screenshot-2.0-heatmap.png)

Offenes Schloss mit Erklärung:

![Offenes Schloss](assets/screenshot-2.0-schloss.png)

Theme „Hacker“ mit abschaltbarem Zeichenregen:

![Theme Hacker](assets/screenshot-2.0-hacker.png)

## Einrichtung

1. Auf der UDM unter *Einstellungen → Admins & Benutzer* ein **lokales** Konto anlegen, Rolle **Nur Anzeigen**, ohne 2FA.
2. App starten, unter *Einstellungen → Verbindung* Router-IP (z. B. `192.168.1.1`), Benutzer und Passwort eintragen.
   Alternativ in UniFi Network unter *Einstellungen → Control Plane → Integrationen* einen API-Schlüssel erzeugen
   und „API-Schlüssel“ wählen.
3. Mit **Verbindung testen** prüfen, dann **Speichern**.

Passwort und API-Schlüssel werden mit Windows-DPAPI verschlüsselt und ist nur auf deinem PC lesbar. Einstellungen aus Version 1.x
werden automatisch übernommen.

## Datenschutz

- Alle Messwerte bleiben in einer SQLite-Datei auf deinem PC. Kein Konto, keine Cloud, keine Telemetrie.
- Ins Internet gehen nur: der Ping zum eingestellten Ziel und die Update-Prüfung bei GitHub (abschaltbar).
- Webhook, MQTT, Prometheus und DNS-Check laufen nur, wenn du sie selbst einschaltest.
- Diagnose-Export und Einstellungs-Export enthalten nie Passwort, API-Schlüssel oder Webhook-Adresse.
- Zum Router geht die App nur per HTTPS und prüft dessen Zertifikat.

## Übersetzen

Jede Sprache ist eine JSON-Datei in [`wanmonitor/locales/`](wanmonitor/locales/). Schlüssel ist der deutsche Text,
Wert die Übersetzung, Platzhalter wie `{name}` bleiben stehen. Eigene Dateien kannst du in den Datenordner der App
unter `locales/` legen, sie erscheinen dann in der Sprachauswahl. Neue Sprachen gern als Pull Request,
`python -m pytest tests/test_i18n.py` prüft auf Vollständigkeit.

## Themes selbst bauen

Ein Theme ist eine kleine JSON-Datei mit der Endung `.udmtheme`:

```json
{
  "schema": 1,
  "name": "Mein Theme",
  "dark": true,
  "colors": { "background": "#05070c", "card": "#0f1724", "text": "#eff8ff", "down": "#39ff14", "up": "#00e5ff" },
  "graph_style": "area",
  "layout": "standard",
  "radius": 10
}
```

Fehlende Werte werden aus dem Theme UniFi ergänzt. Beim Import werden nur bekannte Schlüssel und gültige Farben
übernommen, eine fremde Datei kann also nichts anrichten. Teile deine Themes gern in den Discussions.

## Aus dem Quellcode starten

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m wanmonitor           # oder: python app.py
python -m wanmonitor --demo    # Beispieldaten ohne Router
```

Tests: `pip install pytest` und `python -m pytest`. Release-EXE: `build_release.ps1`, portables ZIP: `build_portable.ps1`,
MSI: `build_msi.ps1`. Ein Git-Tag `v2.0.10` baut alles in GitHub Actions und legt es mit Prüfsummen als Release an.

## Aufbau

- `unifi_core/`: gemeinsamer UniFi-Kern ohne Oberfläche und ohne Fremdpakete. Anmeldung, Zertifikats-Prüfung,
  WAN-Erkennung, Speedtest. Gedacht zur Mitnutzung im Bruderprojekt.
- `wanmonitor/`: die Windows-App (tkinter). Einstellungen, Verlauf, Alarme, Themes, Fenster.
- `tests/`: Tests mit anonymisierten UDM-Antworten und einem echten HTTPS-Test mit selbstsigniertem Zertifikat.

## Bruderprojekt

[NightmareCatcher](https://github.com/maxxxxter/NightmareCatcher) geht Lags und Rucklern im ganzen Heimnetz auf den Grund:
Agenten auf mehreren PCs, Switches, Access Points und ein Dashboard im Browser. Der Speed-Monitor ist das Fenster,
das immer offen ist; NightmareCatcher ist das Werkzeug für die Ursachensuche.

## Integritätsprüfung

Vergleiche die SHA256-Prüfsumme deiner Datei mit `SHA256SUMS.txt` aus dem Release:

```powershell
Get-FileHash .\udm-wan-speed-monitor-2.0.10.exe -Algorithm SHA256
```

## Lizenz

**GPL-3.0-or-later**, © [Radler Labs](https://radler-labs.de) (Marc Radler). Von der Community, für die Community: Du darfst die App frei nutzen, ändern,
forken und weitergeben. Wer eine eigene Version verteilt, muss deren Quellcode ebenfalls unter der GPL offenlegen
und den Urheber nennen. Versionen bis 1.x wurden unter CC BY 4.0 veröffentlicht und bleiben es.
Die mitgelieferte Schrift Martian Mono steht unter der SIL Open Font License 1.1 (`wanmonitor/fonts/OFL.txt`).

---

<p align="center"><sub><a href="https://radler-labs.de">~/radler-labs</a> · // originals come in blue. copies come in green.</sub></p>

<!-- Looking for green? Hope springs eternal. 💙 -->
