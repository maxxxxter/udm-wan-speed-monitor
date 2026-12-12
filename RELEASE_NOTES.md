# UDM WAN Speed Monitor 2.0.0

Komplett neu aufgebaut. Einstellungen aus 1.x werden übernommen.

- Theme-Editor mit 8 eingebauten Themes (Standard: UniFi, dazu Silberpfeil und Hacker mit abschaltbarem Zeichenregen), eigenen Themes, Import/Export (`.udmtheme`), Rückgängig und Kontrast-Warnung
- Beliebig viele WANs mit Status (aktiv, Reserve, offline), Anbieter und eigenem Namen
- Sieben Einheiten: automatisch (Mbit/s oder Mbps), fest Mbit/s oder Gbit/s, MB/s automatisch oder fest, binär MiB/s
- Tarif-Auslastung in Prozent mit Tarif-Linie im Graphen
- Windows-Benachrichtigung bei Ausfall, Wiederkehr, Umschaltung und wenn die UDM nicht erreichbar ist
- Alarme für zu niedrigen Download und zu hohen Ping, optional per Webhook (ntfy, Discord, Home Assistant)
- Verlauf 5 min, 1 h, 24 h, 7 und 30 Tage (SQLite), Statistik mit Verfügbarkeit, Ausfällen und Datenmenge, CSV-Export
- Ping-Verlauf, Spitze und Durchschnitt je Zeitraum
- Speedtest der UDM aus der App starten
- Mini-Fenster und Live-Werte im Infobereich-Symbol
- Zertifikat der UDM wird gemerkt und geprüft statt die Prüfung abzuschalten
- Oberfläche in 11 Sprachen (DE, EN, ES, FR, IT, NL, PL, PT, JA, KO, ZH), weitere per JSON-Datei; portabler Modus, Diagnose-Export, Einstellungen exportieren/importieren, Update-Hinweis
- Anmeldung per API-Schlüssel, Echtzeit über den Event-Stream, bis zu 4 Router
- Großverbraucher-Liste mit Anteilsbalken, Blitz, Flammen und Gerätesymbolen, aufklappbar über das Eckchen unten rechts
- Paketverlust, Jitter, Bufferbloat-Note, Bufferbloat-Ratgeber und Live-Stauwarnung mit Ursache
- Bereinigter Speedtest (fremder Verkehr wird herausgerechnet), geplante Tests warten auf eine ruhige Leitung, optionale Speedtest-Bremse (experimentell)
- Tarif-Bericht nach BNetzA-Kriterien, Monatsvolumen mit Limit
- Taskleisten-Anzeige, Pin-Nadel, Theme „Silberpfeil“
- MQTT mit Home-Assistant-Discovery und Prometheus-Endpunkt
- Demo-Modus (`--demo`) ohne Router
- Autostart über die Registry statt einer .bat-Datei, kein Konsolenfenster mehr
- Verfügbarkeit und Ausfälle, Tageszeit-Heatmap, IP-Wechsel, DNS-Prüfung, Wochenbericht, Ergebnis-Karte zum Teilen, Stromsparmodus
- Optional (ab Werk aus): Ampel für Videocall und Gaming, Hinweis auf neue Geräte, Messung der Umschaltlücke beim Failover
- Webhook-Test direkt in den Einstellungen, automatisches Update, Datenschutz-Hinweis
- Lizenz ab 2.0: GPL-3.0. Herausgeber: Radler Labs (radler-labs.de), Autor Maxxter
- Gemeinsamer UniFi-Kern `unifi_core` und 72 automatische Tests, Build und Release über GitHub Actions

# 1.0.1

- Fenster friert bei langsamer Abmeldung oder Verbindungsfehlern nicht mehr ein
- Kurze UDM/API-Fehler werden mit begrenztem Backoff wiederholt
