# Updates

Installierte Versionen holen Updates selbst. Dieses Verfahren **muss** jede Fassung einhalten, und jede neue
Fassung **muss** so veröffentlicht werden, dass die schon installierten 2.x sie annehmen.

## Release finden

`GET https://api.github.com/repos/maxxxxter/udm-wan-speed-monitor/releases/latest` mit
`Accept: application/vnd.github+json` und `User-Agent: udm-wan-speed-monitor`.

- Version = `tag_name` ohne führendes `v`. Verglichen werden die ersten bis zu drei Zahlen im Text als Tupel
  (`v3.0.0-beta.2` → `(3, 0, 0)`, `2.1` → `(2, 1)`, ohne Zahl → `(0)`). Fall `updates/parse_version`.
- Nur eine **größere** Version als die laufende ist ein Update.
- Aus `assets` zählen nur Adressen, die mit `https://github.com/`, `https://objects.githubusercontent.com/` oder
  `https://release-assets.githubusercontent.com/` beginnen, und nur diese Namen:
  - `udm-wan-speed-monitor-<version>.exe`: das Programm selbst. Installer, ZIP und Altversionen nie.
  - `SHA256SUMS.txt`
  - `SHA256SUMS.txt.sig`

Fälle `updates/release_newer`, `updates/release_not_newer`.

## Prüfen

1. Fehlt EXE, `SHA256SUMS.txt` oder `SHA256SUMS.txt.sig`, wird das Update trotzdem angezeigt (die Version ist neuer),
   aber das Herunterladen bricht mit einer Meldung ab. Installiert wird nichts.
2. `SHA256SUMS.txt.sig` ist die base64-Darstellung einer Ed25519-Signatur. Leerraum am Anfang und Ende der Datei
   (Leerzeichen, `\r`, `\n`) wird entfernt, Leerraum mitten in der Signatur macht sie ungültig. Es ist eine
   Ed25519-Signatur (RFC 8032, rein, ohne Vorab-Hash) über die **unveränderten Bytes** von `SHA256SUMS.txt`. Unter Windows erzeugt
   hat die Datei Zeilenenden `\r\n`; diese sind Teil der signierten Bytes und dürfen vor dem Prüfen nicht
   umgewandelt werden.
   Gültig ist sie, wenn sie unter mindestens einem vertrauten öffentlichen Schlüssel stimmt.
3. In `SHA256SUMS.txt` je Zeile `<64 Hex-Zeichen> <Name>`, getrennt durch Leerraum, `*` vor dem Namen erlaubt.
   Der Name muss exakt dem EXE-Namen entsprechen (Groß- und Kleinschreibung zählt). Fall `updates/sums_lookup`.
4. Die SHA-256-Summe der geladenen EXE muss gleich sein, sonst wird die Datei gelöscht.

Fälle: `updates/signature_release_2_0_7` (die echte Signatur von 2.0.7), `updates/signature_tampered`,
`updates/rfc8032_*` (Testvektoren aus RFC 8032, Abschnitt 7.1), `updates/signature_crlf_*` und
`updates/signature_inner_space` (mit einem Testschlüssel, Seed 00…1f, nur in diesen Fällen vertraut).

## Vertraute Schlüssel

| Seit | Schlüssel (Ed25519, roh, base64) | Herkunft |
|---|---|---|
| 2.0.4 | `DtL/N2jKXRpGK2EdBVCDqFNwCBPaWM/eTz1T+9JKj9A=` | Radler Labs, privater Teil nur als GitHub-Secret `UPDATE_SIGNING_KEY` und im Tresor |

- Eine neue Fassung **muss** diesen Schlüssel weiter vertrauen.
- Ein Schlüsselwechsel kommt mit einem Release, das noch mit dem alten Schlüssel signiert ist und den neuen in
  seiner Liste ergänzt. Erst ein späteres Release darf mit dem neuen signieren.
- Geht der private Schlüssel verloren, nehmen alle installierten Versionen keine Updates mehr an. Dann hilft nur
  der Weg von Hand über GitHub.

## Austauschen (Windows)

Die laufende EXE kann sich nicht selbst überschreiben. Nach dem Beenden wartet ein kleines Skript, bis der
Prozess weg ist, benennt die alte EXE in `<name>.old` um, setzt die neue an ihre Stelle, startet sie und löscht
`.old`. Klappt das Umbenennen nicht, startet die alte EXE wieder. Store-Installationen (`WindowsApps`) und Ordner
ohne Schreibrecht aktualisieren sich nicht selbst.

Für 3.0 heißt das: Die Rust-EXE muss als `udm-wan-speed-monitor-<version>.exe` im Release liegen, sonst findet
der 2.x-Updater sie nicht. Wechselt der Austauschweg (z. B. MSIX), braucht es vorher ein 2.x-Release, das ihn kennt.
