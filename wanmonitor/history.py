"""Dauerhafter Verlauf und Ereignis-Protokoll in SQLite.

Tabellen
  samples  10-Sekunden-Mittelwerte je WAN (Download, Upload, Ping)
  events   Ausfaelle, Umschaltungen, Alarme und Speedtests mit Beginn und Ende
  observed wie lange die App eine Leitung pro Tag beobachtet hat (Basis fuer Verfuegbarkeit)
Alle Zugriffe passieren im Tk-Hauptthread; SQLite-Verbindungen werden nicht geteilt.
"""
from __future__ import annotations

import csv
import sqlite3
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from unifi_core.model import Snapshot

BUCKET = 10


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


class History:
    def __init__(self, path: Path | str, days: int = 30) -> None:
        self.days = days
        self.db = sqlite3.connect(str(path))
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript(
            'CREATE TABLE IF NOT EXISTS samples (wan INTEGER NOT NULL, ts INTEGER NOT NULL, down REAL NOT NULL,'
            ' up REAL NOT NULL, latency REAL, PRIMARY KEY (wan, ts)) WITHOUT ROWID;'
            'CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, wan INTEGER NOT NULL,'
            ' kind TEXT NOT NULL, start REAL NOT NULL, "end" REAL, detail TEXT NOT NULL DEFAULT "");'
            'CREATE INDEX IF NOT EXISTS events_start ON events(start);'
            'CREATE TABLE IF NOT EXISTS observed (day TEXT NOT NULL, wan INTEGER NOT NULL, seconds REAL NOT NULL,'
            ' PRIMARY KEY (day, wan)) WITHOUT ROWID;'
        )
        # Ereignisse ohne Ende (App wurde waehrend eines Ausfalls beendet) abschliessen
        self.db.execute('UPDATE events SET "end" = start, detail = TRIM(detail || " (Ende unbekannt)") WHERE "end" IS NULL')
        self.db.commit()
        self._acc: dict[tuple[int, int], list[float]] = {}
        self._last_seen: dict[int, float] = {}
        self._dirty = 0

    # --- Messwerte ----------------------------------------------------------------------------
    def add(self, snapshot: Snapshot) -> None:
        bucket = int(snapshot.timestamp // BUCKET * BUCKET)
        for reading in snapshot.readings:
            key = (reading.index, bucket)
            acc = self._acc.setdefault(key, [0.0, 0.0, 0.0, 0.0, 0.0])
            acc[0] += reading.down_bps
            acc[1] += reading.up_bps
            acc[2] += 1
            if reading.latency_ms is not None:
                acc[3] += reading.latency_ms
                acc[4] += 1
            last = self._last_seen.get(reading.index)
            if last is not None and 0 < snapshot.timestamp - last < 120:
                self._observe(reading.index, snapshot.timestamp, snapshot.timestamp - last)
            self._last_seen[reading.index] = snapshot.timestamp
        for key in [k for k in self._acc if k[1] < bucket]:
            self._write(key)
        self._dirty += 1
        if self._dirty >= 30:
            self.commit()

    def _write(self, key: tuple[int, int]) -> None:
        down, up, count, lat, lat_count = self._acc.pop(key)
        if count:
            self.db.execute('INSERT OR REPLACE INTO samples VALUES (?, ?, ?, ?, ?)',
                            (key[0], key[1], down / count, up / count, lat / lat_count if lat_count else None))

    def _observe(self, wan: int, ts: float, seconds: float) -> None:
        day = datetime.fromtimestamp(ts).date().isoformat()
        self.db.execute('INSERT INTO observed VALUES (?, ?, ?) ON CONFLICT(day, wan) DO UPDATE SET seconds = seconds + excluded.seconds',
                        (day, wan, seconds))

    def commit(self) -> None:
        self.db.commit()
        self._dirty = 0

    def flush(self) -> None:
        for key in list(self._acc):
            self._write(key)
        self.commit()

    def prune(self) -> None:
        limit = time.time() - self.days * 86400
        self.db.execute('DELETE FROM samples WHERE ts < ?', (limit,))
        self.db.execute('DELETE FROM events WHERE start < ?', (time.time() - 400 * 86400,))
        self.commit()

    def series(self, wan: int, since: float, step: float) -> list[tuple[float, float, float, float | None]]:
        """Mittelwerte ab ``since`` in Schritten von ``step`` Sekunden: (Zeit, Download, Upload, Ping)."""
        step = max(BUCKET, int(step))
        rows = self.db.execute(
            'SELECT (ts / ?) * ? AS t, AVG(down), AVG(up), AVG(latency) FROM samples WHERE wan = ? AND ts >= ? GROUP BY t ORDER BY t',
            (step, step, wan, int(since))).fetchall()
        return [(float(t), d, u, l) for t, d, u, l in rows]

    def peaks(self, wan: int, since: float) -> tuple[float, float, float, float]:
        row = self.db.execute('SELECT MAX(down), AVG(down), MAX(up), AVG(up) FROM samples WHERE wan = ? AND ts >= ?',
                              (wan, int(since))).fetchone()
        return tuple(v or 0.0 for v in row)  # type: ignore[return-value]

    def daily_volume(self, wan: int, days: int) -> list[tuple[str, float, float]]:
        """Geschaetzte Datenmenge in Byte je Tag aus den 10-s-Mittelwerten: (Tag, Download, Upload)."""
        first = (date.today() - timedelta(days=days - 1))
        since = datetime.combine(first, datetime.min.time()).timestamp()
        rows = self.db.execute('SELECT ts, down, up FROM samples WHERE wan = ? AND ts >= ?', (wan, int(since))).fetchall()
        totals: dict[str, list[float]] = {(first + timedelta(days=i)).isoformat(): [0.0, 0.0] for i in range(days)}
        for ts, down, up in rows:
            day = datetime.fromtimestamp(ts).date().isoformat()
            if day in totals:
                totals[day][0] += down * BUCKET / 8
                totals[day][1] += up * BUCKET / 8
        return [(day, v[0], v[1]) for day, v in totals.items()]

    # --- Ereignisse ---------------------------------------------------------------------------
    def open_event(self, wan: int, kind: str, start: float, detail: str = '', end: float | None = None) -> int:
        cursor = self.db.execute('INSERT INTO events (wan, kind, start, "end", detail) VALUES (?, ?, ?, ?, ?)',
                                 (wan, kind, start, end, detail))
        self.commit()
        return int(cursor.lastrowid)

    def close_event(self, event_id: int, end: float) -> None:
        self.db.execute('UPDATE events SET "end" = ? WHERE id = ?', (end, event_id))
        self.commit()

    def events(self, since: float, until: float | None = None) -> list[Event]:
        until = time.time() if until is None else until
        rows = self.db.execute('SELECT id, wan, kind, start, "end", detail FROM events WHERE start <= ? AND COALESCE("end", ?) >= ?'
                               ' ORDER BY start DESC', (until, until, since)).fetchall()
        return [Event(*row) for row in rows]

    def availability(self, wan: int, since: float, until: float | None = None) -> float | None:
        """Anteil der beobachteten Zeit ohne Ausfall, in Prozent. None, wenn nichts beobachtet wurde."""
        until = time.time() if until is None else until
        first = datetime.fromtimestamp(since).date().isoformat()
        last = datetime.fromtimestamp(until).date().isoformat()
        observed = self.db.execute('SELECT SUM(seconds) FROM observed WHERE wan = ? AND day BETWEEN ? AND ?',
                                   (wan, first, last)).fetchone()[0] or 0.0
        if observed <= 0:
            return None
        down = unreachable = 0.0
        for event in self.events(since, until):
            if event.wan in (wan, 0) and event.kind in ('offline', 'unreachable'):
                end = event.end if event.end is not None else until
                duration = max(0.0, min(end, until) - max(event.start, since))
                down += duration
                if event.kind == 'unreachable':
                    unreachable += duration   # in dieser Zeit kamen keine Messwerte, sie fehlt in "observed"
        total = observed + unreachable
        return max(0.0, min(100.0, 100.0 * (1 - down / max(total, down))))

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
