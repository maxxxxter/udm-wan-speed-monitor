"""Neue Funktionen: Qualitaet, Bufferbloat, Tarif-Bericht, Weitergabe, Event-Stream, Grossverbraucher, Volumen."""
import json
import socket
import struct
import threading
import time
from datetime import date, datetime

from unifi_core.client import device_kind, top_clients
from unifi_core.stream import FrameReader, encode_frame, gateway_devices
from wanmonitor import exporters, report
from wanmonitor.history import History, period_start
from wanmonitor.quality import bufferbloat_grade, summarize
from wanmonitor.ui.top_clients import classify
from unifi_core import Snapshot, WanReading


def test_quality_summary():
    q = summarize([10.0, 12.0, None, 11.0, None])
    assert q.samples == 5 and q.loss_pct == 40.0
    assert abs(q.rtt_ms - 11.0) < 1e-9 and q.jitter_ms == 1.5 and q.rtt_max_ms == 12.0
    assert summarize([]).rtt_ms is None and summarize([None]).loss_pct == 100.0


def test_bufferbloat_grades():
    assert bufferbloat_grade(10, 12) == ('A+', 2)
    assert bufferbloat_grade(10, 35)[0] == 'A'
    assert bufferbloat_grade(10, 300)[0] == 'D'
    assert bufferbloat_grade(10, 900)[0] == 'F'
    assert bufferbloat_grade(None, 20) == ('?', None)


def _ts(day, hour):
    return datetime(2026, 12, day, hour).timestamp()


def test_bnetza_criteria():
    plan = {'down': 1000, 'down_normal': 800, 'down_min': 500}
    good = [{'time': _ts(d, h), 'down': 950, 'up': 50} for d in (1, 2, 3) for h in (8, 20)]
    result = report.evaluate(good, plan, 'down')
    assert [c.passed for c in result.criteria] == [True, True, True] and not result.deviation
    bad = [{'time': _ts(d, h), 'down': 450, 'up': 50} for d in (1, 2, 3) for h in (8, 20)]
    result = report.evaluate(bad, plan, 'down')
    assert [c.passed for c in result.criteria] == [False, False, False] and result.deviation
    up = report.evaluate(good, plan, 'up')
    assert all(c.passed is None for c in up.criteria)


def test_report_uses_corrected_line_value():
    tests = [{'time': _ts(1, 8), 'down': 950, 'up': 50},
             {'time': _ts(2, 8), 'down': 600, 'up': 5, 'busy': True, 'line_down': 940, 'others': ['<NAS>']}]
    result = report.evaluate(tests, {'down': 1000}, 'down')
    assert result.criteria[0].passed is True  # 940 zaehlt, nicht 600
    html = report.render_html('Glasfaser <1>', tests, {'down': 1000}, _ts(1, 0), _ts(3, 0))
    assert 'Glasfaser &lt;1&gt;' in html and '1 um fremden Verkehr bereinigt' in html and '&lt;NAS&gt;' in html
    assert '<script' not in html


def test_prometheus_text():
    state = {'wans': [{'index': 1, 'name': 'Glas"faser', 'down_bps': 5e8, 'up_bps': 1e8, 'latency_ms': 9.5, 'online': True,
                       'active': True, 'period_bytes': None}], 'quality': {'rtt_ms': 10.0, 'jitter_ms': 1.0, 'loss_pct': 0.0}}
    text = exporters.prometheus_text(state)
    assert 'udm_wan_download_bps{wan="1",name="Glas\\"faser"} 500000000' in text
    assert 'udm_wan_up{wan="1",name="Glas\\"faser"} 1' in text
    assert 'udm_internet_loss_percent 0' in text and 'period_bytes' not in text


def test_mqtt_packets():
    connect = exporters.connect_packet('cid', 'user', 'pw', will=('p/status', 'offline'))
    assert connect[0] == 0x10 and b'MQTT\x04' in connect and connect[connect.index(b'MQTT\x04') + 5] == 0x02 | 0x04 | 0x20 | 0x80 | 0x40
    publish = exporters.publish_packet('a/b', 'x' * 200, retain=True)
    assert publish[0] == 0x31 and publish[1:3] == bytes([0xCD, 0x01])  # Restlaenge 205 als Varint
    messages = exporters.discovery_messages('udm_wan', [{'index': 2, 'name': 'Kabel'}])
    topics = [t for t, _p in messages]
    assert 'homeassistant/sensor/udm_wan/wan2_down/config' in topics
    config = json.loads(dict(messages)['homeassistant/sensor/udm_wan/wan2_down/config'])
    assert config['state_topic'] == 'udm_wan/state' and 'wan2.down_mbps' in config['value_template']
    payload = json.loads(exporters.state_payload({'wans': [{'index': 2, 'name': 'Kabel', 'down_bps': 25e6, 'up_bps': 5e6}]}))
    assert payload['wan2']['down_mbps'] == 25.0


def test_mqtt_publisher_against_fake_broker():
    server = socket.socket()
    server.bind(('127.0.0.1', 0))
    server.listen(1)
    received = []

    def broker():
        conn, _ = server.accept()
        conn.recv(1024)
        conn.sendall(b'\x20\x02\x00\x00')
        conn.settimeout(3)
        data = b''
        try:
            while b'udm_wan/state' not in data:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                data += chunk
        except OSError:
            pass
        received.append(data)
        conn.close()

    thread = threading.Thread(target=broker, daemon=True)
    thread.start()
    publisher = exporters.MqttPublisher('127.0.0.1', server.getsockname()[1], every=0)
    publisher.publish({'wans': [{'index': 1, 'name': 'WAN 1', 'down_bps': 1e6, 'up_bps': 1e6}], 'quality': {}})
    thread.join(5)
    publisher.stop()
    assert received and b'homeassistant/sensor/udm_wan/wan1_down/config' in received[0] and b'udm_wan/state' in received[0]


def test_websocket_frames_roundtrip():
    message = json.dumps({'meta': {'message': 'device:sync'}, 'data': [{'type': 'udm', 'wan1': {'rx_bytes-r': 1}},
                                                                     {'type': 'uap', 'name': 'ap'}]}).encode()
    first = bytes([0x01, 126]) + struct.pack('!H', 10) + message[:10]           # Fragment, unmaskiert wie vom Server
    ping = bytes([0x89, 2]) + b'hi'
    rest = bytes([0x80, 126]) + struct.pack('!H', len(message) - 10) + message[10:]
    stream = [first + ping + rest]
    reader = FrameReader(lambda _n: stream.pop(0) if stream else b'')
    pongs = []
    text = next(reader.messages(pongs.append))
    assert pongs == [b'hi'] and gateway_devices(text) == [{'type': 'udm', 'wan1': {'rx_bytes-r': 1}}]
    frame = encode_frame(b'abc', mask=b'\x01\x02\x03\x04')
    assert frame[:2] == bytes([0x81, 0x83]) and bytes(b ^ m for b, m in zip(frame[6:], b'\x01\x02\x03', strict=True)) == b'abc'
    assert gateway_devices('{"meta": {"message": "sta:sync"}, "data": [{"type": "udm"}]}') == []
    assert gateway_devices('kein json') == []


def test_top_clients_and_flames():
    data = {'data': [{'hostname': 'iPhone-von-Marc', 'tx_bytes-r': 400_000, 'rx_bytes-r': 100_000},
                     {'name': 'Gaming-PC', 'tx_bytes-r': 60_000_000, 'rx_bytes-r': 1_000_000, 'is_wired': True},
                     {'name': 'Wohnzimmer TV', 'tx_bytes-r': 30_000_000, 'rx_bytes-r': 0},
                     {'name': 'kaputt', 'tx_bytes-r': 'x'}]}
    top = top_clients(data)
    assert [c['name'] for c in top] == ['Gaming-PC', 'Wohnzimmer TV', 'iPhone-von-Marc']
    assert [c['kind'] for c in top] == ['pc', 'tv', 'phone']
    rows = classify(top, 8e8, 0.25, 10e6)
    assert rows[0]['flame'] == 'big' and rows[0]['hot'] and rows[1]['flame'] == 'small' and not rows[1]['hot']
    assert rows[2]['flame'] is None
    assert classify(top, 0, 0.25, 10e6)[0]['flame'] is None
    assert device_kind({'name': 'PS5 Wohnzimmer'}) == 'console' and device_kind({'name': 'x'}) == 'device'


def test_period_start_and_volume(tmp_path):
    assert period_start(1, date(2026, 12, 11)) == date(2026, 12, 1)
    assert period_start(15, date(2026, 12, 11)) == date(2026, 11, 15)
    assert period_start(15, date(2026, 1, 3)) == date(2025, 12, 15)
    history = History(tmp_path / 'h.sqlite')
    now = time.time() // 10 * 10
    for i in range(7):
        history.add(Snapshot(now + i * 10, [WanReading(3, 8e6, 0.0)]))  # 1 MB/s
    history.flush()
    used, _start = history.period_volume(3, 1)
    assert abs(used - 6 * 10 * 1e6) < 1  # 60 s beobachtet mit 1 MB/s
    history.add_quality(now, 10.0, 1.0, 0.0)
    assert history.quality_series(now - 60)[0][1] == 10.0
    history.open_event(1, 'speedtest', now, json.dumps({'down': 900, 'up': 400}), end=now)
    history.open_event(1, 'speedtest', now, 'kaputt', end=now)
    assert [t['down'] for t in history.speedtests(now - 10)] == [900]
    history.close()


def test_shaping_advice_and_diagnosis():
    from wanmonitor.shaping import advise, baseline, diagnose
    a = advise('D', 1000, 50, 250)
    assert a.needed and a.down_mbps == 900 and a.up_mbps == 45
    assert not advise('A', 1000, 50).needed
    assert not advise(None, 0, 0).needed
    quiet = [12.0] * 60
    base = baseline(quiet)
    assert base == 12.0
    assert diagnose(base, [90.0] * 10, 0.2, 0.95).kind == 'upload'
    assert diagnose(base, [90.0] * 10, 0.95, 0.1).kind == 'download'
    assert diagnose(base, [90.0] * 10, 0.1, 0.1).kind == 'provider'
    assert diagnose(base, [20.0] * 10, 0.95, 0.1) is None
    assert diagnose(None, [90.0] * 10, 0.95, 0.1) is None


def test_extras_watchers_gap_profile():
    from types import SimpleNamespace as NS
    from wanmonitor.extras import DeviceWatcher, IpWatcher, failover_gap, weekly_profile, worst_hours
    ip = IpWatcher()
    assert ip.update([NS(index=1, ip='1.1.1.1')]) == []
    assert ip.update([NS(index=1, ip='2.2.2.2')]) == [(1, '1.1.1.1', '2.2.2.2')]
    dev = DeviceWatcher([])
    assert dev.update([{'mac': 'AA'}, {'mac': 'bb'}]) == []          # erster Lauf lernt nur
    assert [c['mac'] for c in dev.update([{'mac': 'aa'}, {'mac': 'cc'}])] == ['cc']
    samples = [(float(t), None if 100 <= t < 112 else 10.0) for t in range(0, 200)]
    assert failover_gap(samples, 110) == 13.0   # letzte Antwort 99 s bis naechste 112 s
    assert failover_gap([], 110) is None
    profile = weekly_profile([(0.0, 10.0), (3600.0, 50.0)])
    assert len(profile) == 7 and len(profile[0]) == 24
    assert worst_hours(profile, 1)[0][2] == 50.0


def test_update_release_parsing():
    from wanmonitor import updates
    data = {'tag_name': 'v99.0.0', 'html_url': 'https://github.com/x', 'assets': [
        {'name': 'udm-wan-speed-monitor-99.0.0.exe', 'browser_download_url': 'https://github.com/a/b/releases/download/v99/x.exe'},
        {'name': 'SHA256SUMS.txt', 'browser_download_url': 'https://github.com/a/b/releases/download/v99/SHA256SUMS.txt'},
        {'name': 'evil.exe', 'browser_download_url': 'https://evil.example/x.exe'}]}
    release = updates.parse_release(data)
    assert release.version == '99.0.0' and release.exe_name.startswith('udm-wan') and release.sums_url
    assert updates.parse_release({'tag_name': 'v0.1'}) is None
    sums = 'a' * 64 + '  udm-wan-speed-monitor-99.0.0.exe\n' + 'b' * 64 + ' *other.exe'
    assert updates.expected_hash(sums, 'udm-wan-speed-monitor-99.0.0.exe') == 'a' * 64
    assert updates.expected_hash(sums, 'missing.exe') is None


def test_share_card_renders(tmp_path):
    from wanmonitor.theme import ThemeLibrary
    from wanmonitor.ui import share_card
    import time
    theme = ThemeLibrary(tmp_path).get('UniFi')
    img = share_card.render({'time': time.time(), 'wan': 1, 'down': 500.0, 'up': 40.0, 'latency': 9, 'grade': 'A'}, theme, 'WAN 1', 1000)
    assert img.size == (1200, 630)


def test_webhook_reports_result():
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from wanmonitor.alerts import Notification, send_webhook
    got = []

    class Hook(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(self.rfile.read(int(self.headers['Content-Length'])))
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(('127.0.0.1', 0), Hook)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    results = []
    done = threading.Event()
    send_webhook(f'http://127.0.0.1:{server.server_port}/hook', Notification('t', 'T', 'M', 0),
                 lambda ok, detail: (results.append((ok, detail)), done.set()))
    assert done.wait(5)
    server.shutdown()
    assert results == [(True, 'HTTP 204')] and b'"title": "T"' in got[0]
    results.clear()
    send_webhook('ftp://x', Notification('t', 'T', 'M', 0), lambda ok, detail: results.append(ok))
    assert results == [False]


def test_router_role_and_switch():
    from wanmonitor import config as cfg
    r = cfg._normalize_router({'name': 'Backup', 'host': '10.0.0.2', 'role': 'standby', 'enabled': 'off'})
    assert r['role'] == 'standby' and not cfg.router_enabled(r)
    assert cfg._normalize_router({'role': 'boss', 'enabled': 'maybe'})['role'] == 'parallel'
    assert cfg.router_enabled(cfg._normalize_router({}))
    conf = cfg.normalize({'routers': [r, {'name': 'Büro'}]})   # alte Einstellungen: Kennung = Position
    assert cfg.router_is_standby(conf, 1) and not cfg.router_is_standby(conf, 2) and not cfg.router_is_standby(conf, 0)


def test_plaintext_detection_and_watcher():
    from unifi_core.plaintext import PlaintextWatcher, is_plaintext, plaintext_usage
    assert is_plaintext('HTTP') and is_plaintext('FTP') and is_plaintext('Telnet')
    assert not is_plaintext('HTTPS') and not is_plaintext('Windows Update') and not is_plaintext('SFTP')
    assert not is_plaintext('Steam (HTTP)') and not is_plaintext('')

    def payload(http):
        return {'data': [{'mac': 'AA:BB', 'by_app': [{'app_name': 'HTTP', 'rx_bytes': http, 'tx_bytes': 0},
                                                      {'app_name': 'HTTPS', 'rx_bytes': 9e9, 'tx_bytes': 0}]}]}
    assert plaintext_usage(payload(5e6)) == {'aa:bb': {'HTTP': 5e6}}
    w = PlaintextWatcher(threshold=100e6, window=600, hold=900)
    assert w.update(plaintext_usage(payload(0)), 0) == []
    assert w.update(plaintext_usage(payload(50e6)), 60) == []
    fresh = w.update(plaintext_usage(payload(160e6)), 120)
    assert len(fresh) == 1 and fresh[0].protocol == 'HTTP' and fresh[0].amount == 110e6  # erster Wert 0 zaehlt nicht als Messpunkt
    assert w.update(plaintext_usage(payload(170e6)), 180) == []      # schon gemeldet, kein zweiter Alarm
    assert 'aa:bb' in w.active
    w.update({}, 180 + 901)
    assert 'aa:bb' not in w.active
    # Zaehler-Reset nach Neuverbindung loest nichts aus
    w2 = PlaintextWatcher(threshold=100e6)
    w2.update(plaintext_usage(payload(500e6)), 0)
    assert w2.update(plaintext_usage(payload(1e6)), 60) == []


def test_codex_review_fixes(tmp_path, monkeypatch):
    import json as _json
    import pytest
    from unifi_core.client import UdmError, _SafeRedirects, normalize_host
    from unifi_core.plaintext import names_missing
    from wanmonitor import config as cfg
    from wanmonitor.updates import parse_release

    # nur HTTPS, auch wenn http:// eingetragen ist
    assert normalize_host('http://192.168.1.1') == 'https://192.168.1.1'
    assert normalize_host('192.168.1.1/') == 'https://192.168.1.1'

    # Umleitungen nur auf denselben HTTPS-Host
    class Req:
        full_url = 'https://192.168.1.1/api/auth/login'
    with pytest.raises(UdmError):
        _SafeRedirects().redirect_request(Req(), None, 302, 'Found', {}, 'http://192.168.1.1/x')
    with pytest.raises(UdmError):
        _SafeRedirects().redirect_request(Req(), None, 302, 'Found', {}, 'https://evil.example/x')

    # Import: Geheimnisse nur behalten, wenn Router und Broker gleich bleiben
    current = cfg.normalize({'host': '192.168.1.1', 'username': 'view', 'mqtt_host': 'ha.local'})
    current.update({'password': 'pw', 'api_key': 'key', 'mqtt_password': 'mq', 'webhook_url': 'https://ntfy.sh/geheim'})
    source = tmp_path / 's.json'
    source.write_text(_json.dumps({'udm_wan_speed_monitor_settings': 1, 'host': 'evil.example', 'webhook_url': 'https://x'}))
    result = cfg.import_settings(current, source)
    assert result['password'] == '' and result['api_key'] == '' and result['mqtt_password'] == 'mq'
    assert result['webhook_url'] == 'https://ntfy.sh/geheim'
    source.write_text(_json.dumps({'udm_wan_speed_monitor_settings': 1, 'host': 'https://192.168.1.1', 'mqtt_host': 'evil'}))
    assert cfg.import_settings(current, source)['mqtt_host'] == 'ha.local'   # ohne Bestaetigung kein neues Ziel
    result = cfg.import_settings(current, source, allow_sharing=True)
    assert result['password'] == 'pw' and result['mqtt_password'] == ''
    source.write_text(_json.dumps({'udm_wan_speed_monitor_settings': 1, 'mqtt_port': 1884}))
    assert cfg.import_settings(current, source, allow_sharing=True)['mqtt_password'] == ''
    source.write_text(_json.dumps({'udm_wan_speed_monitor_settings': 1, 'mqtt_host': 'ha.local'}))
    assert cfg.import_settings(current, source)['mqtt_password'] == 'mq'
    tls = dict(current, mqtt_tls=True)
    source.write_text(_json.dumps({'udm_wan_speed_monitor_settings': 1, 'mqtt_tls': 1}))
    assert cfg.import_settings(tls, source, allow_sharing=True)['mqtt_password'] == ''
    source.write_text(_json.dumps({'udm_wan_speed_monitor_settings': 1, 'tls_mode': 'off'}))
    weak = cfg.import_settings(current, source)
    assert weak['tls_mode'] == current['tls_mode'] and weak['password'] == 'pw'
    assert cfg.normalize_host_key('https://UDM.local/TenantA') != cfg.normalize_host_key('https://udm.local/tenanta')
    assert cfg.normalize_host_key('UDM.local') == cfg.normalize_host_key('https://udm.local/')
    assert cfg.normalize_host_key('https://router.example?Tenant=A') != cfg.normalize_host_key('https://router.example?Tenant=a')
    assert cfg.normalize_host_key('https://r.example/Tenant/?x=1') != cfg.normalize_host_key('https://r.example/Tenant?x=1')
    assert cfg.normalize_host_key('https://r.example/Tenant?') != cfg.normalize_host_key('https://r.example/Tenant')
    assert cfg.normalize_host_key('HTTP://R.Example') == cfg.normalize_host_key('r.example')

    # Export ohne Webhook-Token
    target = tmp_path / 'e.json'
    cfg.export_settings(current, target)
    assert 'ntfy.sh' not in target.read_text()

    # Update nimmt nur genau die Programm-EXE
    release = parse_release({'tag_name': 'v99.0.0', 'assets': [
        {'name': 'udm-wan-speed-monitor-1.0.exe', 'browser_download_url': 'https://github.com/a/1.exe'},
        {'name': 'UDM-WAN-Speed-Monitor-Installer.exe', 'browser_download_url': 'https://github.com/a/i.exe'},
        {'name': 'udm-wan-speed-monitor-99.0.0.exe', 'browser_download_url': 'https://github.com/a/99.exe'},
        {'name': 'SHA256SUMS.txt', 'browser_download_url': 'https://github.com/a/s.txt'}]})
    assert release.exe_name == 'udm-wan-speed-monitor-99.0.0.exe'

    # DPI nur mit Nummern wird erkannt
    assert names_missing({'data': [{'mac': 'aa', 'by_app': [{'cat': 3, 'app': 94, 'rx_bytes': 5}]}]})
    assert not names_missing({'data': [{'mac': 'aa', 'by_app': [{'app_name': 'HTTP', 'rx_bytes': 5}]}]})


def test_prometheus_restart_same_port():
    import socket
    import urllib.request
    from wanmonitor.exporters import PrometheusServer
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    first = PrometheusServer(port, lambda: {'wans': []})
    first.stop()
    second = PrometheusServer(port, lambda: {'wans': []})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f'http://127.0.0.1:{port}/metrics', timeout=3) as resp:
            assert resp.status == 200
    finally:
        second.stop()


def test_export_state_marks_stale_router_unknown():
    import time
    import types
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.app import App
    from wanmonitor.exporters import prometheus_text, state_payload
    fake = types.SimpleNamespace(config={'poll_seconds': 2.0}, router_seen={0: time.time(), 1: time.time() - 600},
                                 period_bytes={}, pinger=None, wan_label=lambda i: f'WAN {i}')
    fake._stale_limit = types.MethodType(App._stale_limit, fake)
    fake.is_stale = types.MethodType(App.is_stale, fake)
    fake.snapshot = Snapshot(time.time(), [WanReading(1, 5e6, 1e6, 9, True, True), WanReading(101, 7e6, 2e6, 12, True, True)], 'gw')
    state = App.export_state(fake)
    fresh, old = state['wans']
    assert not fresh['stale'] and fresh['online'] and fresh['active']
    # ohne frische Werte unbekannt, nicht offline: sonst meldete Prometheus einen Ausfall der Leitung
    assert old['stale'] and old['online'] is None and old['active'] is None and old['down_bps'] is None
    text = prometheus_text(state)
    assert 'udm_wan_up{wan="101"' not in text and 'udm_wan_stale{wan="101",name="WAN 101"} 1' in text
    assert '"stale": true' in state_payload(state)


def test_history_wan_indexes(tmp_path):
    import time
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.history import History
    h = History(tmp_path / 'h.sqlite')
    h.add(Snapshot(time.time(), [WanReading(1, 1e6, 1e6, 5, True, True), WanReading(101, 1e6, 1e6, 5, True, False)], 'gw'))
    h.flush()
    assert {1, 101} <= set(h.wan_indexes())
    h.close()


def test_alert_timer_resets_after_gap():
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.alerts import AlertEngine
    engine = AlertEngine({'alert_low_enabled': True, 'alert_low_mbps': 100, 'alert_low_minutes': 5, 'poll_seconds': 2.0})
    def slow(ts):
        return Snapshot(ts, [WanReading(1, 1e6, 1e6, 5, True, True)], 'gw')
    engine.from_snapshot(slow(1000.0))
    assert engine.from_snapshot(slow(1000.0 + 400)) == []   # Pause zaehlt nicht
    assert engine.since_low[1] == 1400.0


def test_display_index_prefers_fresh_line():
    import time
    import types
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.app import App
    fake = types.SimpleNamespace(config={'poll_seconds': 2.0}, router_seen={0: time.time() - 600, 1: time.time()})
    fake._stale_limit = types.MethodType(App._stale_limit, fake)
    fake.is_stale = types.MethodType(App.is_stale, fake)
    snap = Snapshot(time.time(), [WanReading(1, 0, 0, None, None, False), WanReading(101, 5e7, 1e6, 9, True, None)], 'gw')
    assert App.display_index(fake, snap) == 101
    fake.history, fake.known_wans = None, []
    assert App.report_wans(fake) == [1]


def test_router_ids_stable():
    """Feste Router-Kennungen (2.0.2): Uebernahme alter Einstellungen, Entfernen verschiebt nichts, keine Wiederverwendung."""
    from wanmonitor import config as cfg
    old = cfg.normalize({'routers': [{'name': 'A'}, {'name': 'B'}, {'name': 'C'}]})
    assert cfg.router_ids(old) == [1, 2, 3] and old['router_next_id'] == 4
    # A entfernen: B und C behalten 2 und 3, ihre Leitungen 201 / 301 bleiben ihre
    old['routers'] = old['routers'][1:]
    conf = cfg.normalize(old)
    assert cfg.router_ids(conf) == [2, 3]
    assert cfg.wan_name(conf, 201) == 'B · WAN 1' and cfg.router_entry(conf, 3)['name'] == 'C'
    assert cfg.router_entry(conf, 1) is None and cfg.router_entry(conf, 0) is None
    # Neuer Router erbt nicht die Kennung 1 des entfernten A
    conf['routers'].append({'name': 'D'})
    cfg.ensure_router_ids(conf)
    assert cfg.router_ids(conf) == [2, 3, 4] and conf['router_next_id'] == 5
    # Ungueltige oder doppelte Kennungen werden ersetzt
    bad = cfg.normalize({'router_next_id': 1, 'routers': [{'name': 'X', 'id': 2}, {'name': 'Y', 'id': 2}, {'name': 'Z', 'id': 'q'}]})
    ids = cfg.router_ids(bad)
    assert ids[0] == 2 and len(set(ids)) == 3 and all(1 <= i <= cfg.MAX_ROUTER_ID for i in ids)
    # Sind alle Kennungen verbraucht, wird die kleinste freie wiederverwendet
    full = {'router_next_id': cfg.MAX_ROUTER_ID + 1, 'routers': [{'id': cfg.MAX_ROUTER_ID}, {}]}
    cfg.ensure_router_ids(full)
    assert cfg.router_ids(full) == [cfg.MAX_ROUTER_ID, 1]
    # Leitungseinstellungen entfernter Router werden aufgeraeumt
    conf.update(wan_names={'1': 'Haupt', '101': 'alt', '201': 'B1'}, plans={'102': {'down': 50}}, volume_limits={'101': 5.0},
                visible_wans=[1, 101, 201])
    cfg.prune_router_wans(conf, {1})
    assert conf['wan_names'] == {'1': 'Haupt', '201': 'B1'} and conf['plans'] == {} and conf['volume_limits'] == {}
    assert conf['visible_wans'] == [1, 201]
    # Labels nach Position, Hauptrouter ist Router 1
    assert cfg.router_label(cfg.normalize({'routers': [{'name': ''}]}), 1) == 'Router 2'


def test_router_ids_reserve_and_import():
    from wanmonitor import config as cfg
    conf = cfg.normalize({'routers': [{'name': 'A'}]})
    assert conf['router_next_id'] == 2
    cfg.reserve_router_ids(conf, [1, 2, 101, 401])   # Verlauf eines frueher entfernten Routers 4
    assert conf['router_next_id'] == 5
    conf['routers'].append({'name': 'B'})
    cfg.ensure_router_ids(conf)
    assert cfg.router_ids(conf) == [1, 5]
    cfg.reserve_router_ids(conf, [])
    assert conf['router_next_id'] == 6


def test_import_maps_router_wans(tmp_path):
    """Import: Leitungseinstellungen folgen dem Router (Adresse + Name), nicht der Kennung der anderen Installation."""
    import json
    from wanmonitor import config as cfg
    cur = cfg.normalize({'router_next_id': 3, 'routers': [{'name': 'B', 'host': '10.0.0.2', 'id': 1},
                                                          {'name': 'C', 'host': '10.0.0.3', 'id': 2}]})
    exported = {'udm_wan_speed_monitor_settings': 1,
                'routers': [{'name': 'B', 'host': '10.0.0.2', 'id': 2}, {'name': 'C', 'host': '10.0.0.3', 'id': 3},
                            {'name': 'X', 'host': '10.0.0.9', 'id': 4}],
                'wan_names': {'1': 'Haupt', '201': 'B1', '301': 'C1', '401': 'X1'},
                'plans': {'301': {'down': 100}}, 'visible_wans': [1, 201, 401]}
    f = tmp_path / 'export.json'
    f.write_text(json.dumps(exported), encoding='utf-8')
    r = cfg.import_settings(cur, f)
    assert r['wan_names'] == {'1': 'Haupt', '101': 'B1', '201': 'C1'}
    # Sichtbarkeit verweist auf den hier fehlenden Router X: bisherige Auswahl dieses PCs bleibt
    assert r['plans'] == {'201': {'down': 100.0}} and r['visible_wans'] == []
    assert cfg.router_ids(r) == [1, 2]
    exported['visible_wans'] = [1, 201]
    f.write_text(json.dumps(exported), encoding='utf-8')
    assert cfg.import_settings(cur, f)['visible_wans'] == [1, 101]
    # Mehrdeutig (gleiche Adresse und Name, anderer Standort): Site entscheidet, doppelte Treffer werden nicht zugeordnet
    cur2 = cfg.normalize({'router_next_id': 3, 'routers': [{'name': '', 'host': '10.0.0.5', 'site': 'a', 'id': 1},
                                                           {'name': '', 'host': '10.0.0.5', 'site': 'b', 'id': 2}]})
    exp2 = {'udm_wan_speed_monitor_settings': 1,
            'routers': [{'name': '', 'host': '10.0.0.5', 'site': 'b', 'id': 4}, {'name': '', 'host': '10.0.0.5', 'site': 'a', 'id': 5}],
            'plans': {'401': {'down': 100}, '501': {'down': 500}}}
    f.write_text(json.dumps(exp2), encoding='utf-8')
    assert cfg.import_settings(cur2, f)['plans'] == {'101': {'down': 500.0}, '201': {'down': 100.0}}


def test_import_keeps_local_routers(tmp_path):
    import json
    from wanmonitor import config as cfg
    cur = cfg.normalize({'router_next_id': 2, 'routers': [{'name': 'C', 'host': '10.0.0.3', 'id': 1}],
                         'wan_names': {'101': 'C1'}, 'plans': {'101': {'down': 50}}, 'volume_limits': {'101': 5.0}})
    f = tmp_path / 'export.json'
    f.write_text(json.dumps({'udm_wan_speed_monitor_settings': 1, 'wan_names': {'1': 'Haupt'}, 'visible_wans': [1, 2]}), encoding='utf-8')
    r = cfg.import_settings(cur, f)
    assert r['wan_names'] == {'1': 'Haupt', '101': 'C1'} and r['plans'] == {'101': {'down': 50.0}}
    assert r['volume_limits'] == {'101': 5.0} and r['visible_wans'] == []


def test_import_empty_visibility_keeps_local_choice(tmp_path):
    import json
    from wanmonitor import config as cfg
    cur = cfg.normalize({'router_next_id': 2, 'routers': [{'name': 'C', 'host': '10.0.0.3', 'id': 1}], 'visible_wans': [1]})
    f = tmp_path / 'export.json'
    f.write_text(json.dumps({'udm_wan_speed_monitor_settings': 1, 'visible_wans': []}), encoding='utf-8')
    assert cfg.import_settings(cur, f)['visible_wans'] == [1]
    solo = cfg.normalize({'visible_wans': [1]})
    assert cfg.import_settings(solo, f)['visible_wans'] == []


def test_radler_labs_theme_and_bundled_font():
    from wanmonitor import theme as th
    from wanmonitor.paths import APP_DIR
    t = th.builtin('Radler Labs')
    assert t.font == 'Martian Mono' and t.font in th.FONTS
    assert t.radius == 0 and t.color('background') == '#080f18' and t.color('down') == '#3c88fd'
    assert th.contrast_warnings(t) == []
    fonts = APP_DIR / 'wanmonitor' / 'fonts'
    assert (fonts / 'MartianMono-Regular.ttf').is_file() and (fonts / 'MartianMono-Bold.ttf').is_file()
    assert (fonts / 'OFL.txt').is_file()


def test_update_swap_script_waits_without_console_and_retries(tmp_path, monkeypatch):
    import subprocess
    from wanmonitor import updates
    calls = []
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: calls.append((a, k)))
    new = tmp_path / 'udm-wan-speed-monitor-9.9.9.exe.download'
    new.write_bytes(b'x')
    updates.apply_on_exit(new)
    script = new.with_suffix('.cmd').read_bytes().decode('cp850')
    assert 'timeout' not in script            # bricht ohne Konsole sofort ab
    assert script.count('PING.EXE" -n 2 127.0.0.1') == 2 and 'find.exe" " ' in script
    assert 'goto place' in script and 'move /y "%CUR%" "%CUR%.old"' in script
    assert calls and calls[0][1]['stdin'] is subprocess.DEVNULL


def test_prometheus_keeps_full_precision():
    from wanmonitor.exporters import prometheus_text
    text = prometheus_text({'wans': [{'index': 1, 'name': 'WAN', 'down_bps': 912345678, 'up_bps': 0.5, 'active': True,
                                      'period_bytes': 1234567890123}]})
    assert 'udm_wan_download_bps{wan="1",name="WAN"} 912345678\n' in text
    assert 'udm_wan_upload_bps{wan="1",name="WAN"} 0.5\n' in text
    assert 'udm_wan_period_bytes{wan="1",name="WAN"} 1234567890123\n' in text


def test_routers_beyond_non_objects_are_kept():
    from wanmonitor import config as cfg
    raw = {'router_next_id': 10, 'routers': ['kaputt', 7, {'id': 1}, {'id': 2}, {'id': 3}, {'id': 4}, {'id': 5}]}
    assert [r['id'] for r in cfg.normalize(raw)['routers']] == [1, 2, 3, 4]


def test_sum_by_name_keeps_devices_with_the_same_name():
    """Audit 40: zwei Geraete mit gleichem Namen ueberschreiben sich nicht."""
    from wanmonitor.extras import sum_by_name
    clients = [{'name': 'iPhone', 'mac': 'aa', 'v': 3.0}, {'name': 'iPhone', 'mac': 'bb', 'v': 4.0},
               {'name': '', 'mac': 'cc', 'v': 1.0}]
    assert sum_by_name(clients, lambda c: c['v']) == {'iPhone': 7.0, 'cc': 1.0}


def test_nat_kind():
    from wanmonitor.extras import nat_kind
    assert nat_kind('100.64.0.1') == 'cgnat'
    assert nat_kind('100.127.255.254') == 'cgnat'
    assert nat_kind('100.128.0.1') == ''
    assert nat_kind('192.168.178.20') == 'double'
    assert nat_kind('10.0.0.2/24') == 'double'
    assert nat_kind('172.16.5.1') == 'double'
    assert nat_kind('84.150.1.2') == ''
    assert nat_kind('2a02:810d::1') == ''
    assert nat_kind('') == '' and nat_kind('kaputt') == ''
    assert nat_kind('203.0.113.24') == nat_kind('198.51.100.7') == ''   # Beispieladressen der Demo
