# Verlauf (`history.sqlite`)

SQLite 3 im WAL-Modus. Die App öffnet genau eine Verbindung und schreibt nur aus einem Thread. Zeiten sind
Unix-Sekunden (UTC). Ein Kalendertag (`day`, Text `JJJJ-MM-TT`) ist ein Tag in der **Ortszeit** des PCs.

## Tabellen

```sql
CREATE TABLE samples   (wan INTEGER NOT NULL, ts INTEGER NOT NULL, down REAL NOT NULL, up REAL NOT NULL,
                        latency REAL, seen REAL, src INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (wan, ts)) WITHOUT ROWID;
CREATE TABLE events    (id INTEGER PRIMARY KEY AUTOINCREMENT, wan INTEGER NOT NULL, kind TEXT NOT NULL,
                        start REAL NOT NULL, "end" REAL, detail TEXT NOT NULL DEFAULT "");
CREATE INDEX events_start ON events(start);
CREATE TABLE observed  (day TEXT NOT NULL, wan INTEGER NOT NULL, seconds REAL NOT NULL, PRIMARY KEY (day, wan)) WITHOUT ROWID;
CREATE TABLE volume    (day TEXT NOT NULL, wan INTEGER NOT NULL, down REAL NOT NULL, up REAL NOT NULL,
                        PRIMARY KEY (day, wan)) WITHOUT ROWID;
CREATE TABLE quality   (ts INTEGER PRIMARY KEY, rtt REAL, jitter REAL, loss REAL NOT NULL);
CREATE TABLE consumers (day TEXT NOT NULL, name TEXT NOT NULL, bytes REAL NOT NULL, PRIMARY KEY (day, name)) WITHOUT ROWID;
```

| Tabelle | Inhalt | Aufbewahrung |
|---|---|---|
| `samples` | Mittelwert je Leitung und 10-Sekunden-Block: `down`/`up` in bit/s, `latency` in ms (oder NULL), `seen` = in diesem Block beobachtete Sekunden, `src` = Herkunft (0 eigene Messung, 1 aus dem Verlauf des Routers) | `history_days` (1 bis 365) |
| `events` | Ereignisse, siehe unten | 400 Tage |
| `observed` | beobachtete Sekunden je Tag und Leitung | unbegrenzt |
| `volume` | Byte je Tag und Leitung (Download, Upload) | 400 Tage |
| `quality` | eigener Ping je Minute (`ts` auf volle Minute abgerundet): Laufzeit und Jitter in ms, Verlust in %. Kommt in derselben Minute ein weiterer Wert, ersetzt er den vorigen (`INSERT OR REPLACE`). | `history_days` |
| `consumers` | geschätzte Byte je Tag und Gerätename | 60 Tage |

## Schreiben von Messwerten

Für jede Momentaufnahme (Zeit `t`) und jede Leitung darin:

1. Block = `floor(t / 10) · 10`. Download, Upload und (falls vorhanden) Ping werden je Block gemittelt.
2. War die Leitung schon vorher in dieser Sitzung gesehen (Zeit `t0`) und ist `t − t0` höchstens die
   Lückengrenze, zählt die Spanne `[t0, t]` als beobachtet. Die Lückengrenze ist drei Abfragetakte, mindestens 30 s
   (`max(30, 3 · poll_seconds)`, im Stromsparmodus mit dem vierfachen Takt). Eine längere Lücke (Ruhezustand,
   Abbruch) zählt gar nicht: weder beobachtet noch Volumen. Bis 2.0.10 zählte sie pauschal bis zu 120 s mit der
   Rate danach, was nach Pausen Volumen erfand und bei langem Takt welches verlor.
   Diese Spanne geht in `seen` des Blocks, in `observed` und, mit der aktuellen Rate, in `volume`
   (`rate · Sekunden / 8` Byte). `observed` und `volume` werden an Mitternacht (Ortszeit) auf die Tage aufgeteilt.
3. Die erste Momentaufnahme einer Leitung in einer Sitzung trägt nichts zu `seen`, `observed` und `volume` bei.
4. Ein Block wird geschrieben (`INSERT OR REPLACE`), sobald ein späterer Block beginnt. Spätestens beim Beenden
   geschieht das auch für den letzten Block. `observed`, `volume` und `consumers` werden addiert
   (`ON CONFLICT … DO UPDATE SET x = x + excluded.x`).
5. Antwortet ein Router nicht mehr (`unreachable`), beginnt für alle seine Leitungen eine neue Sitzung im Sinne
   von Schritt 2. Die Ausfallzeit zählt nicht als beobachtet.

Fälle: `history/day`, `history/midnight`.

## Nachtragen aus dem Verlauf des Routers

Mit `router_backfill` holt die App beim Verbinden, danach stündlich (24 h) bzw. alle 6 Stunden (7 Tage) und nach
einer längeren Störung den Verlauf, den die UDM selbst aufhebt (siehe [UniFi](unifi.md)). Je Abschnitt des Routers
(5 Minuten bzw. 1 Stunde, Beginn `t`, Länge `s`):

1. Übersprungen, wenn er älter als `history_days` ist, nicht mindestens 10 Minuten abgeschlossen ist, schon einen
   Block mit `src = 1` hat oder zu mehr als 10 % selbst beobachtet ist (Summe `seen` der Blöcke in `[t, t + s)`).
2. Sonst ein Block mit `src = 1` im letzten freien 10-Sekunden-Block des Abschnitts: `down`/`up` = Mittelwert des
   Routers, `latency` = mittlerer Ping des Routers, `seen` = fehlende Sekunden (`s` minus eigene Beobachtung).
3. Die fehlenden Sekunden gehen anteilig je Kalendertag in `observed` und mit der Rate in `volume`.

Zuerst kommen die 5-Minuten-Werte, danach die Stundenwerte; ein Stundenabschnitt, in dem schon 5-Minuten-Werte
stehen, zählt als beobachtet. Ein erneuter Abruf ändert also nichts. Abschnitte, die der Router als Ausfall markiert
(`wan_downtime`), werden zu Spannen zusammengefasst und als `offline` mit dem Text „laut Verlauf des Routers“
eingetragen, wenn für die Leitung dort noch kein Ausfall steht.

## Ereignisse (`events`)

| `kind` | `wan` | Bedeutung, `detail` |
|---|---|---|
| `offline` | Leitung | Leitung ohne Verbindung, `end` beim Wiederkommen |
| `unreachable` | 0 bzw. `k·100` | Router antwortet nicht, `end` beim Wiederkommen |
| `failover` | neue aktive Leitung | Umschaltung, `start = end`, Text |
| `speedtest` | aktive Leitung | `start = end`, `detail` = JSON-Objekt mit mindestens `down`, `up` (Mbit/s), optional `latency`, `grade` u. a. |
| `alert` | Leitung | ausgelöster Alarm, `"Titel: Text"` |
| `ipchange` | Leitung | neue öffentliche IP, `"alt → neu"` |
| `newdevice` | 0 | neues Gerät im Netz, `"Name IP MAC"` |

Andere Arten **dürfen** dazukommen. Eine Fassung, die eine Art nicht kennt, zeigt sie unverändert an und rechnet
nicht mit ihr.

Beim Öffnen werden Ereignisse ohne Ende abgeschlossen (die App lief während eines Ausfalls nicht weiter):
`end = max(start, letzter Messwert irgendeiner Leitung ab start)`, und an `detail` wird ` (Ende unbekannt)`
angehängt.

## Verfügbarkeit

`availability(wan, since, until)` in Prozent oder „unbekannt“:

- unbekannt, wenn `until ≤ since` oder die Leitung nie beobachtet wurde (weder in `samples` noch in `observed`).
- beobachtet = Summe je Block `max(0, min(seen, min(ts + 10, until) − since))` über die Blöcke
  `floor(since/10)·10 ≤ ts ≤ until`. NULL in `seen` zählt als 10. Liegt `since` vor der Aufbewahrungsgrenze von
  `samples`, wird stattdessen `observed` je Tag genommen und an den Rändern anteilig gekürzt.
- Ausfall = Vereinigung der Spannen von `offline` dieser Leitung und `unreachable` ihres Routers (`wan` abgerundet
  auf Hunderter), jeweils auf das Fenster gekürzt, `unreachable` zusätzlich erst ab dem ersten Messwert der
  Leitung. Offene Ereignisse laufen bis `until`.
- gesamt = beobachtet + Länge der `unreachable`-Spannen. Ist gesamt ≤ 0: unbekannt.
- Ergebnis = `100 · (1 − Ausfall / max(gesamt, Ausfall))`, begrenzt auf 0 bis 100.

## Migration älterer Dateien

Beim Öffnen, in dieser Reihenfolge (Fall `history/migration_2_0_0`):

1. Fehlende Tabellen anlegen.
2. Fehlt `samples.seen`: Spalte anlegen und je Zeile mit `min(ts − ts_vorher, 120)` füllen (vorheriger Block
   derselben Leitung), 0 für den ersten Block.
3. Ist `volume` neu oder leer: einmalig `SUM(down)·10/8` bzw. `SUM(up)·10/8` je Tag (Ortszeit) und Leitung
   aus `samples` übernehmen.
4. Offene Ereignisse abschließen (siehe oben).

Meldet SQLite die Datei als beschädigt („not a database“, „malformed“), wird sie samt `-wal`/`-shm` in einen
Ordner `history.sqlite.broken-…` verschoben, und es beginnt ein neuer Verlauf. Gesperrte oder schreibgeschützte
Dateien gelten nicht als beschädigt und werden nie verschoben.
