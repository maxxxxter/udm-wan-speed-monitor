"""Luecken aus dem Verlauf des Routers fuellen: Auswertung, Eintragen, Abruf im Hintergrund."""
import json
import queue
import threading
from pathlib import Path

from wanmonitor.backfill import DAY, WEEK, RouterPoint, parse_dashboard, runs, wan_index
from wanmonitor.history import History

FIXTURE = Path(__file__).parent / 'fixtures' / 'unifi' / 'aggregated_dashboard_24h.json'
BASE = 1798754400.0


def load():
    return json.loads(FIXTURE.read_text(encoding='utf-8'))


def test_wan_index():
    assert wan_index('WAN') == 1 and wan_index('wan2') == 2 and wan_index('WAN3') == 3
    assert wan_index('VPN') is None and wan_index('') is None and wan_index('WAN0') is None


def test_parse_dashboard_form_of_network_11():
    history = parse_dashboard(load(), DAY)
    assert history.step == 300
    assert list(history.points) == [1]                      # VPN-Gruppe uebergangen
    points = history.points[1]
    assert len(points) == 6                                # kaputte Zeile verworfen, Duplikat nur einmal
    # der Router liefert Byte/s (trotz "_bps"), die App rechnet in bit/s
    assert points[0].ts == BASE and points[0].down_bps == 8 * 1_260_772.0 and points[0].up_bps == 8 * 3_460_483.0
    assert points[0].latency_ms == 5.0 and points[0].loss_pct == 0.0
    assert history.downtime == {1: [BASE + 600, BASE + 900]}
    assert runs(history.downtime[1], history.step) == [(BASE + 600, BASE + 1200)]


def test_rates_match_router_byte_totals():
    """Mittel mal Abschnitt muss die Bytes ergeben, die der Router selbst in summary meldet."""
    payload = load()
    summary = payload['wan_activity']['activity_by_network_group']['WAN']['summary']
    history = parse_dashboard(payload, DAY)
    assert abs(sum(p.down_bps * history.step / 8 for p in history.points[1]) - summary['rx_bytes']) < 1
    assert abs(sum(p.up_bps * history.step / 8 for p in history.points[1]) - summary['tx_bytes']) < 1


def test_parse_dashboard_tolerates_garbage():
    for payload in (None, [], 'x', {'data': []}, {'wan_activity': 'x'}, {'wan_activity': {'activity_by_network_group': []}}):
        assert parse_dashboard(payload, WEEK).empty
    wrapped = parse_dashboard({'data': [load()]}, DAY)
    assert len(wrapped.points[1]) == 6
    seconds = {'wan_activity': {'activity_by_network_group': {'WAN2': {'history': [
        {'timestamp': 1798754400, 'avg_rx_rate_bps': 5, 'avg_tx_rate_bps': 6, 'avg_latency_ms': 'x'},
        {'timestamp': 1798758000, 'avg_rx_rate_bps': 5, 'avg_tx_rate_bps': 6, 'avg_latency_ms': -1}]}}}}
    parsed = parse_dashboard(seconds, WEEK)
    assert parsed.step == 3600 and parsed.points[2][0].ts == 1798754400 and parsed.points[2][0].latency_ms is None


def points(start, count, step, rate=8e6):
    return [RouterPoint(start + i * step, rate, rate / 10, 7.0) for i in range(count)]


def test_fill_gaps_only_once_and_count_volume(tmp_path):
    history = History(tmp_path / 'h.sqlite')
    now = BASE + DAY
    try:
        filled = history.fill_from_router(1, points(BASE, 12, 300), 300, now=now)
        assert filled == 12 * 300
        rows = history.db.execute('SELECT ts, down, latency, seen, src FROM samples ORDER BY ts').fetchall()
        assert len(rows) == 12 and all(r[4] == 1 and r[3] == 300 for r in rows)
        assert rows[0][0] == BASE + 290                  # letzter 10-s-Block des Abschnitts, traegt die Zeit davor
        down = history.db.execute('SELECT SUM(down) FROM volume WHERE wan = 1').fetchone()[0]
        assert abs(down - 8e6 * 3600 / 8) < 1
        assert abs(history._observed_between(1, BASE, BASE + 3600) - 3600) < 1
        # erneuter Abruf und die groeberen Stundenwerte aendern nichts mehr
        assert history.fill_from_router(1, points(BASE, 12, 300), 300, now=now) == 0
        assert history.fill_from_router(1, points(BASE, 1, 3600), 3600, now=now) == 0
        assert history.router_share(1, BASE) == 1.0
    finally:
        history.close()


def test_fill_skips_own_measurements_recent_and_old(tmp_path):
    history = History(tmp_path / 'h.sqlite', days=2)
    now = BASE + DAY
    try:
        # eigene Messung im zweiten Abschnitt: 60 s beobachtet (> 10 % von 300 s)
        history.db.executemany('INSERT INTO samples (wan, ts, down, up, latency, seen) VALUES (1, ?, 1, 1, NULL, 10)',
                               [(BASE + 300 + i * 10,) for i in range(6)])
        history.db.commit()
        assert history.fill_from_router(1, points(BASE, 3, 300), 300, now=now) == 600
        assert history.db.execute('SELECT COUNT(*) FROM samples WHERE src = 1').fetchone()[0] == 2
        # noch nicht abgeschlossen (juenger als 10 Minuten) bzw. aelter als die Aufbewahrung
        assert history.fill_from_router(2, points(now - 700, 1, 300), 300, now=now) == 0
        assert history.fill_from_router(2, points(now - 3 * DAY, 1, 300), 300, now=now) == 0
    finally:
        history.close()


def test_fill_partial_coverage_counts_only_missing_time(tmp_path):
    history = History(tmp_path / 'h.sqlite')
    try:
        history.db.execute('INSERT INTO samples (wan, ts, down, up, latency, seen) VALUES (1, ?, 1, 1, NULL, 20)', (BASE + 100,))
        history.db.commit()
        assert history.fill_from_router(1, points(BASE, 1, 300), 300, now=BASE + DAY) == 280
        assert history.db.execute('SELECT seen FROM samples WHERE src = 1').fetchone()[0] == 280
    finally:
        history.close()


def test_router_outages_are_added_once_and_not_over_own(tmp_path):
    history = History(tmp_path / 'h.sqlite')
    try:
        history.open_event(1, 'offline', BASE + 2000, 'eigene Messung', end=BASE + 2100)
        spans = [(BASE, BASE + 600), (BASE + 1800, BASE + 2400)]
        assert history.add_router_outages(1, spans, 'laut Verlauf des Routers') == 1
        assert history.add_router_outages(1, spans, 'laut Verlauf des Routers') == 0
        kinds = [(e.start, e.detail) for e in history.events(0, BASE + DAY)]
        assert (BASE, 'laut Verlauf des Routers') in kinds and len(kinds) == 2
    finally:
        history.close()


def test_old_history_gets_src_column(tmp_path):
    import sqlite3
    path = tmp_path / 'old.sqlite'
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE samples (wan INTEGER NOT NULL, ts INTEGER NOT NULL, down REAL NOT NULL, up REAL NOT NULL,'
               ' latency REAL, seen REAL, PRIMARY KEY (wan, ts)) WITHOUT ROWID')
    db.execute('INSERT INTO samples VALUES (1, 100, 1, 1, NULL, 10)')
    db.commit()
    db.close()
    history = History(path)
    try:
        assert history.db.execute('SELECT src FROM samples').fetchone()[0] == 0
    finally:
        history.close()


class FakeClient:
    def __init__(self, payload=None, error=None):
        self.payload, self.error, self.calls = payload, error, []

    def dashboard_history(self, seconds):
        self.calls.append(seconds)
        if self.error:
            raise self.error
        return self.payload


def test_monitor_backfill_fetches_due_spans_and_tolerates_errors():
    from unifi_core import UdmError
    from wanmonitor.monitor import Monitor
    monitor = Monitor(lambda: None)
    monitor.results = queue.Queue()
    due = {DAY: 0.0, WEEK: 0.0}
    client = FakeClient(load())
    monitor._backfill(client, due, threading.Event())
    assert client.calls == [DAY, WEEK]
    kind, data = monitor.results.get_nowait()
    assert kind == 'backfill' and data.points[1]
    assert all(v > 0 for v in due.values())
    monitor._backfill(client, due, threading.Event())   # noch nicht wieder faellig
    assert client.calls == [DAY, WEEK]
    broken = FakeClient(error=UdmError('HTTP 404'))
    monitor._backfill(broken, {DAY: 0.0, WEEK: 0.0}, threading.Event())
    assert broken.calls == [DAY, WEEK] and monitor.results.qsize() == 1
