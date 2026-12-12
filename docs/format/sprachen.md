# Sprachen (`locales/*.json`)

Die Quelltexte der App sind Deutsch. Jede weitere Sprache ist eine UTF-8-JSON-Datei `<code>.json`, mitgeliefert in
`wanmonitor/locales/` oder vom Nutzer im Datenordner unter `locales\`. Gleiche Schlüssel aus dem Datenordner
gewinnen.

```json
{
  "_meta": {"name": "Français", "decimal": ",", "group": " "},
  "Einstellungen": "Paramètres",
  "{n} Geräte": "{n} appareils"
}
```

- `<code>`: nur Buchstaben und `-`, höchstens 5 Zeichen, kleingeschrieben (`fr`, `pt-br`). `de` wird nie
  geladen, Deutsch steht im Code.
- `_meta.name`: Anzeigename. `decimal` und `group` sind je ein Zeichen für Dezimal- und Tausendertrennung.
  Fehlen sie, gilt `.` und `,`. Werte werden zu Text gemacht; `decimal` und `group` werden auf das
  erste Zeichen gekürzt, `name` bleibt vollständig. `"group": ""`
  ist erlaubt und heißt: keine Tausendertrennung. Ein leeres oder fehlendes `decimal` wird zu `.`, ein leerer
  oder fehlender `name` zum Code.
- `_meta` einer späteren Datei (Datenordner) ersetzt das der mitgelieferten ganz, die Einträge werden ergänzt.
- Alle anderen Einträge bilden den deutschen Text exakt auf die Übersetzung ab. Schlüssel, die mit `_` beginnen,
  und Werte, die kein Text sind, werden ignoriert.
- Platzhalter `{name}` müssen in beiden Texten dieselben sein (geprüft in `tests/test_i18n.py`).
- Fehlt eine Übersetzung, gilt die englische, sonst der deutsche Text.
- Eine nicht lesbare Datei wird übersprungen.

Mitgeliefert: en, es, fr, it, ja, ko, nl, pl, pt, zh (traditionelles Chinesisch), dazu Deutsch.

## Zahlen

Zahlen werden mit fester Nachkommazahl und Tausendertrennung formatiert und dann mit den Zeichen der Sprache
dargestellt. Gerundet wird korrekt vom exakten Binärwert aus, bei exakt halben Werten zur geraden Ziffer
(0,125 → „0,12“). Die Regeln für Raten und Datenmengen stehen in [schnittstellen.md](schnittstellen.md#anzeigeformate),
Fälle: `logic/format_*`.
