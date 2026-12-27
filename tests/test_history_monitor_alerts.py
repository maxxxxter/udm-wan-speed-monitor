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


def test_weekly_auto_reports_join_without_gap(tmp_path):
    """Audit 35 (Codex): automatische Berichte umfassen nur abgeschlossene Tage und schliessen lueckenlos an,
    auch wenn der naechste verspaetet laeuft, weil die App aus war."""
    from datetime import datetime, timedelta

    from wanmonitor import weekly
    start = datetime(2026, 12, 1).timestamp()                     # Ende des vorigen Berichts: 1.12. 0 Uhr
    assert weekly.auto_period(start, datetime(2026, 12, 7, 23, 0).timestamp()) is None   # noch keine 7 Tage
    first = weekly.auto_period(start, datetime(2026, 12, 8, 10, 0).timestamp())
    assert first == (start, datetime(2026, 12, 8).timestamp())
    assert weekly.auto_period(first[1], datetime(2026, 12, 14, 9, 0).timestamp()) is None
    late = weekly.auto_period(first[1], datetime(2026, 12, 17, 18, 0).timestamp())   # App war ein paar Tage aus
    assert late == (first[1], datetime(2026, 12, 17).timestamp())

    history = History(tmp_path / 'h.sqlite')
    day0 = datetime(2026, 12, 1).date()
    for i in range(16):   # 1. bis 16.12., je 1 MB
        history.db.execute('INSERT INTO volume VALUES (?, ?, ?, ?)', ((day0 + timedelta(days=i)).isoformat(), 1, 1e6, 0.0))
    history.commit()
    a = weekly.build(history, normalize({}), [1], lambda w: f'WAN{w}', period=first)
    b = weekly.build(history, normalize({}), [1], lambda w: f'WAN{w}', period=late)
    assert a.wans[0].volume == 7e6 and b.wans[0].volume == 9e6     # 1.–7. und 8.–16.12., kein Tag doppelt oder fehlend
    assert '01.12.2026 bis 07.12.2026' in weekly.render_html(a)
    history.close()


def test_weekly_auto_report_stops_at_its_end(tmp_path):
    """Codex Runde 2: Qualitaet und Verbraucher nach 0 Uhr gehoeren erst in den naechsten Bericht."""
    from datetime import datetime

    from wanmonitor import weekly
    history = History(tmp_path / 'h.sqlite')
    since, until = datetime(2026, 12, 1).timestamp(), datetime(2026, 12, 8).timestamp()
    history.add_quality(until - 3600, 10.0, 1.0, 0.0)      # 7.12. 23 Uhr: zaehlt
    history.add_quality(until + 3600, 99.0, 9.0, 5.0)      # 8.12. 1 Uhr: naechster Bericht
    history.add_consumers(until - 3600, {'PC': 100.0})
    history.add_consumers(until + 3600, {'PC': 900.0, 'TV': 50.0})
    week = weekly.build(history, normalize({}), [1], lambda w: f'WAN{w}', period=(since, until))
    assert week.rtt == 10.0 and week.loss == 0.0
    assert week.consumers == [('PC', 100.0)]
    history.close()


def test_weekly_auto_file_and_future_marker(tmp_path, monkeypatch):
    """Codex Runde 2: der automatische Bericht hat einen eigenen Dateinamen, und ein weekly_last in der Zukunft
    (vorgestellte Uhr) wird auf heute 0 Uhr zurueckgesetzt statt den Bericht tagelang zu blockieren."""
    from datetime import datetime
    from types import SimpleNamespace

    from wanmonitor.app_parts.features import FeaturesMixin
    monkeypatch.setenv('WANMON_DATA_DIR', str(tmp_path))
    app = SimpleNamespace(config={'weekly_report': True, 'weekly_last': 0.0}, history=object(), demo=False,
                          save_config=lambda: None)
    assert FeaturesMixin.weekly_path(app, auto=True).name.startswith('woche-auto-')
    assert not FeaturesMixin.weekly_path(app).name.startswith('woche-auto-')
    now = datetime(2026, 12, 27, 15, 0).timestamp()
    app.config['weekly_last'] = now + 30 * 86400
    FeaturesMixin._weekly(app, now)
    assert app.config['weekly_last'] == datetime(2026, 12, 27).timestamp()
