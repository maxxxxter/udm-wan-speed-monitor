# Test an einer echten UDM

Diese Anleitung prüft die Teile, die sich ohne echte UniFi-Hardware nicht testen lassen. Dauer: etwa 20 Minuten.

## Vorbereitung

1. In UniFi unter **Admins & Users** einen Benutzer mit der Rolle **View Only** anlegen, nur lokal.
2. Alternativ unter **Control Plane › Integrations** einen API-Schlüssel erstellen.
3. Die EXE aus dem Build-Artefakt des Pull Requests herunterladen (GitHub › Actions › letzter Lauf › Artifacts).

## Prüfpunkte

| # | Was | Erwartet |
|---|-----|----------|
| 1 | Erster Start, Host und Zugang eintragen | Zertifikat wird angezeigt und nach Bestätigung gemerkt |
| 2 | Anmeldung mit API-Schlüssel | Werte erscheinen ohne Passwort |
| 3 | Live-Werte | Graph bewegt sich etwa jede Sekunde (Event-Stream). Fällt er aus, alle 2 s (Abfrage) |
| 4 | Alle Leitungen | Jede WAN-Leitung hat eine Spalte mit richtigem Status (aktiv, Reserve) |
| 5 | Großverbraucher | Einen großen Download starten: Gerät erscheint oben, ab 50 % rot mit Blitz |
| 6 | Speedtest aus dem Menü | Ergebnis kommt, Note für Bufferbloat erscheint |
| 7 | Failover (optional) | Kabel der Hauptleitung ziehen: Benachrichtigung „Umschaltung“, Lücke wird gemessen |
| 8 | Speedtest-Bremse (experimentell) | Nur wenn eingeschaltet: Regel erscheint während des Tests in UniFi und ist danach wieder weg |
| 9 | Diagnose-Export | ZIP enthält keine Passwörter und keinen API-Schlüssel |
| 10 | Unverschlüsselter Verkehr | Verkehrserkennung in UniFi an. Am PC eine große Datei über `http://` laden (z. B. einen Linux-Spiegel ohne https). Nach 1 bis 2 Minuten erscheint unten rechts und am Gerät ein offenes Schloss. Die Diagnose-Datei enthält den Abschnitt `stadpi`. Bitte mitschicken: Daran prüfe ich, wie diese UDM HTTP benennt |

## Rückmeldung

Für jeden Punkt reicht „ok“ oder eine kurze Beschreibung mit Bildschirmfoto. Den Diagnose-Export bitte bei Fehlern mitschicken.
