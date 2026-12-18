# Sicherheit · Security

## Unterstützte Versionen · Supported versions

Sicherheitskorrekturen gibt es für die jeweils neueste 2.x-Version. Version 1.x wird nicht mehr gepflegt.
Security fixes are provided for the latest 2.x release only. Version 1.x is no longer maintained.

## Lücke melden · Reporting a vulnerability

Bitte **kein öffentliches Issue** anlegen. Melde die Lücke vertraulich über
[GitHub › Security › Report a vulnerability](https://github.com/maxxxxter/udm-wan-speed-monitor/security/advisories/new)
oder per Mail an marc@radler-labs.de.

Please **do not open a public issue**. Report privately via
[GitHub › Security › Report a vulnerability](https://github.com/maxxxxter/udm-wan-speed-monitor/security/advisories/new)
or by email to marc@radler-labs.de.

Hilfreich sind: betroffene Version, Schritte zum Nachstellen, erwartetes und tatsächliches Verhalten.
Du bekommst innerhalb von 7 Tagen eine Antwort. Nach der Korrektur nennen wir dich gern im Release, wenn du willst.

Please include: affected version, steps to reproduce, expected and actual behaviour.
You will get a reply within 7 days. After the fix we are happy to credit you in the release notes.

## Was die App schützt · What the app protects

- Passwörter, API-Schlüssel und das MQTT-Passwort sind mit Windows-DPAPI verschlüsselt und stehen in keinem Export.
- Das Zertifikat der UDM wird beim ersten Verbinden gemerkt und danach bei jeder Verbindung geprüft.
- Die App braucht nur Leserechte (Rolle „Nur Anzeigen“ oder API-Schlüssel).
- Updates werden nur nach Bestätigung installiert und gegen `SHA256SUMS.txt` geprüft.
