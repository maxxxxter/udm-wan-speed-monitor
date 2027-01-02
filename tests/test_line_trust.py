"""Verlaessliche Messwerte und Alarme: Heimnetz-Aussetzer, nachgesendete Webhooks, geplante Speedtests."""
from __future__ import annotations

import time
from types import SimpleNamespace
from urllib import error

from wanmonitor import alerts
from wanmonitor.alerts import Notification, Outbox, post_webhook
from wanmonitor.extras import auto_speedtest_block, gateway_address
from wanmonitor.monitor import recent_speedtest, speedtest_time
from wanmonitor.quality import Pinger


# --- Vergleichs-Ping zum Gateway ----------------------------------------------------------------
def _run_once(pinger: Pinger) -> None:
    """Einen Durchlauf des Ping-Threads ohne Thread: genau eine Messung."""
    rtt = pinger._probe(pinger.target)
    local = rtt is None and pinger._gateway_lost()
    pinger.samples.append((time.time(), rtt, local))


def test_loss_with_silent_gateway_counts_as_home_network():
    answers = {'1.1.1.1': None, '192.168.1.1': None}
    pinger = Pinger('1.1.1.1', gateway='192.168.1.1')
    pinger._probe = lambda target, timeout=1.0: answers[target]
    for _ in range(3):
        _run_once(pinger)
    answers.update({'1.1.1.1': 12.0})
    for _ in range(7):
        _run_once(pinger)
    q = pinger.quality()
    assert q.loss_pct == 0.0 and q.samples == 7
    assert round(q.local_loss_pct) == 30
    assert None not in pinger.since(0) and all(rtt is not None for _ts, rtt in pinger.recent())


def test_loss_with_answering_gateway_counts_as_line():
    answers = {'1.1.1.1': None, '192.168.1.1': 1.0}
    pinger = Pinger('1.1.1.1', gateway='192.168.1.1')
    pinger._probe = lambda target, timeout=1.0: answers[target]
    _run_once(pinger)
    answers['1.1.1.1'] = 10.0
    _run_once(pinger)
    q = pinger.quality()
    assert q.loss_pct == 50.0 and q.local_loss_pct == 0.0


def test_gateway_only_pinged_after_a_loss():
    calls = []
    pinger = Pinger('1.1.1.1', gateway='192.168.1.1')
    pinger._probe = lambda target, timeout=1.0: calls.append(target) or 10.0
    for _ in range(5):
        _run_once(pinger)
    assert calls == ['1.1.1.1'] * 5


def test_without_gateway_every_loss_is_line_loss():
    pinger = Pinger('1.1.1.1')
    pinger._probe = lambda target, timeout=1.0: None
    _run_once(pinger)
    assert pinger.quality().loss_pct == 100.0


def test_invalid_or_same_gateway_is_ignored():
    assert Pinger('1.1.1.1', gateway='-n').gateway == ''
    assert Pinger('1.1.1.1', gateway='1.1.1.1').gateway == ''
    assert Pinger('1.1.1.1', gateway='udm.local').gateway == 'udm.local'


def test_gateway_address_from_router_host():
    assert gateway_address('https://192.168.1.1') == '192.168.1.1'
    assert gateway_address('192.168.1.1:8443') == '192.168.1.1'
    assert gateway_address('https://[fd00::1]:443/') == 'fd00::1'
    assert gateway_address('unifi.lan') == 'unifi.lan'
    assert gateway_address('') == ''


# --- Webhooks nachsenden ------------------------------------------------------------------------
def _note(at: float | None = None) -> Notification:
    note = Notification('offline:1', 'WAN 1 ist offline', 'Die Leitung meldet keine Verbindung mehr.', 1, 'error')
    if at is not None:
        note.at = at
    return note


def test_outbox_sends_in_order_and_stops_at_first_failure():
    sent, fail_next = [], {'on': False}

    def post(url, note, late=False):
        if fail_next['on']:
            return False, 'kein Netz', True
        sent.append((note.title, late))
        return True, 'HTTP 200', False

    box = Outbox(post=post)
    first, second = _note(), _note()
    second.title = 'zweite'
    box.add('https://ntfy.sh/x', first)
    box.add('https://ntfy.sh/x', second)
    fail_next['on'] = True
    assert box.flush('https://ntfy.sh/x') == 0 and len(box) == 2
    fail_next['on'] = False
    assert box.flush('https://ntfy.sh/x') == 2 and len(box) == 0
    assert sent == [('WAN 1 ist offline', True), ('zweite', True)]


def test_outbox_drops_old_entries_other_urls_and_rejected():
    box = Outbox(post=lambda url, note, late=False: (False, 'HTTP 404', False))
    box.add('https://alt.example/hook', _note())
    box.add('https://neu.example/hook', _note(at=time.time() - 2 * 86400))
    box.add('https://neu.example/hook', _note())
    assert box.flush('https://neu.example/hook') == 0
    assert len(box) == 0   # alte Adresse, zu alt, und 404 wird nicht wiederholt


def test_outbox_limit_keeps_newest():
    box = Outbox(limit=3)
    for i in range(5):
        note = _note()
        note.title = str(i)
        box.add('https://x.example', note)
    assert [n.title for _u, n in box._items] == ['2', '3', '4']


def test_post_webhook_marks_late_and_classifies_errors(monkeypatch):
    captured = {}

    class Response:
        status = 204

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _n):
            return b''

    def fake_urlopen(req, timeout):
        captured['data'] = req.data
        return Response()

    monkeypatch.setattr(alerts.request, 'urlopen', fake_urlopen)
    ok, _detail, retry = post_webhook('https://example.com/hook', _note(at=time.time() - 60), late=True)
    assert ok and not retry
    assert b'"delayed": true' in captured['data'] and b'"time": ' in captured['data']

    def offline(req, timeout):
        raise error.URLError(OSError('Netzwerk nicht erreichbar'))

    monkeypatch.setattr(alerts.request, 'urlopen', offline)
    assert post_webhook('https://example.com/hook', _note())[2] is True

    def gone(req, timeout):
        raise error.HTTPError(req.full_url, 404, 'Not Found', {}, None)

    monkeypatch.setattr(alerts.request, 'urlopen', gone)
    assert post_webhook('https://example.com/hook', _note())[2] is False


def test_send_webhook_keeps_message_when_offline(monkeypatch):
    box = Outbox()
    monkeypatch.setattr(alerts, 'OUTBOX', box)
    monkeypatch.setattr(alerts, 'post_webhook', lambda url, note, late=False: (False, 'kein Netz', True))

    class Inline:
        def __init__(self, target, name=None, daemon=None, args=()):
            self.run = lambda: target(*args)

        def start(self):
            self.run()

    monkeypatch.setattr(alerts.threading, 'Thread', Inline)
    alerts.send_webhook('https://ntfy.sh/x', _note())
    assert len(box) == 1
    alerts.send_webhook('https://ntfy.sh/x', _note(), keep=False)   # Test-Knopf: nicht aufheben
    assert len(box) == 1


# --- Geplante Speedtests ------------------------------------------------------------------------
def _snapshot(active: int | None, indexes=(1, 2)):
    return SimpleNamespace(readings=[SimpleNamespace(index=i) for i in indexes], active_index=active)


def test_auto_speedtest_waits_for_main_line_and_quiet():
    assert auto_speedtest_block(_snapshot(1), busy=False) is None
    assert auto_speedtest_block(_snapshot(2), busy=False) == 'backup'
    assert auto_speedtest_block(_snapshot(1), busy=True) == 'busy'
    assert auto_speedtest_block(_snapshot(None), busy=False) is None   # nur eine Leitung ohne Kennzeichen
    assert auto_speedtest_block(None, busy=False) == 'unknown'
    assert auto_speedtest_block(_snapshot(3, (3, 4)), busy=False) is None   # Hauptleitung = kleinste Nummer


class _Client:
    def __init__(self, status=None, fail=False):
        self.status, self.fail = status or {}, fail

    def speedtest_status(self):
        if self.fail:
            raise OSError('weg')
        return self.status


def test_recent_speedtest_from_any_device():
    now = 1_800_000_000.0
    assert recent_speedtest(_Client({'running': False, 'timestamp': now - 600}), 3600, now)
    assert recent_speedtest(_Client({'running': False, 'timestamp': (now - 600) * 1000}), 3600, now)
    assert not recent_speedtest(_Client({'running': False, 'timestamp': now - 7200}), 3600, now)
    assert recent_speedtest(_Client({'running': True}), 3600, now)
    assert not recent_speedtest(_Client({'running': False, 'timestamp': None}), 3600, now)
    assert not recent_speedtest(_Client(fail=True), 3600, now)
    assert speedtest_time('x') == 0.0


def test_monitor_skips_planned_test_after_recent_udm_test():
    """Geplanter Test (``speedtest:<Sekunden>``): hat die UDM gerade getestet, keine Bremse, kein Start."""
    import queue
    import threading

    from wanmonitor.monitor import Monitor

    calls = []
    stop = threading.Event()

    class Client:
        logged_in = True

        def speedtest_status(self):
            return {'running': False, 'timestamp': time.time() - 60}

        def start_speedtest(self):
            calls.append('start')

        def set_traffic_rule_by_id(self, *args):
            calls.append('brake')
            return True

        def snapshot(self):
            stop.set()
            raise OSError('Ende des Tests')

        def logout(self):
            pass

    mon = Monitor(lambda: Client(), interval=0.01)
    mon.brake_rule = 'Bremse'
    mon.commands.put('speedtest:3600')
    mon._run(stop)
    results = []
    while True:
        try:
            results.append(mon.results.get_nowait())
        except queue.Empty:
            break
    assert calls == []
    assert ('speedtest', {'running': False, 'skipped': True}) in results


# --- Codex B6: Volumen nach Luecken, B23: Luecken im Diagramm ----------------------------------------
def _snap(ts, down):
    from unifi_core.model import Snapshot, WanReading
    return Snapshot(timestamp=ts, readings=[WanReading(index=1, down_bps=down, up_bps=0.0, online=True)])


def test_long_gap_adds_no_invented_volume():
    from wanmonitor.history import History
    history = History(':memory:')
    history.max_gap = 30
    t = 1_800_000_000.0
    history.add(_snap(t, 1e9))
    history.add(_snap(t + 2, 1e9))      # 2 s beobachtet: 250 MB
    history.add(_snap(t + 122, 1e9))    # 120 s Pause: nicht hochrechnen
    history.commit()
    down = history.db.execute('SELECT SUM(down) FROM volume').fetchone()[0]
    assert round(down) == round(1e9 * 2 / 8)


def test_power_saver_interval_keeps_volume():
    from wanmonitor.history import History, gap_limit
    history = History(':memory:')
    history.max_gap = gap_limit(60 * 4)   # langer Takt im Stromsparmodus
    t = 1_800_000_000.0
    for i in range(4):
        history.add(_snap(t + i * 240, 8e6))   # 1 MB/s, alle 240 s
    history.commit()
    down = history.db.execute('SELECT SUM(down) FROM volume').fetchone()[0]
    assert round(down) == round(8e6 * 720 / 8)
    assert gap_limit(2) == 30 and gap_limit(60) == 180


def test_split_at_gaps():
    from wanmonitor.history import split_at_gaps
    points = [(t, 1, 1, None) for t in (0, 10, 20, 30, 400, 410, 420)]
    parts = split_at_gaps(points)
    assert [len(p) for p in parts] == [4, 3]
    assert split_at_gaps([]) == [] and split_at_gaps(points[:2]) == [points[:2]]
    assert len(split_at_gaps([(t, 1) for t in range(0, 100, 10)])) == 1


# --- „unbekannt“ ist weder 0 noch offline -------------------------------------------------------
def test_unknown_rates_add_no_volume_and_no_average():
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.history import History
    history = History(':memory:')
    t = 1_800_000_000.0
    history.add(_snap(t, 8e6))
    history.add(Snapshot(t + 2, [WanReading(index=1, online=True, rates_known=False)]))
    history.add(_snap(t + 4, 8e6))
    history.add(_snap(t + 310, 8e6))   # naechster Abschnitt, damit der erste geschrieben wird
    history.commit()
    down = history.db.execute('SELECT SUM(down) FROM volume').fetchone()[0]
    assert round(down) == round(8e6 * 2 / 8)              # nur die 2 s nach dem unbekannten Wert
    avg = history.db.execute('SELECT down FROM samples ORDER BY ts LIMIT 1').fetchone()[0]
    assert avg == 8e6                                      # keine 0 im Mittelwert


def test_unknown_rates_raise_no_low_download_alert():
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.alerts import AlertEngine
    from wanmonitor.config import normalize
    engine = AlertEngine(normalize({'alert_low_enabled': True, 'alert_low_mbps': 100, 'alert_low_minutes': 1}))
    notes = []
    for ts in range(0, 200, 30):
        notes += engine.from_snapshot(Snapshot(ts, [WanReading(index=1, online=True, active=True, rates_known=False)]))
    assert notes == []


def test_integration_api_reports_unknown_state():
    from unifi_core.client import parse_integration_stats
    snapshot = parse_integration_stats({'uplink': {'rxRateBps': 1e6, 'txRateBps': 1e5}}, 'GW', 0.0)
    assert snapshot.readings[0].online is None and snapshot.readings[0].rates_known


def test_stale_line_is_unknown_not_offline_in_prometheus():
    from wanmonitor.exporters import prometheus_text, state_payload
    state = {'wans': [{'index': 1, 'name': 'WAN 1', 'down_bps': None, 'up_bps': None, 'latency_ms': None,
                       'online': None, 'active': None, 'stale': True}]}
    text = prometheus_text(state)
    assert 'udm_wan_up{' not in text and 'udm_wan_active{' not in text and 'udm_wan_download_bps{' not in text
    assert 'udm_wan_stale{wan="1",name="WAN 1"} 1' in text
    assert '"down_mbps": null' in state_payload(state)


# --- Abgelehnte Anmeldung -----------------------------------------------------------------------
def test_auth_backoff_grows_and_respects_lockout():
    from wanmonitor.monitor import auth_delay
    assert [auth_delay(n) for n in range(7)] == [60, 120, 300, 900, 1800, 1800, 1800]
    assert auth_delay(0, 'Zu viele Anmeldeversuche. UniFi OS sperrt kurzzeitig') == 300


def test_monitor_waits_longer_after_each_rejected_login():
    import threading

    from unifi_core import UdmAuthError
    from wanmonitor.monitor import Monitor

    class Client:
        logged_in = False

        def snapshot(self):
            raise UdmAuthError('Anmeldung abgelehnt.')

    monitor = Monitor(Client)
    waits = []
    stop = threading.Event()

    def fake_wait(seconds):
        waits.append(round(seconds / 60))
        if len(waits) >= 3:
            stop.set()
        return stop.is_set()

    stop.wait = fake_wait
    monitor._run(stop)
    assert waits == [1, 2, 5] and monitor.auth_retry_at > time.time()
    assert monitor.results.get_nowait() == ('auth', 'Anmeldung abgelehnt.')


# --- Speedtest-Ablauf ---------------------------------------------------------------------------
def test_old_or_aborted_speedtest_result_is_not_new():
    from wanmonitor.monitor import finish_speedtest
    start = 1_800_000_000.0
    fresh = {'running': False, 'down_mbps': 900, 'up_mbps': 50, 'latency_ms': 8, 'timestamp': (start + 20) * 1000}
    assert finish_speedtest(fresh, start, timed_out=False)['down_mbps'] == 900
    old = dict(fresh, timestamp=(start - 3600) * 1000)
    assert finish_speedtest(old, start, timed_out=False)['down_mbps'] is None
    aborted = dict(fresh, running=True)
    done = finish_speedtest(aborted, start, timed_out=True)
    assert done['down_mbps'] is None and done['running'] is False
    assert finish_speedtest(dict(fresh, timestamp=None), start, timed_out=False)['down_mbps'] == 900


def test_long_interval_does_not_hold_brake_past_limit():
    import threading

    from wanmonitor.monitor import Monitor

    class Client:
        logged_in = True

        def snapshot(self):
            from unifi_core.model import Snapshot
            return Snapshot(time.time(), [])

    monitor = Monitor(Client, interval=240.0)
    monitor.brake_since = time.time() - Monitor.BRAKE_LIMIT + 10   # Frist endet in 10 s
    waits = []
    stop = threading.Event()

    def fake_wait(seconds):
        waits.append(seconds)
        stop.set()
        return True

    stop.wait = fake_wait
    monitor._brake = lambda client, on: None
    monitor._run(stop)
    assert waits and waits[0] <= 11
