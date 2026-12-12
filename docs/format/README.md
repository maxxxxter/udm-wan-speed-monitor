# Formatvertrag

Dieser Ordner beschreibt alles, was der UDM WAN Speed Monitor auf die Platte schreibt, aus dem Netz liest oder an
andere Programme weitergibt. Er ist die Grundlage für Version 3.0 in Rust: Eine neue Fassung muss die Dateien einer
installierten 2.x weiterlesen können, und Nutzer dürfen beim Wechsel nichts verlieren. Das gilt für Einstellungen,
Verlauf, eigene Themes und eigene Sprachen. Auch Updates müssen weiterhin angenommen werden.

Die Regeln stehen hier in Worten. Die Testfälle in [`tests/contract`](../../tests/contract) halten sie in Daten
fest. Jede Fassung muss alle Fälle bestehen, die Python-Fassung prüft das in jedem CI-Lauf.

| Datei | Inhalt |
|---|---|
| [einstellungen.md](einstellungen.md) | `config.json`, Export und Import, Router-Kennungen, verschlüsselte Geheimnisse |
| [verlauf.md](verlauf.md) | `history.sqlite`: Tabellen, Schreibregeln, Verfügbarkeit, Migration |
| [themes.md](themes.md) | `.udmtheme`-Dateien und die eingebauten Themes |
| [sprachen.md](sprachen.md) | Sprachdateien `locales/*.json` |
| [updates.md](updates.md) | GitHub-Release, `SHA256SUMS.txt`, Ed25519-Signatur |
| [unifi.md](unifi.md) | Was aus `stat/device` und `stat/health` gelesen wird |
| [schnittstellen.md](schnittstellen.md) | Prometheus, MQTT/Home Assistant, Webhook, Anzeigeformate |

## Wörter

- **muss** und **darf nicht** sind verbindlich. Eine Fassung, die davon abweicht, verliert Daten oder bricht
  Kompatibilität.
- **soll** ist die Empfehlung. Abweichen ist erlaubt, wenn es einen Grund gibt, der hier nachgetragen wird.
- **Leitung** (WAN-Nummer): `n` für WAN n am Hauptrouter, `k·100 + n` für WAN n am weiteren Router mit Kennung k.
  WAN 2 am Router mit Kennung 3 heißt also 302. Die Nummer `0` steht im Verlauf für den Hauptrouter selbst,
  `k·100` für den weiteren Router k (Erreichbarkeit).

## Datenordner

| Fall | Ordner |
|---|---|
| Umgebungsvariable `WANMON_DATA_DIR` gesetzt | genau dieser Ordner |
| Datei `portable.flag` neben der EXE | `Daten\` neben der EXE |
| sonst | `%LOCALAPPDATA%\UDM WAN Speed Monitor\` |

Darin liegen `config.json`, `history.sqlite`, `monitor.log`, `themes\*.udmtheme` und optional `locales\*.json`.
Gibt es noch keine `config.json`, übernimmt die App einmalig eine aus 1.x: zuerst neben dem Programm, dann
`%LOCALAPPDATA%\WesternMGs\UDM WAN Monitor\config.json`. Eine beschädigte Datei wird nie überschrieben,
sondern als `<name>.broken-JJJJMMTT-hhmmss[-n]` daneben gelegt.

## Testfälle

Jeder Fall ist eine JSON-Datei `{"description", "input", "expected"}` in einem Bereichsordner:

| Ordner | Was geprüft wird |
|---|---|
| `settings` | Normalisieren, Exportieren, Importieren der Einstellungen |
| `theme` | eingebaute Themes und das Einlesen eigener Dateien |
| `unifi` | UniFi-Antworten → Messwerte je Leitung |
| `updates` | Release-Auswahl, Prüfsummen, Signaturen (u. a. die echte Signatur von 2.0.7 und RFC 8032) |
| `history` | Abläufe auf einer leeren oder alten Datenbank → Tabelleninhalt und Auswertungen |
| `exporters` | Prometheus-Text, MQTT-Zustand und Discovery |
| `logic` | Anzeigeformate, Bufferbloat-Note, Abrechnungszeitraum, Großverbraucher, Tarif-Check |

Vergleichsregeln: Zahlen gelten als gleich, wenn sie relativ um höchstens 1e-9 oder absolut um höchstens 1e-6
abweichen. `true`/`false` sind keine Zahlen. Objekte müssen genau dieselben Schlüssel haben, Listen dieselbe
Länge und Reihenfolge. Die `history`-Fälle rechnen Kalendertage in UTC, wenn der Fall kein `tz` nennt (z. B. `Europe/Berlin` in `history/dst_berlin`). In der App gilt die Ortszeit des PCs. Fälle mit Zeitzone laufen nur dort, wo sich die Zeitzone im Prozess umstellen lässt (nicht unter Windows).

```
python tools/contract.py            # alle Fälle prüfen
python tools/contract.py --write    # expected aus dem aktuellen Python-Code neu schreiben
```

`--write` nur nach einer bewussten Formatänderung benutzen. Die Änderung gehört dann im selben Pull Request
in diese Beschreibung. Eine Rust-Fassung liest dieselben Dateien und vergleicht nach denselben Regeln.

## Änderungen am Format

- Neue Einstellungen, Theme-Felder oder Tabellenspalten dürfen hinzukommen. Ältere Fassungen ignorieren
  unbekannte Schlüssel beim Lesen und schreiben sie nicht zurück. Ein Fall in `tests/contract` zeigt den neuen Wert.
- Umbenennen oder Bedeutung ändern geht nur mit Migration beim Lesen. Die alte Form bleibt mindestens eine
  Hauptversion lesbar, und ein Fall zeigt die Migration (wie `settings/legacy_1x`, `history/migration_2_0_0`).
- Schlüssel für Update-Signaturen werden nie entfernt, nur ergänzt (siehe [updates.md](updates.md)).
