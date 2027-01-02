# UDM WAN Speed Monitor 2.0.11

Verlässlichere Messwerte und ein Verlauf ohne Lücken. Wer 2.0.4 oder neuer nutzt, bekommt es über die eingebaute Update-Funktion, mit Signaturprüfung; die Store-Fassung aktualisiert sich über den Store.

**Wichtig, wenn dein Windows weder Deutsch noch Englisch ist:** Bisher galt dort jeder Ping als verloren, die App zeigte dauerhaft 100 % Paketverlust. Das ist behoben. Alte Werte im Verlauf bleiben, wie sie sind.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.11.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.11-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.11.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen, `SHA256SUMS.txt.sig`: Signatur der Prüfsummen (Ed25519)
- Auch im [Microsoft Store](https://apps.microsoft.com/detail/9NK6ZGQM899R), dort nach der Prüfung durch Microsoft

**Neu**
- Lückenloser Verlauf: War der PC aus, holt die App die fehlende Zeit von der UDM nach, 24 Stunden in 5-Minuten-Werten und 7 Tage in Stundenwerten. Abschaltbar unter Einstellungen › Verlauf; mit API-Schlüssel nicht verfügbar
- Einstellungsseite „Module“: alle Zusatzfunktionen auf einen Blick, was eine Funktion voraussetzt, wird mit eingeschaltet
- Abzeichen „CGNAT“ oder „Doppel-NAT“ an der Leitung, mit Erklärung per Klick
- Tarifbericht zeigt den reinen Speedtest und den bereinigten Wert nebeneinander. Ohne eingetragenen Tarif gibt er keine Entwarnung mehr

**Verlässlicher**
- Paketverlust: Die App prüft nach jedem verlorenen Ping, ob auch die UDM schweigt. Dann liegt es am WLAN oder Kabel dieses PCs und zählt nicht mehr als Verlust der Leitung
- Der Alarm bei Paketverlust funktioniert jetzt auch im Stromsparmodus
- Webhook-Meldungen, die während eines Ausfalls nicht rausgehen, werden bis zu 24 Stunden lang nachgesendet
- Geplante Speedtests laufen nicht mehr auf der Ersatzleitung und nicht mitten in fremdem Verkehr. Hat ein anderes Gerät gerade getestet, fällt der Termin aus
- Automatischer Wochenbericht: nur abgeschlossene Tage, zwei Berichte schließen lückenlos an
- Geräte mit gleichem Namen werden addiert statt überschrieben; eine Rate von 0 bleibt 0
- Der Haken für die Taskleisten-Anzeige wirkt sofort nach dem Speichern
- Einstellungen: Texte und Felder werden nicht mehr abgeschnitten. Das Feld für das Volumenlimit war im normalen Fenster gar nicht zu sehen
- Verschlüsselte Verbindungen nutzen mindestens TLS 1.2

---

## Version 2.0.10

Neues App-Symbol: ein Tacho im Radler-Labs-Blau, in der Taskleiste, im Startmenü, im Infobereich und im Microsoft Store. Wer 2.0.4 oder neuer nutzt, bekommt es über die eingebaute Update-Funktion, mit Signaturprüfung; die Store-Fassung aktualisiert sich über den Store.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.10.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.10-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.10.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen, `SHA256SUMS.txt.sig`: Signatur der Prüfsummen (Ed25519)
- Auch im [Microsoft Store](https://apps.microsoft.com/detail/9NK6ZGQM899R)

**Neu**
- App-Symbol „Tacho“ in allen Größen von 16 bis 256 Pixeln, dazu neue Kachel- und Store-Bilder

---

## Version 2.0.9

Härtung für den Microsoft Store, nach unabhängiger Prüfung und dem Zertifizierungstest von Microsoft. Diese Fassung kommt auch in den Store. Wer 2.0.4 oder neuer nutzt, bekommt sie über die eingebaute Update-Funktion, mit Signaturprüfung.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.9.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.9-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.9.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen, `SHA256SUMS.txt.sig`: Signatur der Prüfsummen (Ed25519)

**Sicherer**
- Erste Verbindung zu einem Router: Der Fingerabdruck seines Zertifikats wird angezeigt und muss bestätigt werden, bevor Zugangsdaten gesendet werden
- Speedtest-Bremse: schaltet nur noch genau die Regel, die sie selbst eingeschaltet hat (über ihre Kennung, auf demselben Router und derselben Site), und löst sie auch nach einem Absturz beim nächsten Start. Eine Regel, die du selbst eingeschaltet hast, bleibt unangetastet
- Einstellungen importieren: MQTT, Prometheus und Speedtest-Bremse werden nur nach eigener Rückfrage übernommen
- Die App startet nur einmal; ein zweiter Start meldet „läuft bereits“

**Neu**
- „Erst mal die Demo ansehen“ im Willkommen-Fenster: Die Demo läuft abgeschottet mit Beispieldaten, ohne deine Einstellungen, deinen Verlauf oder Netzverbindungen anzufassen
- Sichtbarer Tastaturfokus auf allen Knöpfen; scharfe Darstellung bei hoher Bildschirmskalierung (Per-Monitor V2)
- Fenster, die nach einem Monitorwechsel außerhalb des Bildschirms lägen, kommen an ihren Standardplatz zurück

---

## Version 2.0.8

Das Desktop-Widget lässt sich jetzt frei in der Größe anpassen, und das Hauptfenster kann am Desktop festgepinnt werden. Wer 2.0.4 oder neuer nutzt, bekommt es über die eingebaute Update-Funktion, mit Signaturprüfung.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.8.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.8-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.8.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen, `SHA256SUMS.txt.sig`: Signatur der Prüfsummen (Ed25519)

**Neu**
- Mini-Fenster und Desktop-Widget: Mit der Ecke unten rechts größer oder kleiner ziehen, Zahlen und Kurve wachsen mit. Die Größe wird gemerkt; Doppelklick auf die Ecke oder „Größe zurücksetzen“ im Rechtsklick-Menü stellt sie zurück
- Menü › „Hauptfenster am Desktop festpinnen“: Das ganze Fenster mit allen Infos liegt dann hinter allen anderen Fenstern auf dem Desktop, ohne Taskleisten-Eintrag, frei in der Größe. Noch einmal wählen oder die Pin-Nadel löst es
- Vorbereitet für den Microsoft Store und für die Code-Signatur über die SignPath Foundation (noch nicht aktiv)

---

## Version 2.0.7

Härtung nach einer Prüfung des gesamten Codes: viele Fehler behoben, genauere Statistik, robusterer Betrieb. Keine neuen Funktionen. Wer 2.0.4 oder neuer nutzt, bekommt es über die eingebaute Update-Funktion, mit Signaturprüfung.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.7.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.7-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.7.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen, `SHA256SUMS.txt.sig`: Signatur der Prüfsummen (Ed25519)

**Behoben**
- Ping lieferte auf deutschem Windows keine Werte (Fehler beim Lesen der Ausgabe)
- Sprachwechsel in den Einstellungen konnte abstürzen
- Speedtest-Bremse: Die Drosselregel wird zuverlässiger gelöst. Wird die App beendet, bevor das gelungen ist, versucht sie es beim nächsten Start erneut. Eine Regel, die du selbst eingeschaltet hast, schaltet die App nicht ab
- Statistik: Tagesvolumen kommt aus der Volumentabelle statt aus hochgerechneten Messwerten; überlappende Ausfälle werden nicht mehr doppelt gezählt; ein Ausfall beim Beenden wird bis zur letzten Messung gezählt statt mit 0 Minuten; Verfügbarkeit wird deutlich genauer berechnet, auch bei längeren Abfrage-Intervallen und Routerausfällen; Verkehr über Mitternacht wird beiden Tagen anteilig zugerechnet. Ältere Verlaufsdateien werden beim ersten Start automatisch umgestellt
- Ein Datenbankfehler hält die Aufzeichnung nicht mehr an; nicht abgeschlossene Ausfälle werden später nachgetragen
- Themes mit ähnlichen Namen überschreiben sich nicht mehr gegenseitig
- Sprachdateien werden in der portablen Version richtig gefunden
- Kann die Logdatei nicht geschrieben werden, startet die App trotzdem

**Robuster**
- MQTT: Die Antwort beim Verbindungsaufbau wird vollständig gelesen, bei voller Warteschlange bleiben die neuesten Werte erhalten
- Größenlimits für Antworten vom Router (HTTP und Event-Stream); Beenden schließt auch hängende Verbindungen
- Hintergrundaufgaben greifen nicht mehr direkt auf Fenster zu, sondern über eine Warteschlange
- DNS-Test nutzt die IP des Routers; die Warnung vor neuen Geräten funktioniert auch in kleinen Netzen
- Diagnose-Export schwärzt Zugangsdaten; beschädigte Einstellungen oder Verlaufsdateien werden nach Möglichkeit zur Seite gelegt, statt verloren zu gehen

---

## Version 2.0.6

Neustart nach dem Update repariert, Update-Suche von Hand, Autorname aktualisiert. Wer 2.0.4 oder neuer nutzt, bekommt es über die eingebaute Update-Funktion, mit Signaturprüfung.

Hinweis: Das Update von 2.0.5 auf 2.0.6 läuft noch mit dem alten Neustart. Erscheint danach „Failed to load Python DLL“, mit OK schließen und die App neu starten, sie ist dann schon 2.0.6. Ab 2.0.6 startet die App nach dem Update sauber neu.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.6.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.6-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.6.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen, `SHA256SUMS.txt.sig`: Signatur der Prüfsummen (Ed25519)

**Behoben**
- Nach einem Update startete die neue Version nicht und meldete „Failed to load Python DLL“. Ursache waren geerbte Variablen des alten Programmstarts, sie werden jetzt vor dem Neustart entfernt

**Neu**
- Einstellungen → System: Knopf „Nach Updates suchen“, bei einer neuen Version gleich „Jetzt aktualisieren“. Eine früher übersprungene Version wird dort trotzdem angeboten

**Geändert**
- Als Autor steht jetzt „Marc Radler“ (Über-Fenster, Dateieigenschaften, mitgelieferte Themes, READMEs); als Hersteller in Home Assistant erscheint „Radler Labs“. Installationsordner und Einstellungen bleiben, wo sie sind

---

## Version 2.0.5

Mini-Fenster und Taskleisten-Anzeige passen sich jetzt der Windows-Skalierung an. Wer 2.0.4 nutzt, bekommt es über die eingebaute Update-Funktion, mit Signaturprüfung.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.5.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.5-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.5.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen, `SHA256SUMS.txt.sig`: Signatur der Prüfsummen (Ed25519)

Die Programmdateien sind noch nicht mit einem Windows-Zertifikat signiert. Windows SmartScreen kann beim ersten Start warnen: „Weitere Informationen“ und „Trotzdem ausführen“.

**Behoben**
- Mini-Fenster und Desktop-Widget: Download und Upload überlappen nicht mehr. Die Größe richtet sich nach Schrift, Einheit und Windows-Skalierung statt nach festen Pixeln
- Taskleisten-Anzeige: Die untere Zeile wird nicht mehr abgeschnitten. Ist die Taskleiste zu niedrig, wird die Schrift kleiner

---

## Version 2.0.4

Sicherere Updates, verständlichere Anmeldefehler und das Mini-Fenster als Desktop-Widget. Wer 2.0.x nutzt, bekommt es über die eingebaute Update-Funktion.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.4.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.4-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.4.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen, `SHA256SUMS.txt.sig`: Signatur der Prüfsummen (Ed25519)

Die Programmdateien sind noch nicht mit einem Windows-Zertifikat signiert. Windows SmartScreen kann beim ersten Start warnen: „Weitere Informationen“ und „Trotzdem ausführen“.

**Neu**
- Signierte Updates: Jedes Release enthält eine Ed25519-Signatur der Prüfsummen. Die eingebaute Update-Funktion installiert nur noch Updates mit gültiger Signatur von Radler Labs
- Desktop-Widget: Das Mini-Fenster kann ganz hinten auf dem Desktop liegen, ohne Eintrag in der Taskleiste und ohne sich beim Anklicken nach vorn zu drängen. Einschalten im Menü, im Tray oder per Rechtsklick auf das Mini-Fenster

**Verbessert**
- Klarere Meldungen, wenn die Anmeldung an der UDM scheitert: Hinweis auf Zwei-Faktor-Anmeldung, falschen Port (kein HTTPS, Verbindung abgelehnt) und nicht vertrauenswürdige Zertifikate

---

## Version 2.0.3

Neues Theme im Look von radler-labs.de. Wer 2.0.x nutzt, bekommt es über die eingebaute Update-Funktion.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.3.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.3-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.3.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen

Die Dateien sind noch nicht signiert. Windows SmartScreen kann beim ersten Start warnen: „Weitere Informationen“ und „Trotzdem ausführen“.

**Neu**
- Theme „Radler Labs“: Farben und Schrift wie radler-labs.de, dunkles Blau, ein UniFi-Blau als Akzent, eckig. Die Schrift Martian Mono (SIL Open Font License) reist in der App mit und wird nicht installiert

**Behoben**
- Die eingebaute Update-Funktion tauscht die Programmdatei wieder zuverlässig aus: Sie wartet, bis die App beendet ist, und startet danach die neue Version. Bisher konnte nach dem Update die alte Version weiterlaufen

**Verbessert**
- Ein eigenes Theme, das zufällig so heißt wie ein neues eingebautes, heißt jetzt „… (eigen)“ und behält gespeicherte Änderungen

---

## Version 2.0.2

Pflege-Update zu 2.0.1. Wer 2.0.x nutzt, bekommt es über die eingebaute Update-Funktion.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.2.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.2-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.2.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen

Die Dateien sind noch nicht signiert. Windows SmartScreen kann beim ersten Start warnen: „Weitere Informationen“ und „Trotzdem ausführen“.

**Verbessert**
- Weitere Router haben jetzt eine feste Kennung. Wird ein Router entfernt, behalten die übrigen ihren Verlauf, ihre Leitungsnamen, Tarife und Volumenlimits; ein neu hinzugefügter Router erbt nichts vom entfernten. Bestehende Einstellungen werden ohne Zutun übernommen
- Leitungen entfernter Router erscheinen nicht mehr in Statistik und Wochenbericht
- Deinstallieren entfernt den Autostart-Eintrag auch dann, wenn der Autostart erst nach der Installation eingeschaltet wurde
- Mini-Fenster und Taskleisten-Anzeige zeigen „keine Daten“ auch, wenn sie eingeschaltet werden, während kein Router meldet

---

## Version 2.0.1

Kleines Pflege-Update zu 2.0.0. Wer 2.0.0 nutzt, bekommt es über die eingebaute Update-Funktion.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.1.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.1-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.1.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen

Die Dateien sind noch nicht signiert. Windows SmartScreen kann beim ersten Start warnen: „Weitere Informationen“ und „Trotzdem ausführen“.

**Verbessert**
- Mini-Fenster leert seine Kurve, wenn kein Router mehr meldet
- Tray-Symbol wird bei „keine Daten“ nur einmal neu gezeichnet statt alle 5 Sekunden
- Statistik und Wochenbericht finden Leitungen auch in Verläufen aus älteren Versionen
- Installer und install.ps1 legen das Programm unter festem Namen `udm-wan-speed-monitor.exe` ab, Autostart und Verknüpfungen überstehen so künftige Updates
- Autostart bleibt nach einem Update mit dem Installer erhalten und wird repariert, falls er ins Leere zeigt

---

## Version 2.0.0

Komplett neu aufgebaut. Einstellungen aus 1.x werden übernommen.

**Download**
- `UDM-WAN-Speed-Monitor-2.0.0.msi`: Installer, nur für deinen Benutzer, ohne Administratorrechte
- `udm-wan-speed-monitor-2.0.0-portable.zip`: portabel, Einstellungen im Ordner „Daten“ neben der EXE
- `udm-wan-speed-monitor-2.0.0.exe`: nur das Programm
- `SHA256SUMS.txt`: Prüfsummen

Die Dateien sind noch nicht signiert. Windows SmartScreen kann beim ersten Start warnen: „Weitere Informationen“ und „Trotzdem ausführen“.
English: see [README.en.md](https://github.com/maxxxxter/udm-wan-speed-monitor/blob/main/README.en.md).

**Neu**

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
- Anmeldung per API-Schlüssel, Echtzeit über den Event-Stream
- Hauptrouter plus bis zu 4 weitere, jeder parallel oder als Ausfall-Router mit Meldung bei Übernahme, abschaltbar ohne Löschen
- Offenes Schloss bei viel unverschlüsseltem Verkehr ins Internet (HTTP, FTP, Telnet, Mail ohne TLS)
- Großverbraucher-Liste mit Anteilsbalken, Blitz, Flammen und Gerätesymbolen, aufklappbar über das Eckchen unten rechts
- Paketverlust, Jitter, Bufferbloat-Note, Bufferbloat-Ratgeber und Live-Stauwarnung mit Ursache
- Bereinigter Speedtest (fremder Verkehr wird herausgerechnet), geplante Tests warten auf eine ruhige Leitung, optionale Speedtest-Bremse (experimentell)
- Tarif-Bericht nach BNetzA-Kriterien, Monatsvolumen mit Limit
- Taskleisten-Anzeige, Pin-Nadel, Theme „Silberpfeil“
- MQTT mit Home-Assistant-Discovery (optional per TLS) und Prometheus-Endpunkt
- Demo-Modus (`--demo`) ohne Router
- Autostart über die Registry statt einer .bat-Datei, kein Konsolenfenster mehr
- Verfügbarkeit und Ausfälle, Tageszeit-Heatmap, IP-Wechsel, DNS-Prüfung, Wochenbericht, Ergebnis-Karte zum Teilen, Stromsparmodus
- Optional (ab Werk aus): Ampel für Videocall und Gaming, Hinweis auf neue Geräte, Messung der Umschaltlücke beim Failover
- Webhook-Test direkt in den Einstellungen, automatisches Update, Datenschutz-Hinweis
- Lizenz ab 2.0: GPL-3.0. Herausgeber: Radler Labs (radler-labs.de), Autor Maxxter
- Verbindung zum Router nur per HTTPS mit Zertifikatsprüfung, Umleitungen auf fremde Hosts werden abgelehnt
- Gemeinsamer UniFi-Kern `unifi_core` und 75 automatische Tests, Build und Release über GitHub Actions

# 1.0.1

- Fenster friert bei langsamer Abmeldung oder Verbindungsfehlern nicht mehr ein
- Kurze UDM/API-Fehler werden mit begrenztem Backoff wiederholt
