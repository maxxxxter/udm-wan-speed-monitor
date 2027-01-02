"""Dauerhafter Verlauf und Ereignis-Protokoll in SQLite.

Tabellen
  samples  10-Sekunden-Mittelwerte je WAN (Download, Upload, Ping)
  events   Ausfaelle, Umschaltungen, Alarme und Speedtests mit Beginn und Ende
  observed wie lange die App eine Leitung pro Tag beobachtet hat (Basis fuer Verfuegbarkeit)
  volume   Datenmenge je Tag und WAN (bleibt laenger als die Messwerte, fuer Monats-Limits)
  quality  Minutenwerte des eigenen Pings: Laufzeit, Jitter, Paketverlust
Alle Zugriffe passieren im Tk-Hauptthread; SQLite-Verbindungen werden nicht geteilt.
"""
from __future__ import annotations

import csv
import json
import itertools
import logging
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from unifi_core.model import Snapshot

from .config import ROUTER_OFFSET
from .paths import backup_path

log = logging.getLogger(__name__)

BUCKET = 10
MAX_GAP = 120   # nur fuer die einmalige Nachberechnung von ``seen`` in Verlaeufen vor 2.0.7 (Schema-Migration)
GAP_MIN = 30    # kleinste Grenze fuer eine Luecke zwischen zwei Werten, siehe ``History.max_gap``


def gap_limit(interval: float) -> float:
    """Laengste Spanne zwischen zwei Werten, die noch als beobachtet zaehlt: drei Abfragetakte, mindestens 30 s.
    Ein fester Wert passt nicht: 120 s erfanden nach einer Pause bis zu 15 GB (1 Gbit/s rueckwaerts hochgerechnet),
    und bei langem Takt im Stromsparmodus (bis 240 s) ging laufend Volumen verloren."""
    return max(float(GAP_MIN), 3.0 * float(interval or 0))


@dataclass(slots=True)
class Event:
    id: int
    wan: int
    kind: str           # offline, failover, recovered, unreachable, alert, speedtest
    start: float
    end: float | None
    detail: str

    @property
    def duration(self) -> float | None:
        return None if self.end is None else max(0.0, self.end - self.start)


def _is_corrupt(exc: sqlite3.DatabaseError) -> bool:
    """Nur echte Beschaedigung, nicht 'database is locked', Schreibschutz oder E/A-Fehler (OperationalError)."""
    if isinstance(exc, sqlite3.OperationalError):
        return False
    text = str(exc).lower()
    return 'not a database' in text or 'malformed' in text


def _set_aside(source: Path) -> Path:
    """Datenbank samt -wal/-shm in einen eigenen Backup-Ordner verschieben; bei einem Fehler alles zurueck."""
    folder = backup_path(source)
    folder.mkdir()
    moved: list[tuple[Path, Path]] = []
    try:
        for name in (source.name, source.name + '-wal', source.name + '-shm'):
            item = source.with_name(name)
            if item.exists():
                target = folder / name
                item.rename(target)
                moved.append((target, item))
    except OSError:
        for target, item in reversed(moved):
            target.rename(item)
        folder.rmdir()
        raise
    return folder


def open_history(path: Path | str, days: int = 30) -> History:
    """Oeffnet den Verlauf. Ist die Datenbank nachweislich beschaedigt, wird sie (nicht geloescht, sondern in
    einen Ordner ``.broken-<Zeit>``) beiseitegelegt und ein neuer, leerer Verlauf angelegt."""
    try:
        return History(path, days)
    except sqlite3.DatabaseError as exc:
        if str(path) == ':memory:' or not _is_corrupt(exc):
            raise
        folder = _set_aside(Path(path))
        log.warning('Verlauf beschaedigt (%s), alter Verlauf liegt in %s', exc, folder.name)
        return History(path, days)



def split_at_gaps(points: list, min_gap: float = 25.0) -> list[list]:
    """Teilt eine Zeitreihe (erstes Element je Punkt = Zeit) an Luecken, damit ein Diagramm sie nicht mit einer
    Linie ueberbrueckt, als waere dort gemessen worden. Luecke = mehr als das Dreifache des ueblichen Abstands
    (Median), mindestens ``min_gap`` Sekunden."""
    if len(points) < 3:
        return [list(points)] if points else []
    diffs = sorted(b[0] - a[0] for a, b in itertools.pairwise(points))
    limit = max(min_gap, 3.0 * diffs[len(diffs) // 2])
    parts, current = [], [points[0]]
    for before, point in itertools.pairwise(points):
        if point[0] - before[0] > limit:
            parts.append(current)
            current = []
        current.append(point)
    parts.append(current)
    return parts


class History:
    def __init__(self, path: Path | str, days: int = 30) -> None:
        self.days = days
        self.max_gap = gap_limit(2.0)   # die App setzt das nach dem aktuellen Abfragetakt (auch Stromsparmodus)
        self.db = sqlite3.connect(str(path))
        try:
            self._setup()
        except sqlite3.Error:
            self.db.close()
            raise

    def _setup(self) -> None:
        self.db.execute('PRAGMA journal_mode=WAL')
        had_volume = self.db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'volume'").fetchone()
        self.db.executescript(
            'CREATE TABLE IF NOT EXISTS samples (wan INTEGER NOT NULL, ts INTEGER NOT NULL, down REAL NOT NULL,'
            ' up REAL NOT NULL, latency REAL, PRIMARY KEY (wan, ts)) WITHOUT ROWID;'
            'CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, wan INTEGER NOT NULL,'
            ' kind TEXT NOT NULL, start REAL NOT NULL, "end" REAL, detail TEXT NOT NULL DEFAULT "");'
            'CREATE INDEX IF NOT EXISTS events_start ON events(start);'
            'CREATE TABLE IF NOT EXISTS observed (day TEXT NOT NULL, wan INTEGER NOT NULL, seconds REAL NOT NULL,'
            ' PRIMARY KEY (day, wan)) WITHOUT ROWID;'
            'CREATE TABLE IF NOT EXISTS volume (day TEXT NOT NULL, wan INTEGER NOT NULL, down REAL NOT NULL, up REAL NOT NULL,'
            ' PRIMARY KEY (day, wan)) WITHOUT ROWID;'
            'CREATE TABLE IF NOT EXISTS quality (ts INTEGER PRIMARY KEY, rtt REAL, jitter REAL, loss REAL NOT NULL);'
            'CREATE TABLE IF NOT EXISTS consumers (day TEXT NOT NULL, name TEXT NOT NULL, bytes REAL NOT NULL,'
            ' PRIMARY KEY (day, name)) WITHOUT ROWID;'
        )
        if 'seen' not in {row[1] for row in self.db.execute('PRAGMA table_info(samples)')}:
            # beobachtete Sekunden je Block. Aeltere Verlaeufe: aus dem Abstand zum vorigen Block der Leitung
            # nachtragen (wie add() es tut, Luecken hoechstens MAX_GAP; der erste Block hat keinen Vorgaenger)
            self.db.execute('ALTER TABLE samples ADD COLUMN seen REAL')
            self.db.execute('UPDATE samples SET seen = COALESCE((SELECT MIN(samples.ts - p.ts, ?) FROM samples p'
                            ' WHERE p.wan = samples.wan AND p.ts < samples.ts ORDER BY p.ts DESC LIMIT 1), 0)', (MAX_GAP,))
        if 'src' not in {row[1] for row in self.db.execute('PRAGMA table_info(samples)')}:
            # Herkunft eines Blocks: 0 = eigene Messung, 1 = nachgetragen aus dem Verlauf des Routers
            self.db.execute('ALTER TABLE samples ADD COLUMN src INTEGER NOT NULL DEFAULT 0')
        if not had_volume or self.db.execute('SELECT 1 FROM volume LIMIT 1').fetchone() is None:
            # Verlauf aus einer Version ohne Volumentabelle: einmalig aus den Messwerten nachtragen
            self.db.execute("INSERT INTO volume SELECT date(ts, 'unixepoch', 'localtime'), wan, SUM(down) * ? / 8, SUM(up) * ? / 8"
                            ' FROM samples GROUP BY 1, 2', (BUCKET, BUCKET))
        # Ereignisse ohne Ende (App wurde waehrend eines Ausfalls beendet) abschliessen
        # Ende = letzter Messwert danach (so lange lief die App noch), sonst der Beginn
        self.db.execute('UPDATE events SET "end" = MAX(start, COALESCE((SELECT MAX(ts) FROM samples WHERE ts >= events.start), start)),'
                        ' detail = TRIM(detail || " (Ende unbekannt)") WHERE "end" IS NULL')
        self.db.commit()
        # je (Leitung, 10-s-Block): Summe down, Summe up, Anzahl, Summe Ping, Anzahl Ping, beobachtete Sekunden
        self._acc: dict[tuple[int, int], list[float]] = {}
        self._written: set[tuple[int, int]] = set()   # geschrieben, aber noch nicht committet: bleibt in _acc
        self._current = 0          # Block, in den gerade Messwerte fallen (bleibt bis zu seinem Ende im Puffer)
        # Beobachtungszeit, Volumen und Verbraucher je Tag erst beim Commit schreiben: ein Rollback verliert nichts
        self._observed: dict[tuple[str, int], float] = {}
        self._volume: dict[tuple[str, int], list[float]] = {}
        self._consumers: dict[tuple[str, str], float] = {}
        self._last_seen: dict[int, float] = {}
        self._dirty = 0
        self._pruned = time.monotonic()

    # --- Messwerte ----------------------------------------------------------------------------
    def add(self, snapshot: Snapshot) -> None:
        bucket = int(snapshot.timestamp // BUCKET * BUCKET)
        self._current = max(self._current, bucket)
        for reading in snapshot.readings:
            key = (reading.index, bucket)
            acc = self._acc.setdefault(key, [0.0] * 6)
            if not reading.rates_known:
                # Keine Raten: weder Mittelwert noch Volumen mit einer erfundenen 0 verfaelschen. Die Zeit bis hierher
                # gilt als nicht beobachtet; gezaehlt wird erst wieder ab dem naechsten Wert mit Raten.
                self._last_seen[reading.index] = snapshot.timestamp
                continue
            acc[0] += reading.down_bps
            acc[1] += reading.up_bps
            acc[2] += 1
            if reading.latency_ms is not None:
                acc[3] += reading.latency_ms
                acc[4] += 1
            last = self._last_seen.get(reading.index)
            if last is not None and last < snapshot.timestamp <= last + self.max_gap:
                # Zeit seit dem letzten Wert, mit der aktuellen Rate. Eine laengere Luecke (Ruhezustand, Abbruch,
                # Router weg) zaehlt gar nicht: nicht beobachtet, kein Volumen. Das Nachtragen vom Router kann sie fuellen.
                start = last
                acc[5] += snapshot.timestamp - start
                for day, seconds in _split_by_day(start, snapshot.timestamp):
                    self._observed[(day, reading.index)] = self._observed.get((day, reading.index), 0.0) + seconds
                    volume = self._volume.setdefault((day, reading.index), [0.0, 0.0])
                    volume[0] += reading.down_bps * seconds / 8
                    volume[1] += reading.up_bps * seconds / 8
            self._last_seen[reading.index] = snapshot.timestamp
        with self._guard():
            for key in [k for k in self._acc if k[1] < bucket and k not in self._written]:
                self._write(key)
        self._dirty += 1
        if self._dirty >= 30:
            self.commit()

    @contextmanager
    def _guard(self):
        """Bei einem SQLite-Fehler (z. B. gesperrt) die offene Transaktion verwerfen. Die Messwerte bleiben im
        Puffer und werden beim naechsten Mal erneut geschrieben, statt verloren zu gehen."""
        try:
            yield
        except sqlite3.Error:
            self.db.rollback()
            self._written.clear()
            raise

    def _write(self, key: tuple[int, int]) -> None:
        down, up, count, lat, lat_count, seen = self._acc[key]
        if count:
            self.db.execute('INSERT OR REPLACE INTO samples (wan, ts, down, up, latency, seen) VALUES (?, ?, ?, ?, ?, ?)',
                            (key[0], key[1], down / count, up / count, lat / lat_count if lat_count else None, seen))
        self._written.add(key)

    def commit(self) -> None:
        with self._guard():
            self.db.executemany('INSERT INTO observed VALUES (?, ?, ?) ON CONFLICT(day, wan) DO UPDATE SET seconds = seconds + excluded.seconds',
                                [(day, wan, seconds) for (day, wan), seconds in self._observed.items()])
            self.db.executemany('INSERT INTO volume VALUES (?, ?, ?, ?) ON CONFLICT(day, wan) DO UPDATE SET '
                                'down = down + excluded.down, up = up + excluded.up',
                                [(day, wan, d, u) for (day, wan), (d, u) in self._volume.items()])
            self.db.executemany('INSERT INTO consumers VALUES (?, ?, ?) ON CONFLICT(day, name) DO UPDATE SET bytes = bytes + excluded.bytes',
                                [(day, name, value) for (day, name), value in self._consumers.items()])
            self.db.commit()
        self._observed.clear()
        self._volume.clear()
        self._consumers.clear()
        for key in self._written:   # erst jetzt sicher gespeichert
            if key[1] < self._current:   # der laufende Block sammelt weiter, sonst ersetzt ein Teilmittel das ganze
                self._acc.pop(key, None)
        self._written.clear()
        self._dirty = 0
        if time.monotonic() - self._pruned > 6 * 3600:   # alte Daten auch bei Dauerbetrieb entfernen
            self._pruned = time.monotonic()
            self.prune()

    def flush(self) -> None:
        with self._guard():
            for key in [k for k in self._acc if k not in self._written]:
                self._write(key)
        self.commit()

    def prune(self) -> None:
        self._pruned = time.monotonic()
        limit = time.time() - self.days * 86400
        self.db.execute('DELETE FROM samples WHERE ts < ?', (limit,))
        self.db.execute('DELETE FROM events WHERE start < ?', (time.time() - 400 * 86400,))
        self.db.execute('DELETE FROM quality WHERE ts < ?', (limit,))
        self.db.execute('DELETE FROM volume WHERE day < ?', ((date.today() - timedelta(days=400)).isoformat(),))
        self.db.execute('DELETE FROM consumers WHERE day < ?', ((date.today() - timedelta(days=60)).isoformat(),))
        self.commit()

    def wan_indexes(self) -> list[int]:
        """Alle Leitungen, zu denen Messwerte oder Volumen gespeichert sind."""
        now = time.monotonic()
        cached = getattr(self, '_wan_cache', None)
        if cached and now - cached[0] < 300:
            return cached[1]
        # Ergebnis wird 5 Minuten gecacht, deshalb ist der Blick in samples (auch alte Verlaeufe) unkritisch
        rows = self.db.execute('SELECT wan FROM volume UNION SELECT wan FROM samples').fetchall()
        result = sorted({int(r[0]) for r in rows})
        self._wan_cache = (now, result)
        return result

    def series(self, wan: int, since: float, step: float) -> list[tuple[float, float, float, float | None]]:
        """Mittelwerte ab ``since`` in Schritten von ``step`` Sekunden: (Zeit, Download, Upload, Ping)."""
        step = max(BUCKET, int(step))
        rows = self.db.execute(
            'SELECT (ts / ?) * ? AS t, AVG(down), AVG(up), AVG(latency) FROM samples WHERE wan = ? AND ts >= ? GROUP BY t ORDER BY t',
            (step, step, wan, int(since))).fetchall()
        return [(float(t), d, u, lat) for t, d, u, lat in rows]

    def peaks(self, wan: int, since: float) -> tuple[float, float, float, float]:
        row = self.db.execute('SELECT MAX(down), AVG(down), MAX(up), AVG(up) FROM samples WHERE wan = ? AND ts >= ?',
                              (wan, int(since))).fetchone()
        return tuple(v or 0.0 for v in row)  # type: ignore[return-value]

    def daily_volume(self, wan: int, days: int, today: date | None = None) -> list[tuple[str, float, float]]:
        """Datenmenge in Byte je Tag: (Tag, Download, Upload) fuer `today` und die Tage davor. Aus der Volumentabelle,
        damit sie zum Tarif-Zaehler passt und nicht mit dem kuerzeren Messwert-Verlauf endet."""
        self._sync()
        first = ((today or date.today()) - timedelta(days=days - 1))
        totals: dict[str, list[float]] = {(first + timedelta(days=i)).isoformat(): [0.0, 0.0] for i in range(days)}
        rows = self.db.execute('SELECT day, down, up FROM volume WHERE wan = ? AND day >= ?', (wan, first.isoformat())).fetchall()
        for day, down, up in rows:
            if day in totals:
                totals[day] = [float(down), float(up)]
        return [(day, v[0], v[1]) for day, v in totals.items()]

    def period_volume(self, wan: int, billing_day: int = 1, today: date | None = None) -> tuple[float, date]:
        """Datenmenge (Byte, beide Richtungen) seit Beginn des Abrechnungszeitraums und dessen Startdatum."""
        self._sync()
        start = period_start(billing_day, today or date.today())
        row = self.db.execute('SELECT SUM(down + up) FROM volume WHERE wan = ? AND day >= ?', (wan, start.isoformat())).fetchone()
        return float(row[0] or 0.0), start

    # --- Nachtragen aus dem Verlauf des Routers -----------------------------------------------------
    def fill_from_router(self, wan: int, points, step: float, now: float | None = None) -> float:
        """Fuellt Abschnitte ohne eigene Messung mit den Mittelwerten des Routers (``backfill.RouterPoint``).

        Nur Abschnitte, die zu hoechstens 10 % selbst beobachtet sind und noch keinen Router-Wert haben; so zaehlt
        nichts doppelt und ein erneuter Abruf aendert nichts. Der Wert steht im letzten freien 10-s-Block des
        Abschnitts und traegt die fehlende Zeit in ``seen`` (wie eigene Bloecke: die Zeit davor). Beobachtung und
        Volumen bekommen die fehlende Zeit dazu. Gibt die nachgetragenen Sekunden zurueck."""
        now = time.time() if now is None else now
        step = int(step)
        oldest = now - self.days * 86400
        filled = 0.0
        self._sync()
        with self._guard():
            for point in points:
                start = int(point.ts)
                end = start + step
                if step < BUCKET or start < oldest or end > now - 600:   # zu alt oder noch nicht abgeschlossen
                    continue
                if any(k[0] == wan and start <= k[1] < end for k in self._acc):
                    continue
                covered, router = self.db.execute(
                    f'SELECT COALESCE(SUM(MIN(COALESCE(seen, {BUCKET}), {BUCKET} * 12)), 0), COALESCE(MAX(src), 0)'  # noqa: S608
                    ' FROM samples WHERE wan = ? AND ts >= ? AND ts < ?', (wan, start, end)).fetchone()
                if router or covered > step * 0.1:
                    continue
                missing = step - float(covered)
                taken = {r[0] for r in self.db.execute('SELECT ts FROM samples WHERE wan = ? AND ts >= ? AND ts < ?',
                                                       (wan, start, end))}
                slot = next((t for t in range(end // BUCKET * BUCKET - BUCKET, start - 1, -BUCKET) if t not in taken), None)
                if slot is None:
                    continue
                self.db.execute('INSERT INTO samples (wan, ts, down, up, latency, seen, src) VALUES (?, ?, ?, ?, ?, ?, 1)',
                                (wan, slot, point.down_bps, point.up_bps, point.latency_ms, missing))
                share = missing / step
                for day, part in _split_by_day(start, end):
                    seconds = part * share
                    self._observed[(day, wan)] = self._observed.get((day, wan), 0.0) + seconds
                    volume = self._volume.setdefault((day, wan), [0.0, 0.0])
                    volume[0] += point.down_bps * seconds / 8
                    volume[1] += point.up_bps * seconds / 8
                filled += missing
        self.commit()
        self._wan_cache = None
        return filled

    def add_router_outages(self, wan: int, spans: list[tuple[float, float]], detail: str) -> int:
        """Ausfaelle, die der Router gemeldet hat, als ``offline`` eintragen, wenn dort noch kein Ausfall steht."""
        added = 0
        for start, end in spans:
            known = self.db.execute('SELECT 1 FROM events WHERE wan = ? AND kind = \'offline\' AND start < ? AND COALESCE("end", ?) > ?',
                                    (wan, end, end, start)).fetchone()
            if known:
                continue
            self.db.execute('INSERT INTO events (wan, kind, start, "end", detail) VALUES (?, \'offline\', ?, ?, ?)',
                            (wan, start, end, detail))
            added += 1
        if added:
            self.commit()
        return added

    def router_share(self, wan: int, since: float) -> float:
        """Anteil der beobachteten Zeit ab ``since``, die aus dem Verlauf des Routers stammt (0 bis 1)."""
        row = self.db.execute(f'SELECT SUM(CASE WHEN src = 1 THEN COALESCE(seen, 0) ELSE 0 END), SUM(COALESCE(seen, {BUCKET}))'  # noqa: S608
                              ' FROM samples WHERE wan = ? AND ts >= ?', (wan, int(since))).fetchone()
        return float(row[0] or 0.0) / float(row[1]) if row and row[1] else 0.0

    # --- Leitungsqualitaet ----------------------------------------------------------------------
    def add_quality(self, ts: float, rtt: float | None, jitter: float | None, loss: float) -> None:
        self.db.execute('INSERT OR REPLACE INTO quality VALUES (?, ?, ?, ?)', (int(ts // 60 * 60), rtt, jitter, loss))
        self.commit()

    def quality_series(self, since: float, until: float | None = None) -> list[tuple[float, float | None, float | None, float]]:
        """Minutenwerte der Leitungsqualitaet in [since, until)."""
        end = float('inf') if until is None else until
        return [tuple(r) for r in self.db.execute('SELECT ts, rtt, jitter, loss FROM quality WHERE ts >= ? AND ts < ? ORDER BY ts',
                                                  (int(since), end))]

    def add_consumers(self, ts: float, amounts: dict[str, float]) -> None:
        """Geschaetzte Bytes je Geraet aufaddieren (aus den Raten der Grossverbraucher-Liste)."""
        day = datetime.fromtimestamp(ts).date().isoformat()
        for name, value in amounts.items():
            if value > 0:
                self._consumers[(day, name)] = self._consumers.get((day, name), 0.0) + value

    def top_consumers(self, since: float, limit: int = 5, until: float | None = None) -> list[tuple[str, float]]:
        """Groesste Verbraucher der Kalendertage von `since` bis zum Tag vor `until` (exklusiv, z. B. 0 Uhr)."""
        self.commit()
        day = datetime.fromtimestamp(since).date().isoformat()
        last = '9999-12-31' if until is None else datetime.fromtimestamp(until - 1).date().isoformat()
        return [tuple(r) for r in self.db.execute('SELECT name, SUM(bytes) AS b FROM consumers WHERE day >= ? AND day <= ? '
                                                  'GROUP BY name ORDER BY b DESC LIMIT ?', (day, last, limit))]

    def set_detail(self, event_id: int, detail: str) -> None:
        self.db.execute('UPDATE events SET detail = ? WHERE id = ?', (detail, event_id))
        self.commit()

    def speedtests(self, since: float, until: float | None = None) -> list[dict]:
        """Alle gespeicherten Speedtests als Dicts mit time, wan, down, up, latency (Mbit/s, ms) und optional grade."""
        result = []
        for event in self.events(since, until):
            if event.kind != 'speedtest':
                continue
            try:
                data = json.loads(event.detail)
            except ValueError:
                continue
            if isinstance(data, dict) and data.get('down') is not None:
                result.append({'time': event.start, 'wan': event.wan, **data})
        return sorted(result, key=lambda r: r['time'])

    # --- Ereignisse ---------------------------------------------------------------------------
    def open_event(self, wan: int, kind: str, start: float, detail: str = '', end: float | None = None) -> int:
        cursor = self.db.execute('INSERT INTO events (wan, kind, start, "end", detail) VALUES (?, ?, ?, ?, ?)',
                                 (wan, kind, start, end, detail))
        self.commit()
        return int(cursor.lastrowid)

    def break_continuity(self, router_key: int) -> None:
        """Der Router antwortet nicht mehr: die Zeit bis zum naechsten Wert seiner Leitungen gilt nicht als
        beobachtet (sie zaehlt als Ausfall, nicht zusaetzlich als Beobachtung)."""
        for wan in [w for w in self._last_seen if w // ROUTER_OFFSET * ROUTER_OFFSET == router_key]:
            del self._last_seen[wan]

    def close_event(self, event_id: int, end: float) -> None:
        self.db.execute('UPDATE events SET "end" = ? WHERE id = ?', (end, event_id))
        self.commit()

    def events(self, since: float, until: float | None = None) -> list[Event]:
        until = time.time() if until is None else until
        rows = self.db.execute('SELECT id, wan, kind, start, "end", detail FROM events WHERE start <= ? AND COALESCE("end", ?) >= ?'
                               ' ORDER BY start DESC', (until, until, since)).fetchall()
        return [Event(*row) for row in rows]

    def availability(self, wan: int, since: float, until: float | None = None) -> float | None:
        """Anteil der beobachteten Zeit ohne Ausfall, in Prozent. None, wenn im Zeitraum weder beobachtet wurde noch
        ein Routerausfall der (schon bekannten) Leitung lag; ein Fenster ganz im Ausfall ergibt 0 %."""
        until = time.time() if until is None else until
        if until <= since:
            return None
        self._sync()
        observed = self._observed_between(wan, since, until)
        # Zeit, in der der Router nicht antwortete, fehlt in "observed". Sie zaehlt nur, soweit die Leitung in
        # diesem Zeitraum ueberhaupt beobachtet wurde (davor und danach), sonst gehoert sie nicht zu ihr.
        first = self.db.execute('SELECT MIN(ts) FROM samples WHERE wan = ?', (wan,)).fetchone()[0]
        if first is None and self.db.execute('SELECT 1 FROM observed WHERE wan = ? LIMIT 1', (wan,)).fetchone() is None:
            return None                             # Leitung nie beobachtet: auch Routerausfaelle gehoeren nicht zu ihr
        router_key = wan // ROUTER_OFFSET * ROUTER_OFFSET   # Erreichbarkeit des Routers dieser Leitung
        down: list[tuple[float, float]] = []
        unreachable: list[tuple[float, float]] = []
        for event in self.events(since, until):
            end = event.end if event.end is not None else until
            if event.kind == 'offline' and event.wan == wan:
                span = (max(event.start, since), min(end, until))
                if span[1] > span[0]:
                    down.append(span)
            elif event.kind == 'unreachable' and event.wan == router_key:
                # vor der ersten Beobachtung der Leitung gehoerte der Ausfall nicht zu ihr. Waehrend des Ausfalls
                # gibt es naturgemaess keine Messwerte, deshalb kein Abschneiden am letzten Wert.
                span = (max(event.start, since, first if first is not None else since), min(end, until))
                if span[1] > span[0]:
                    down.append(span)
                    unreachable.append(span)
        lost = _union_length(down)                  # ueberlappende Ereignisse nur einmal zaehlen
        total = observed + _union_length(unreachable)
        if total <= 0:
            return None                             # weder beobachtet noch ein bekannter Ausfall im Zeitraum
        return max(0.0, min(100.0, 100.0 * (1 - lost / max(total, lost))))

    def _observed_between(self, wan: int, since: float, until: float) -> float:
        """Beobachtete Sekunden im Zeitraum. Innerhalb der Aufbewahrungszeit der Messwerte genau aus ihnen
        (je Block die tatsaechlich beobachteten Sekunden), fuer aeltere Zeitraeume aus der Tagestabelle."""
        kept_from = time.time() - self.days * 86400
        if since >= kept_from:
            # ein Block traegt die Zeit seit dem vorigen Wert: Bloecke bis einschliesslich ''until'' zaehlen
            # Beobachtung eines Blocks endet spaetestens am Blockende bzw. an ''until''; was davon vor ''since''
            # liegt, zaehlt nicht
            row = self.db.execute(f'SELECT SUM(MAX(0, MIN(COALESCE(seen, {BUCKET}), MIN(ts + {BUCKET}, ?) - ?))) FROM samples'  # noqa: S608
                                  ' WHERE wan = ? AND ts >= ? AND ts <= ?',
                                  (until, since, wan, int(since // BUCKET * BUCKET), until)).fetchone()
            return float(row[0] or 0.0)
        # aeltere Zeitraeume: nur ganze Tage sind bekannt; angeschnittene Raender anteilig
        rows = self.db.execute('SELECT day, seconds FROM observed WHERE wan = ? AND day BETWEEN ? AND ?',
                               (wan, date.fromtimestamp(since).isoformat(), date.fromtimestamp(until).isoformat())).fetchall()
        total = 0.0
        for day, seconds in rows:
            start = datetime.combine(date.fromisoformat(day), datetime.min.time()).timestamp()
            end = datetime.combine(date.fromisoformat(day) + timedelta(days=1), datetime.min.time()).timestamp()
            share = (min(end, until) - max(start, since)) / (end - start)
            total += float(seconds) * max(0.0, min(1.0, share))
        return total

    def _sync(self) -> None:
        """Gepufferte Tageswerte vor einer Auswertung schreiben. Ist die Datenbank gerade gesperrt, zaehlt der
        letzte gespeicherte Stand; der Puffer bleibt erhalten."""
        try:
            self.commit()
        except sqlite3.Error as exc:
            log.info('Verlauf gerade nicht schreibbar: %s', exc)

    # --- Export -------------------------------------------------------------------------------
    def export_samples_csv(self, target: Path) -> int:
        rows = self.db.execute('SELECT wan, ts, down, up, latency FROM samples ORDER BY ts, wan').fetchall()
        with open(target, 'w', newline='', encoding='utf-8-sig') as handle:
            writer = csv.writer(handle, delimiter=';')
            writer.writerow(['Zeit', 'WAN', 'Download Mbit/s', 'Upload Mbit/s', 'Ping ms'])
            for wan, ts, down, up, latency in rows:
                writer.writerow([datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S'), wan,
                                 f'{down / 1e6:.3f}'.replace('.', ','), f'{up / 1e6:.3f}'.replace('.', ','),
                                 '' if latency is None else f'{latency:.1f}'.replace('.', ',')])
        return len(rows)

    def export_events_csv(self, target: Path) -> int:
        events = self.events(0)
        with open(target, 'w', newline='', encoding='utf-8-sig') as handle:
            writer = csv.writer(handle, delimiter=';')
            writer.writerow(['Beginn', 'Ende', 'Dauer s', 'WAN', 'Art', 'Details'])
            for event in reversed(events):
                fmt = lambda t: '' if t is None else datetime.fromtimestamp(t).strftime('%Y-%m-%d %H:%M:%S')  # noqa: E731
                writer.writerow([fmt(event.start), fmt(event.end), '' if event.duration is None else round(event.duration),
                                 event.wan, event.kind, event.detail])
        return len(events)

    def close(self) -> None:
        try:
            self.flush()
            self.db.close()
        except sqlite3.Error:
            pass


def _split_by_day(start: float, end: float) -> list[tuple[str, float]]:
    """Zeitspanne auf Kalendertage (Ortszeit) aufteilen: [(Tag, Sekunden), ...]."""
    parts = []
    while start < end:
        day = date.fromtimestamp(start)
        midnight = datetime.combine(day + timedelta(days=1), datetime.min.time()).timestamp()
        stop = min(end, midnight)
        parts.append((day.isoformat(), stop - start))
        start = stop
    return parts


def _union_length(spans: list[tuple[float, float]]) -> float:
    total, current_end = 0.0, float('-inf')
    for start, end in sorted(spans):
        if start > current_end:
            total += end - start
            current_end = end
        elif end > current_end:
            total += end - current_end
            current_end = end
    return total


def period_start(billing_day: int, today: date) -> date:
    """Erster Tag des laufenden Abrechnungszeitraums, z. B. Stichtag 15: vom 15. bis zum 14. des Folgemonats."""
    billing_day = max(1, min(28, int(billing_day)))
    if today.day >= billing_day:
        return today.replace(day=billing_day)
    month = today.month - 1 or 12
    year = today.year - (1 if today.month == 1 else 0)
    return date(year, month, billing_day)
