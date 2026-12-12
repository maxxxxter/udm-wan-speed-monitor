# Themes (`.udmtheme`)

Ein Theme ist eine UTF-8-JSON-Datei mit der Endung `.udmtheme` im Ordner `themes\` des Datenordners. Beim Lesen
wird ein BOM toleriert. Die App schreibt sie mit Einrückung 2 und `"schema": 1` an erster Stelle.

## Felder

| Feld | Typ | Regel beim Lesen |
|---|---|---|
| `schema` | int | wird geschrieben, beim Lesen ignoriert (heute 1) |
| `name` | text | getrimmt, ohne `\ / : * ? " < > \|`, höchstens 40 Zeichen. Bleibt danach nichts übrig: `Eigenes Theme`. Fehlt der Name oder ist er leer: Name des Fallback-Themes. |
| `author` | text | getrimmt, höchstens 40 Zeichen, sonst leer |
| `dark` | bool | sonst wie Fallback |
| `colors` | Objekt | je Farbschlüssel (unten) nur `#rrggbb`, wird kleingeschrieben. Fehlende oder ungültige Farben kommen vom Fallback. |
| `font` | text | eine von: Segoe UI, Segoe UI Variable Display, Bahnschrift, Consolas, Cascadia Mono, Martian Mono, Arial, Verdana. Sonst Fallback. |
| `number_scale` | Zahl | in 0,6 bis 1,8 gesetzt (5 → 1,8), keine Zahl → 1,0 |
| `graph_style` | text | `area`, `line`, `bars`, sonst Fallback |
| `finish` | text | `flat`, `metal`, sonst `flat` |
| `line_width` | Zahl | in 1 bis 6 gesetzt, keine Zahl → Fallback |
| `grid_lines` | Zahl | in 0 bis 10 gesetzt, abgeschnitten auf ganze Zahl, keine Zahl → 4 |
| `show_axis`, `show_plan_line`, `show_ping`, `show_device_icons`, `show_heat_marks` | bool | sonst `true` |
| `rain` | bool | sonst `false` |
| `layout` | text | `standard`, `compact`, `row`, `numbers`, sonst `standard` |
| `radius` | Zahl | in 0 bis 24 gesetzt, abgeschnitten auf ganze Zahl, keine Zahl → Fallback |
| `opacity` | Zahl | in 0,5 bis 1,0 gesetzt (0,1 → 0,5), keine Zahl → 1,0 |

Zahlen: Werte außerhalb der Grenzen werden auf die nächste Grenze gesetzt, nicht durch den Standard ersetzt. `true`/`false` gelten nicht als Zahl. Unbekannte Felder werden ignoriert und nicht zurückgeschrieben.

Farbschlüssel: `background`, `title_bar`, `card`, `graph_bg`, `grid`, `border`, `text`, `muted`, `down`, `up`,
`ping`, `plan`, `ok`, `warning`, `error`, `accent`.

Fallback ist beim Einlesen einer Datei das Standard-Theme `UniFi`. Von ihm kommen Farben, `dark`, `font`,
`graph_style`, `radius` und `line_width`. Fälle: `theme/user_file`, `theme/minimal`.

## Eingebaute Themes

`UniFi` (Standard), `Silberpfeil`, `Neon`, `Graphit`, `Hell`, `Hoher Kontrast`, `Terminal`, `Hacker`,
`Radler Labs`. Ihre vollständigen Werte stehen in `tests/contract/theme/builtin_*.json`. Eine Fassung **muss** sie
genau so mitliefern, sonst sieht ein gespeichertes `"theme": "Graphit"` nach dem Wechsel anders aus.

`Radler Labs` nutzt die Schrift Martian Mono (SIL OFL 1.1). Sie liegt der App bei und wird nur für die App
geladen, nicht im System installiert.

## Ablage

- Dateiname: der Theme-Name, jedes Zeichen außer Buchstaben, Ziffern, `_`, `-` und Leerzeichen wird zu `_`.
- Heißt ein eigenes Theme wie ein eingebautes, wird es als `<Name> (eigen)` geführt.
- Würden zwei Namen in dieselbe Datei fallen, bekommt das neue Theme `<Name> (2)`, `(3)` … bis Name und Datei
  frei sind.
- Nicht lesbare Dateien werden übersprungen, nicht gelöscht.
