import time

from unifi_core import Snapshot, WanReading
from wanmonitor.alerts import AlertEngine
from wanmonitor.config import normalize
from wanmonitor.history import History
from wanmonitor.monitor import StateTracker


def snap(ts, wan1_online=True, active=1, down=500e6, latency=10.0):
    return Snapshot(ts, [WanReading(1, down, 50e6, latency, wan1_online, active == 1),
                         WanReading(2, 10e6, 1e6, 20.0, True, active == 2)])


def test_tracker_offline_needs_confirmation_and_failover():
    tracker = StateTracker(confirm=2)
    assert tracker.update(snap(0)) == []
    assert tracker.update(snap(2, wan1_online=False)) == []          # einzelner Aussetzer
    changes = tracker.update(snap(4, wan1_online=False, active=2))
    assert {(c.wan, c.kind) for c in changes} == {(1, 'offline'), (2, 'failover')}
    assert [c.kind for c in tracker.update(snap(6, active=1))] == ['recovered', 'failover']


def test_tracker_unreachable():
    tracker = StateTracker()
    tracker.update(snap(0))
    assert tracker.failed(1) == [] and tracker.failed(2) == []
    assert tracker.failed(3)[0].kind == 'unreachable'
    assert tracker.update(snap(4))[0].kind == 'reachable'


def test_alert_low_download_after_minutes_with_cooldown():
    config = normalize({'alert_low_enabled': True, 'alert_low_mbps': 100, 'alert_low_minutes': 5, 'alert_cooldown_minutes': 30})
    engine = AlertEngine(config, {1: 'Glasfaser'})
    for ts in range(0, 300, 30):                                     # Messwerte alle 30 s
        assert engine.from_snapshot(snap(ts, down=50e6)) == []
    notes = engine.from_snapshot(snap(301, down=50e6))
    assert len(notes) == 1 and 'Glasfaser' in notes[0].title
    for ts in range(330, 720, 30):                                   # Abklingzeit
        assert engine.from_snapshot(snap(ts, down=50e6)) == []
    assert engine.from_snapshot(snap(800, down=500e6)) == []


def test_alert_ignores_reserve_line():
    config = normalize({'alert_low_enabled': True, 'alert_low_minutes': 1})
    engine = AlertEngine(config)
    for ts in (0, 61, 122):
        notes = engine.from_snapshot(snap(ts, active=1, down=500e6))
    assert notes == []                                               # WAN 2 ist Reserve, 10 Mbit/s egal


def test_change_notifications():
    engine = AlertEngine(normalize({}), {2: 'Kabel'})
    tracker = StateTracker(confirm=1)
    tracker.update(snap(0))
    notes = engine.from_changes(tracker.update(snap(2, wan1_online=False, active=2)))
    titles = [n.title for n in notes]
    assert 'WAN 1 ist offline' in titles and 'Umschaltung auf Kabel' in titles


def test_history_series_events_availability(tmp_path):
    history = History(tmp_path / 'h.sqlite')
    start = time.time() - 600
    for i in range(0, 600, 2):
        history.add(snap(start + i, down=100e6 + i * 1e5))
    history.flush()
    series = history.series(1, start, 60)
    assert 9 <= len(series) <= 11 and all(p[1] > 0 for p in series)
    peak_down, avg_down, _, _ = history.peaks(1, start)
    assert peak_down > avg_down > 100e6
    event = history.open_event(1, 'offline', start + 100)
    history.close_event(event, start + 160)
    availability = history.availability(1, start)
    assert availability is not None and 85 < availability < 95       # 60 s von ~600 s
    volume = history.daily_volume(1, 1)
    assert volume[0][1] > 0
    out = tmp_path / 'e.csv'
    assert history.export_events_csv(out) == 1 and 'offline' in out.read_text(encoding='utf-8-sig')
    assert history.export_samples_csv(tmp_path / 's.csv') > 0
    history.close()


def test_dangling_events_closed_on_start(tmp_path):
    history = History(tmp_path / 'h.sqlite')
    history.open_event(1, 'offline', 100.0)
    history.close()
    reopened = History(tmp_path / 'h.sqlite')
    event = reopened.events(0)[0]
    assert event.end == 100.0 and 'Ende unbekannt' in event.detail


def test_weekly_period_matches_volume_days(tmp_path):
    """Audit 35: Berichtszeitraum und Volumen umfassen dieselben sieben Kalendertage."""
    from datetime import datetime, timedelta

    from wanmonitor import weekly
    history = History(tmp_path / 'h.sqlite')
    now = datetime(2026, 12, 27, 15, 30).timestamp()
    today = datetime.fromtimestamp(now).date()
    for back in range(8):   # heute bis acht Tage zurueck, je 1 MB
        day = (today - timedelta(days=back)).isoformat()
        history.db.execute('INSERT INTO volume VALUES (?, ?, ?, ?)', (day, 1, 1e6, 0.0))
    history.commit()
    week = weekly.build(history, normalize({}), [1], lambda w: f'WAN{w}', now=now)
    assert datetime.fromtimestamp(week.since) == datetime(2026, 12, 21, 0, 0)
    assert week.until == now
    assert week.wans[0].volume == 7e6          # 21. bis 27.12., der 20. und 19. zaehlen nicht
    history.close()
