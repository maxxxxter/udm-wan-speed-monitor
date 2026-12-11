# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-Neueste%20Version-00c853?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![Test und Build](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml/badge.svg)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)

Desktop-App für Windows, die live zeigt, was über die Internetleitungen deiner UniFi Dream Machine läuft:
Download, Upload und Ping je WAN, welche Leitung gerade aktiv ist, wie viel vom gebuchten Tarif du nutzt
und wann eine Leitung ausgefallen ist. Läuft mit UDM, UDM Pro, UDM SE, UDM Pro Max, UCG und UXG.

![UDM WAN Speed Monitor 2.0, Theme UniFi](assets/screenshot-2.0-unifi.png)

## Neu in 2.0

- **Theme-Editor**: jede Farbe, Schrift, Graph-Stil, Layout, Ecken-Radius und Deckkraft live ändern.
  6 eingebaute Themes (UniFi als Standard, Neon, Graphit, Hell, Hoher Kontrast, Terminal), eigene Themes speichern,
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
- **Englische Oberfläche**, portabler Modus, Diagnose-Export, Einstellungen sichern und übertragen, Update-Hinweis.
- **Demo-Modus** zum Ausprobieren ohne Router: `udm-wan-speed-monitor-2.0.0.exe --demo`

Theme-Editor:

![Theme-Editor](assets/screenshot-2.0-theme-editor.png)

## Einrichtung

1. Auf der UDM unter *Einstellungen → Admins & Benutzer* ein **lokales** Konto anlegen, Rolle **Nur Anzeigen**, ohne 2FA.
2. App starten, unter *Einstellungen → Verbindung* Router-IP (z. B. `192.168.1.1`), Benutzer und Passwort eintragen.
3. Mit **Verbindung testen** prüfen, dann **Speichern**.

Das Passwort wird mit Windows-DPAPI verschlüsselt und ist nur auf deinem PC lesbar. Einstellungen aus Version 1.x
werden automatisch übernommen.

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

Tests: `pip install pytest` und `python -m pytest`. Release-EXE: `build_release.ps1`, MSI: `build_msi.ps1`.
Ein Git-Tag `v2.0.0` baut die EXE in GitHub Actions und legt sie mit Prüfsummen als Release an.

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
Get-FileHash .\udm-wan-speed-monitor-2.0.0.exe -Algorithm SHA256
```

## Lizenz

CC BY 4.0, Maxxter. Weitergabe und Bearbeitung sind erlaubt, wenn der Urheber genannt wird.
