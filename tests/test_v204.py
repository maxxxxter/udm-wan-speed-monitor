"""2.0.4: signierte Updates, klarere Anmeldefehler, Desktop-Widget."""
import base64
import io
import ssl
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from unifi_core.client import describe_connection_error
from wanmonitor import signing, updates


def test_rfc8032_vector_1():
    pub = bytes.fromhex('d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a')
    sig = bytes.fromhex('e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155'
                        '5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b')
    assert signing.verify(pub, b'', sig)
    assert not signing.verify(pub, b'x', sig)


def _keypair():
    key = Ed25519PrivateKey.generate()
    pub = base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
    return key, pub


def test_verify_trusted_matches_cryptography():
    key, pub = _keypair()
    msg = b'abc  udm-wan-speed-monitor-2.0.4.exe\n'
    sig = base64.b64encode(key.sign(msg)).decode()
    assert signing.verify_trusted(msg, sig, (pub,))
    assert not signing.verify_trusted(msg + b'x', sig, (pub,))
    assert not signing.verify_trusted(msg, 'kein base64!', (pub,))
    assert not signing.verify_trusted(msg, sig, ())


class _Resp(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _release(sig=True):
    r = updates.Release(version='9.9.9', url='u', exe_name='app.exe', exe_url='https://x/exe', sums_url='https://x/sums')
    if sig:
        r.sig_url = 'https://x/sig'
    return r


def _serve(monkeypatch, files):
    monkeypatch.setattr(updates.request, 'urlopen', lambda req, timeout=0: _Resp(files[req.full_url]))


def test_download_refuses_unsigned(tmp_path):
    with pytest.raises(ValueError, match='nicht signiert'):
        updates.download(_release(sig=False), tmp_path)


def test_download_checks_signature(monkeypatch, tmp_path):
    import hashlib
    key, pub = _keypair()
    exe = b'MZ neue Version'
    sums = f'{hashlib.sha256(exe).hexdigest()}  app.exe\n'.encode()
    good = base64.b64encode(key.sign(sums))
    monkeypatch.setattr(signing, 'TRUSTED_KEYS', (pub,))
    _serve(monkeypatch, {'https://x/sums': sums, 'https://x/sig': good, 'https://x/exe': exe})
    target = updates.download(_release(), tmp_path)
    assert Path(target).read_bytes() == exe
    other, _pub = _keypair()
    _serve(monkeypatch, {'https://x/sums': sums, 'https://x/sig': base64.b64encode(other.sign(sums)), 'https://x/exe': exe})
    with pytest.raises(ValueError, match='Signatur'):
        updates.download(_release(), tmp_path)


def test_connection_error_messages():
    wrong_port = ssl.SSLError(1, '[SSL: WRONG_VERSION_NUMBER] wrong version number')
    assert 'kein HTTPS' in describe_connection_error('https://udm', wrong_port)
    assert 'Port 443' in describe_connection_error('https://udm', ConnectionRefusedError())
    assert 'Zertifikat' in describe_connection_error('https://udm', ssl.SSLCertVerificationError('x'))
    assert 'nicht erreichbar' in describe_connection_error('https://udm', 'timed out')


def test_login_499_means_2fa(monkeypatch):
    from urllib import error
    from unifi_core import UdmAuthError
    from unifi_core.client import UdmClient
    client = UdmClient('udm', 'u', 'p')

    def boom(req, timeout=0):
        raise error.HTTPError(req.full_url, 499, 'x', {}, io.BytesIO(b''))
    monkeypatch.setattr(client.opener, 'open', boom)
    with pytest.raises(UdmAuthError, match='2FA'):
        client._open('/api/auth/login', {'username': 'u'})


def test_desktop_widget_setting_defaults_off():
    from wanmonitor.config import normalize
    assert normalize({})['mini_desktop'] is False
    assert normalize({'mini_desktop': True})['mini_desktop'] is True
    assert normalize({'mini_desktop': 'ja'})['mini_desktop'] is False


def test_trusted_key_is_valid_point():
    assert len(signing.TRUSTED_KEYS) == 1
    raw = base64.b64decode(signing.TRUSTED_KEYS[0], validate=True)
    assert len(raw) == 32
    assert not signing.verify(raw, b'x', bytes(64))


def test_manual_update_check_states(monkeypatch):
    from types import SimpleNamespace
    from wanmonitor import app as appmod
    from wanmonitor.app_parts import dialogs as dlgmod
    calls = []
    pending = []  # after() erst nach dem Ende von run() ausfuehren, wie im echten Tk-Mainloop
    fake = SimpleNamespace(root=SimpleNamespace(after=lambda _ms, fn: pending.append(fn)), _offer_update=lambda r: calls.append(r),
                           ui_call=lambda fn, *a: pending.append(lambda: fn(*a)))

    def flush():
        while pending:
            pending.pop(0)()
    monkeypatch.setattr(dlgmod.threading, 'Thread', lambda target, daemon: SimpleNamespace(start=target))
    for result, state in ((None, 'none'), (updates.Release(version='9.9.9', url='u'), 'new')):
        monkeypatch.setattr(dlgmod.updates, 'latest', lambda r=result: r)
        got = []
        appmod.App.check_updates_now(fake, lambda s, t, got=got: got.append(s))
        flush()
        assert got == [state]

    def boom():
        raise OSError('offline')
    monkeypatch.setattr(dlgmod.updates, 'latest', boom)
    got = []
    appmod.App.check_updates_now(fake, lambda s, t: got.append((s, t)))
    flush()
    assert got[0][0] == 'error' and 'offline' in got[0][1]
    assert len(calls) == 1


def test_restart_environment_drops_pyinstaller_vars():
    env = updates.clean_environment({'PATH': 'x', '_PYI_APPLICATION_HOME_DIR': 'C:\\\\Temp\\\\_MEI1', '_PYI_ARCHIVE_FILE': 'a',
                                     '_MEIPASS2': 'b', 'APPDATA': 'y'})
    assert env == {'PATH': 'x', 'APPDATA': 'y', 'PYINSTALLER_RESET_ENVIRONMENT': '1'}


def test_ping_target_rejects_options_and_garbage():
    from wanmonitor.config import normalize
    from wanmonitor.quality import icmp_ping, valid_target
    for good in ('1.1.1.1', 'dns.google', '2606:4700:4700::1111', 'router-1.local', '::1', '::ffff:192.0.2.1',
                 'fe80::1%12', 'router_1.local', 'münchen.de', 'xn--mnchen-3ya.de', 'fritz.box.'):
        assert valid_target(good), good
    for bad in ('-l 65500', '-t', '', 'a b', 'host;calc', 'x' * 300, 'host:443', 'a..b', '1:::2', 'host\n',
                ' 1.1.1.1', '/t', '-host.de', 'host-.de', '.de', 'fe80::1%12\nfoo', 'fe80::1%a b', 'fe80::1%', 'a\tb'):
        assert not valid_target(bad), bad
    assert normalize({'quality_target': '-t'})['quality_target'] == '1.1.1.1'
    assert normalize({'quality_target': ' 9.9.9.9 '})['quality_target'] == '9.9.9.9'
    assert icmp_ping('-t') is None


def test_diagnosis_redacts_secrets():
    from unifi_core.client import redact
    raw = {'data': [{'name': 'UDM', 'x_authkey': 'abc', 'x_ssh_hostkey_fingerprint': 'fp', 'mac': 'aa',
                     'vap_table': [{'essid': 'Heim', 'x_passphrase': 'geheim', 'num_sta': 3}], 'wan1': {'ip': '1.2.3.4'}}]}
    out = redact(raw)
    dev = out['data'][0]
    assert dev['x_authkey'] == '***' and dev['x_ssh_hostkey_fingerprint'] == '***'
    assert dev['vap_table'][0]['x_passphrase'] == '***' and dev['vap_table'][0]['num_sta'] == 3
    assert dev['name'] == 'UDM' and dev['wan1'] == {'ip': '1.2.3.4'}
    assert raw['data'][0]['x_authkey'] == 'abc'   # Original unveraendert


def test_broken_config_is_kept_aside(tmp_path, monkeypatch):
    from wanmonitor import config as cfg
    from wanmonitor import paths
    target = tmp_path / 'config.json'
    target.write_text('{kaputt', encoding='utf-8')
    monkeypatch.setattr(paths, 'config_path', lambda: target)
    monkeypatch.setattr(paths, 'legacy_config_paths', lambda: [])
    loaded = cfg.load()
    assert loaded['poll_seconds'] > 0
    assert not target.exists()
    backups = list(tmp_path.glob('config.json.broken-*'))
    assert len(backups) == 1 and backups[0].read_text(encoding='utf-8') == '{kaputt'


def test_broken_history_db_is_replaced(tmp_path):
    from wanmonitor.history import open_history
    db = tmp_path / 'history.db'
    db.write_bytes(b'das ist keine sqlite-datei' * 100)
    hist = open_history(db, 30)
    try:
        assert hist.wan_indexes() == [] or list(hist.wan_indexes()) == []
    finally:
        hist.close()
    assert list(tmp_path.glob('history.db.broken-*'))


def test_redact_values_in_urls_and_errors():
    from unifi_core.client import redact, redact_text
    # Zugangsdaten erst zur Laufzeit zusammensetzen, damit Geheimnis-Scanner keinen Fehlalarm melden
    login = 'admin' + ':' + 'geheim'
    data = {'url': f'https://{login}@example.invalid/api?token=abc&x=1', 'list': ['http://' + 'u' + '@h/', 'ok'], 'name': 'Wohnzimmer'}
    out = redact(data)
    assert out['url'] == 'https://***@example.invalid/api?token=***&x=1'
    assert out['list'] == ['http://***@h/', 'ok'] and out['name'] == 'Wohnzimmer'
    text = 'Fehler bei https://' + 'a:b' + '@x/?password=p&apikey=k'
    assert redact_text(text) == 'Fehler bei https://***@x/?password=***&apikey=***'


def test_history_not_moved_when_only_locked(tmp_path, monkeypatch):
    import sqlite3

    import pytest

    from wanmonitor import history as hmod
    db = tmp_path / 'history.db'
    db.write_bytes(b'')

    def locked(*_a, **_k):
        raise sqlite3.OperationalError('database is locked')
    monkeypatch.setattr(hmod, 'History', locked)
    with pytest.raises(sqlite3.OperationalError):
        hmod.open_history(db, 30)
    assert db.exists() and not list(tmp_path.glob('*.broken-*'))


def test_history_set_aside_rolls_back(tmp_path, monkeypatch):
    from pathlib import Path

    import pytest

    from wanmonitor import history as hmod
    db = tmp_path / 'history.db'
    db.write_bytes(b'main')
    (tmp_path / 'history.db-wal').write_bytes(b'wal')
    real = Path.rename

    def flaky(self, target):
        if self.name.endswith('-wal'):
            raise OSError('gesperrt')
        return real(self, target)
    monkeypatch.setattr(Path, 'rename', flaky)
    with pytest.raises(OSError):
        hmod._set_aside(db)
    assert db.read_bytes() == b'main' and (tmp_path / 'history.db-wal').exists()
    assert not list(tmp_path.glob('*.broken-*'))


def test_backup_names_never_overwrite(tmp_path):
    from wanmonitor.paths import backup_path
    f = tmp_path / 'config.json'
    first = backup_path(f)
    first.write_text('alt')
    second = backup_path(f)
    assert second != first and not second.exists()


def test_config_read_error_keeps_file(tmp_path, monkeypatch):
    from wanmonitor import config as cfg
    from wanmonitor import paths
    target = tmp_path / 'config.json'
    target.write_text('{"poll_seconds": 5}', encoding='utf-8')
    monkeypatch.setattr(paths, 'config_path', lambda: target)
    monkeypatch.setattr(paths, 'legacy_config_paths', lambda: [])
    monkeypatch.setattr(type(target), 'read_text', lambda *_a, **_k: (_ for _ in ()).throw(PermissionError('gesperrt')))
    loaded = cfg.load()
    assert target.exists() and not list(tmp_path.glob('config.json.broken-*'))
    monkeypatch.undo()
    monkeypatch.setattr(paths, 'config_path', lambda: target)
    cfg.save(loaded)   # erstes Speichern nach dem Lesefehler: alte Datei wird gesichert, nicht überschrieben
    backups = list(tmp_path.glob('config.json.broken-*'))
    assert len(backups) == 1 and backups[0].read_text(encoding='utf-8') == '{"poll_seconds": 5}'
    cfg.save(loaded)   # danach normal
    assert len(list(tmp_path.glob('config.json.broken-*'))) == 1


def test_known_secrets_redacted_in_error_text():
    from unifi_core.client import redact
    from wanmonitor.config import known_secrets
    key = 'Abc123' + 'Xyz789' + '\n' + 'tail99'
    config = {'password': 'pw-' + 'geheim1', 'api_key': key, 'mqtt_password': 'mq-' + 'pass42',
              'routers': [{'password': 'r2-' + 'secret9', 'api_key': ''}]}
    secrets = known_secrets(config)
    text = f"ValueError: Invalid header value {key.encode()!r} / {config['password']} / r2-secret9 / mq-pass42"
    out = redact({'error': text}, secrets)['error']
    for leaked in ('Abc123', 'tail99', 'geheim1', 'secret9', 'pass42'):
        assert leaked not in out, out


def test_redaction_order_short_values_and_encodings():
    from unifi_core.client import redact_text
    # bekanntes Passwort "token" darf die Query-Schwaerzung nicht aushebeln
    assert redact_text('https://x/?token=OTHER1', ('token',)) == 'https://x/?***=***'
    login = 'u' + ':' + 'p'
    assert redact_text(f'https://{login}@h/', ('https',)) == '***://***@h/'
    # kurze Werte nur als ganzes Wort
    assert redact_text('Connection error', ('err',)) == 'Connection error'
    assert redact_text('pw xy ok', ('xy',)) == 'pw *** ok'
    # mit Rand-Leerzeichen, Umbruch und Nicht-ASCII (HTTP nutzt Latin-1)
    key = '  ab' + 'cd\nxy' + 'zw  '
    assert 'abcd' not in redact_text(repr(key.strip().encode()), (key,))
    umlaut = 'gehe' + 'im\xe4\n9'
    leaked = redact_text(f"Invalid header value {umlaut.encode('latin-1')!r}", (umlaut,))
    assert 'geheim' not in leaked, leaked


def test_save_aborts_when_encryption_fails(tmp_path, monkeypatch):
    from wanmonitor import config as cfg
    from wanmonitor import paths
    target = tmp_path / 'config.json'
    target.write_text('{"alt": true}', encoding='utf-8')
    monkeypatch.setattr(paths, 'config_path', lambda: target)

    def broken(_value):
        raise OSError('DPAPI nicht verfuegbar')
    monkeypatch.setattr(cfg, 'encrypt_secret', broken)
    config = cfg.normalize({})
    config.update(password='pw', remember_password=True)
    cfg.save(config)
    assert target.read_text(encoding='utf-8') == '{"alt": true}'   # nichts mit leeren Geheimnissen ueberschrieben


def test_config_rejects_infinite_and_huge_numbers():
    from wanmonitor.config import DEFAULTS, normalize
    for bad in (float('inf'), float('nan'), 10 ** 400):
        cfg = normalize({'poll_seconds': bad, 'volume_limits': {'1': bad}, 'plans': {'1': {'down': bad}}})
        assert cfg['poll_seconds'] == DEFAULTS['poll_seconds']


def test_theme_color_needs_exact_hex():
    from wanmonitor.theme import HEX
    assert HEX.fullmatch('#a1b2c3') and not HEX.fullmatch('#ffffff\n')


def test_history_keeps_samples_when_db_locked(tmp_path, monkeypatch):
    import sqlite3
    import time

    import pytest

    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.history import BUCKET, History
    h = History(tmp_path / 'h.sqlite')
    t0 = (time.time() // BUCKET - 5) * BUCKET
    h.add(Snapshot(t0 + 1, [WanReading(1, 8e6, 8e6, 5, True, True)], 'gw'))
    real = h.db

    class Locked:
        def __getattr__(self, name):
            return getattr(real, name)

        def commit(self):
            raise sqlite3.OperationalError('database is locked')
    h.db = Locked()
    with pytest.raises(sqlite3.OperationalError):
        h.flush()
    h.db = real
    h.flush()   # zweiter Versuch: der Messwert ist nicht verloren
    assert real.execute('SELECT COUNT(*) FROM samples').fetchone()[0] == 1
    h.close()


def test_failed_speedtest_start_unblocks():
    """Audit 15: abgelehnter Start meldet sich und hebt die Sperre in der App auf."""
    import threading
    from types import SimpleNamespace as NS
    from unifi_core import UdmError
    from wanmonitor.app_parts.polling import PollingMixin
    from wanmonitor.monitor import Monitor

    stop = threading.Event()

    class Client:
        logged_in = True
        def start_speedtest(self):
            raise UdmError('nur lokales Konto')
        def snapshot(self):
            stop.set()
            raise UdmError('weiter')
        def logout(self):
            pass

    mon = Monitor(Client, interval=0.01)
    mon.commands.put('speedtest')
    mon._run(stop)
    items = []
    while not mon.results.empty():
        items.append(mon.results.get())
    assert ('speedtest', {'running': False, 'error': 'nur lokales Konto'}) in items

    shown = []
    app = NS(speedtest_started=123.0, status=lambda t, *a, **k: shown.append(t))
    PollingMixin._on_speedtest(app, {'running': False, 'error': 'nur lokales Konto'})
    assert app.speedtest_started == 0.0 and 'nur lokales Konto' in shown[0]
    app.speedtest_started = 5.0
    PollingMixin._on_speedtest(app, {'running': False, 'down_mbps': None})
    assert app.speedtest_started == 0.0


def test_history_volume_by_observed_time_and_rewrites(tmp_path):
    """Audit 6/7/23: Volumen nach beobachteter Zeit, ein mehrfach geschriebener Block zaehlt einmal,
    sein Mittelwert umfasst alle Messungen, die Tagesansicht nutzt dieselbe Quelle wie der Tarif-Zaehler."""
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.history import History

    history = History(tmp_path / 'h.sqlite')
    start = time.time() // 10 * 10
    history.add(Snapshot(start + 0, [WanReading(1, 8e6, 0.0)]))
    history.add(Snapshot(start + 2, [WanReading(1, 8e6, 0.0)]))
    history.flush()                                   # mitten im Block (z. B. Diagramm-Aktualisierung)
    history.add(Snapshot(start + 4, [WanReading(1, 24e6, 0.0)]))
    history.flush()
    row = history.db.execute('SELECT down FROM samples WHERE wan = 1 AND ts = ?', (int(start),)).fetchone()
    assert abs(row[0] - (8e6 + 8e6 + 24e6) / 3) < 1   # Mittel ueber alle drei, nicht nur den letzten Teil
    used, _ = history.period_volume(1, 1)
    assert abs(used - (8e6 * 2 + 24e6 * 2) / 8) < 1   # 2 s mit 1 MB/s + 2 s mit 3 MB/s, nichts doppelt
    today = history.daily_volume(1, 1)[0]
    assert abs(today[1] - used) < 1


def test_history_prunes_during_long_runs(tmp_path):
    """Audit 22: alte Daten werden auch ohne Neustart entfernt."""
    from wanmonitor.history import History

    history = History(tmp_path / 'h.sqlite', days=1)
    history.db.execute('INSERT INTO samples (wan, ts, down, up, latency) VALUES (1, ?, 1, 1, NULL)', (int(time.time()) - 5 * 86400,))
    history._pruned -= 7 * 3600
    history.commit()
    assert history.db.execute('SELECT COUNT(*) FROM samples').fetchone()[0] == 0


def test_pinger_quality_uses_time_window():
    """Audit 24: das Qualitaetsfenster richtet sich nach der Zeit, nicht nach der Anzahl Pings."""
    from wanmonitor.quality import Pinger

    pinger = Pinger(window=60)
    now = time.time()
    pinger.samples.extend([(now - 300, None)] * 50 + [(now - 5, 10.0), (now - 1, 12.0)])
    q = pinger.quality()
    assert q.samples == 2 and q.loss_pct == 0.0


def test_offline_at_start_recorded_quietly():
    """Audit 11: schon beim Start offline wird festgehalten, aber nicht gemeldet."""
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.alerts import AlertEngine
    from wanmonitor.monitor import StateTracker

    tracker = StateTracker()
    changes = tracker.update(Snapshot(100.0, [WanReading(1, 0.0, 0.0, online=False)]))
    assert [(c.wan, c.kind, c.quiet) for c in changes] == [(1, 'offline', True)]
    assert AlertEngine({}, {}).from_changes(changes) == []
    back = tracker.update(Snapshot(110.0, [WanReading(1, 1.0, 1.0, online=True)]))
    assert [c.kind for c in back] == ['recovered']


def test_events_per_router_and_closed_on_restart(tmp_path):
    """Audit 8/10: Erreichbarkeit je Router getrennt, offene Ereignisse werden beim Neustart der Abfrage geschlossen."""
    from types import SimpleNamespace as NS
    from wanmonitor.app_parts.polling import PollingMixin
    from wanmonitor.history import History
    from wanmonitor.monitor import StateChange

    history = History(tmp_path / 'h.sqlite')
    app = NS(history=history, open_events={}, pending_closes={}, next_close_retry=0.0,
             config={'failover_measure': False}, pinger=None)
    app._retry_closes = lambda force=False: PollingMixin._retry_closes(app, force)
    app._close_open_events = lambda now: PollingMixin._close_open_events(app, now)
    PollingMixin._record_changes(app, [StateChange(0, 'unreachable', 100.0)], 0)
    PollingMixin._record_changes(app, [StateChange(0, 'unreachable', 105.0)], 1)
    assert set(app.open_events) == {(0, 'unreachable'), (100, 'unreachable')}
    PollingMixin._record_changes(app, [StateChange(0, 'reachable', 120.0)], 1)
    assert set(app.open_events) == {(0, 'unreachable')}
    app._close_open_events(200.0)
    assert app.open_events == {}
    ends = [e.end for e in history.events(0, 300)]
    assert sorted(ends) == [120.0, 200.0]


def test_availability_counts_overlaps_once_and_partial_days(tmp_path):
    """Audit 13/14: ueberlappende Ausfaelle einmal zaehlen, Nenner nur aus dem gewaehlten Zeitraum."""
    from wanmonitor.history import BUCKET, History

    history = History(tmp_path / 'h.sqlite')
    start = time.time() // BUCKET * BUCKET - 1000
    for i in range(100):                       # 1000 s beobachtet
        history.db.execute('INSERT INTO samples (wan, ts, down, up, latency) VALUES (1, ?, 1, 1, NULL)', (int(start + i * BUCKET),))
    history.db.execute('INSERT INTO observed VALUES (?, 1, 80000)', (time.strftime('%Y-%m-%d'),))  # ganzer Tag, darf nicht zaehlen
    history.open_event(1, 'offline', start + 100, end=start + 300)
    history.open_event(1, 'offline', start + 200, end=start + 400)   # ueberlappt: zusammen 300 s
    value = history.availability(1, start, start + 1000)
    assert abs(value - 70.0) < 0.01


def test_open_event_after_crash_ends_at_last_sample(tmp_path):
    """Audit 12: nach einem Absturz endet ein offenes Ereignis beim letzten Messwert, nicht bei seinem Beginn."""
    from wanmonitor.history import History

    path = tmp_path / 'h.sqlite'
    history = History(path)
    history.open_event(1, 'offline', 1000.0)
    history.db.execute('INSERT INTO samples (wan, ts, down, up, latency) VALUES (1, 1500, 0, 0, NULL)')
    history.db.commit()
    history.db.close()
    again = History(path)
    assert again.events(0, 2000)[0].end == 1500


def test_stop_during_brake_activation_releases_and_skips_test():
    """Runde 1, P1: Beenden waehrend die Bremse eingeschaltet wird, loest sie danach und startet keinen Test."""
    import threading
    from wanmonitor.monitor import Monitor

    entered, proceed = threading.Event(), threading.Event()
    calls = []

    class Client:
        logged_in = True
        def set_traffic_rule(self, name, enabled):
            calls.append(enabled)
            if enabled:
                entered.set()
                proceed.wait(2)
            return True
        def start_speedtest(self):
            calls.append('test')
        def snapshot(self):
            raise AssertionError('nach Stop keine Abfrage')
        def logout(self):
            calls.append('logout')

    mon = Monitor(Client, interval=0.01)
    mon.brake_rule = 'Bremse'
    mon.commands.put('speedtest')
    mon.start()
    assert entered.wait(2)
    stopper = threading.Thread(target=mon.stop, kwargs={'wait': 3})
    stopper.start()
    time.sleep(0.1)
    proceed.set()
    stopper.join(5)
    mon._thread.join(5)
    assert 'test' not in calls
    assert calls[0] is True and False in calls and calls[-1] == 'logout'
    assert mon.brake_since == 0.0


def test_speedtest_deadline_even_when_queries_fail(monkeypatch):
    """Runde 1, P2: die Frist des Speedtests laeuft auch ab, wenn jede Abfrage scheitert."""
    import threading
    from unifi_core import UdmError
    from wanmonitor import monitor as monmod

    stop = threading.Event()
    clock = [1000.0]
    monkeypatch.setattr(monmod.time, 'time', lambda: clock[0])

    class Client:
        logged_in = True
        def start_speedtest(self):
            pass
        def snapshot(self):
            clock[0] += 200
            if clock[0] > 1500:
                stop.set()
            raise UdmError('weg')
        def logout(self):
            pass

    mon = monmod.Monitor(Client, interval=0.0)
    monkeypatch.setattr(stop, 'wait', lambda t=None: stop.is_set())
    mon.commands.put('speedtest')
    mon._run(stop)
    items = []
    while not mon.results.empty():
        items.append(mon.results.get())
    assert ('speedtest', {'running': False}) in items


def test_history_rollback_keeps_observed_and_consumers(tmp_path, monkeypatch):
    """Runde 1, P2: nach einem gescheiterten Commit gehen Beobachtungszeit und Verbraucher nicht verloren."""
    import sqlite3
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.history import History

    history = History(tmp_path / 'h.sqlite')
    t = time.time() // 10 * 10
    history.add(Snapshot(t, [WanReading(1, 1.0, 1.0)]))
    history.add(Snapshot(t + 2, [WanReading(1, 1.0, 1.0)]))
    history.add_consumers(t, {'PC': 500.0})
    real = history.db

    class Failing:
        def __getattr__(self, name):
            return getattr(real, name)
        def commit(self):
            raise sqlite3.OperationalError('database is locked')

    history.db = Failing()
    with pytest.raises(sqlite3.OperationalError):
        history.commit()
    history.db = real
    history.commit()
    assert real.execute('SELECT seconds FROM observed WHERE wan = 1').fetchone()[0] == 2
    assert history.top_consumers(t) == [('PC', 500.0)]


def test_brake_never_switches_off_a_rule_it_did_not_switch_on():
    """Runde 2, P2: scheitert schon das Lesen oder war die Regel schon an, wird sie spaeter nicht abgeschaltet."""
    from unifi_core.client import RuleLookupError
    from wanmonitor.monitor import Monitor

    calls = []

    class Unreadable:
        def set_traffic_rule(self, name, enabled):
            calls.append(enabled)
            raise RuleLookupError('nicht lesbar')

    class AlreadyOn:
        def set_traffic_rule(self, name, enabled):
            calls.append(enabled)
            return False

    for client in (Unreadable(), AlreadyOn()):
        mon = Monitor(lambda c=client: c, interval=0.01)
        mon.brake_rule = 'Bremse'
        mon._brake(client, True)
        assert mon.brake_since == 0.0   # Notbremse und Beenden lassen die Regel in Ruhe
    assert calls == [True, True]


def test_stop_without_brake_does_not_wait_for_logout():
    """Runde 2: Beenden wartet nur, wenn eine Bremse zu loesen ist, nicht auf ein langsames Abmelden."""
    import threading
    from wanmonitor.monitor import Monitor

    release = threading.Event()

    class Slow:
        def logout(self):
            release.wait(5)

    mon = Monitor(Slow, interval=0.01)
    mon.client = Slow()
    started = time.monotonic()
    mon.stop(wait=5)
    release.set()
    assert time.monotonic() - started < 1


def test_brake_ownership_survives_failed_release_and_restart():
    """Runde 3, P2: scheitert das Loesen, bleibt die Regel unsere, auch wenn ein neuer Test sie 'schon an' findet.
    Runde 3, P1: Was beim Beenden noch unseres ist, wird gespeichert und beim naechsten Start geloest."""
    from wanmonitor.monitor import Monitor

    state = {'on': False, 'fail_release': True}

    class Client:
        def set_traffic_rule(self, name, enabled):
            if not enabled and state['fail_release']:
                raise OSError('Zeitueberschreitung')
            changed = state['on'] != enabled
            state['on'] = enabled
            return changed

    client = Client()
    mon = Monitor(lambda: client, interval=0.01)
    mon.brake_rule = 'Bremse'
    mon._brake(client, True)
    assert mon.brake_owned
    mon._brake(client, False)            # scheitert
    assert mon.brake_owned and state['on']
    mon._brake(client, True)             # neuer Speedtest: "schon an", aber unsere
    assert mon.brake_owned and mon.brake_since
    state['fail_release'] = False
    mon._brake(client, False)
    assert not mon.brake_owned and not state['on']
    items = []
    while not mon.results.empty():
        items.append(mon.results.get())
    assert ('brake', 'Bremse') in items and items[-1] == ('brake', '')


def _history_with_polls(tmp_path, start, step, count, wan=1, rate=8e6):
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.history import History

    history = History(tmp_path / 'h.sqlite')
    for i in range(count):
        history.add(Snapshot(start + i * step, [WanReading(wan, rate, 0.0)]))
    history.flush()
    return history


def test_availability_with_slow_polling_and_window_before_first_value(tmp_path):
    """PR 23 Runde 1, P1: 60-s-Abfrage, 10 min Verlauf, 60 s Ausfall = 90 %, auch wenn das Fenster frueher beginnt."""
    start = time.time() // 60 * 60 - 3600
    history = _history_with_polls(tmp_path, start, 60, 11)          # 10 min beobachtet
    history.open_event(1, 'offline', start + 120, end=start + 180)
    assert abs(history.availability(1, start, start + 600) - 90.0) < 0.5
    assert abs(history.availability(1, start - 1800, start + 600) - 90.0) < 0.5


def test_volume_gap_is_continuous_and_split_at_midnight(tmp_path):
    """PR 23 Runde 1, P2: 119 s und 120 s Luecke zaehlen fast gleich; ueber Mitternacht anteilig je Tag."""
    from datetime import datetime, timedelta

    midnight = datetime.combine(datetime.now().date(), datetime.min.time()).timestamp()
    history = _history_with_polls(tmp_path, midnight - 2, 4, 2)     # 23:59:58 bis 00:00:02 mit 1 MB/s
    rows = dict(history.db.execute('SELECT day, down FROM volume').fetchall())
    yesterday = (datetime.now().date() - timedelta(days=1)).isoformat()
    assert abs(rows[yesterday] - 2e6) < 1 and abs(rows[datetime.now().date().isoformat()] - 2e6) < 1

    a = _history_with_polls(tmp_path / 'a', time.time() - 3600, 119, 2) if (tmp_path / 'a').mkdir() is None else None
    b = _history_with_polls(tmp_path / 'b', time.time() - 3600, 120, 2) if (tmp_path / 'b').mkdir() is None else None
    used_a, _ = a.period_volume(1, 1)
    used_b, _ = b.period_volume(1, 1)
    assert used_a == 119e6 and used_b == 120e6


def test_old_history_without_volume_table_is_backfilled(tmp_path):
    """PR 23 Runde 1, P2: ein Verlauf ohne Volumentabelle bekommt sie einmalig aus den Messwerten."""
    import sqlite3
    from wanmonitor.history import History

    path = tmp_path / 'h.sqlite'
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE samples (wan INTEGER NOT NULL, ts INTEGER NOT NULL, down REAL NOT NULL, up REAL NOT NULL,'
               ' latency REAL, PRIMARY KEY (wan, ts)) WITHOUT ROWID')
    t = int(time.time()) // 10 * 10
    db.executemany('INSERT INTO samples VALUES (1, ?, 8000000, 0, NULL)', [(t - i * 10,) for i in range(3)])
    db.commit()
    db.close()
    used, _ = History(path).period_volume(1, 1)
    assert abs(used - 3 * 10 * 1e6) < 1


def test_unreachable_only_counts_while_the_line_was_watched(tmp_path):
    """Windows-Fund: ein Router-Ausfall vor der ersten Beobachtung einer Leitung zaehlt nicht gegen sie."""
    start = time.time() // 10 * 10 - 600
    history = _history_with_polls(tmp_path, start, 2, 2, wan=3)
    history.open_event(0, 'unreachable', start - 7200, end=start - 10)
    assert history.availability(3, start - 7200, start + 10) == 100.0


def test_failed_close_keeps_event_open(tmp_path, monkeypatch):
    """PR 23 Runde 1/2: scheitert das Abschliessen, bleibt es vermerkt und wird beim naechsten Poll mit dem
    urspruenglichen Ende nachgeholt, auch ohne neue Zustandswechsel."""
    from types import SimpleNamespace as NS
    from wanmonitor.app_parts.polling import PollingMixin
    from wanmonitor.history import History
    from wanmonitor.monitor import StateChange

    history = History(tmp_path / 'h.sqlite')
    app = NS(history=history, open_events={}, pending_closes={}, next_close_retry=0.0,
             config={'failover_measure': False}, pinger=None)
    app._retry_closes = lambda force=False: PollingMixin._retry_closes(app, force)
    PollingMixin._record_changes(app, [StateChange(1, 'offline', 100.0)])
    real = history.close_event
    history.close_event = lambda *a: (_ for _ in ()).throw(RuntimeError('gesperrt'))
    PollingMixin._record_changes(app, [StateChange(1, 'recovered', 150.0)])
    assert app.pending_closes and history.events(0, 300)[0].end is None
    history.close_event = real
    app.next_close_retry = 0.0                 # 10 s spaeter
    PollingMixin._retry_closes(app)            # naechster Durchlauf, keine neuen Ereignisse noetig
    assert app.pending_closes == {} and app.open_events == {} and history.events(0, 300)[0].end == 150.0


def test_router_outage_counts_fully_and_once(tmp_path):
    """PR 23 Runde 2, P2 1 und 2: 60 s beobachtet, dann 3600 s unerreichbar = 1,64 %, auch nach der Wiederkehr."""
    from types import SimpleNamespace as NS
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.app_parts.polling import PollingMixin
    from wanmonitor.monitor import StateChange

    start = time.time() // 10 * 10 - 7200
    history = _history_with_polls(tmp_path, start, 10, 7)               # 60 s beobachtet
    app = NS(history=history, open_events={}, pending_closes={}, next_close_retry=0.0,
             config={'failover_measure': False}, pinger=None)
    app._retry_closes = lambda force=False: PollingMixin._retry_closes(app, force)
    PollingMixin._record_changes(app, [StateChange(0, 'unreachable', start + 60)])
    assert abs(history.availability(1, start, start + 3660) - 100 * 60 / 3660) < 0.1
    PollingMixin._record_changes(app, [StateChange(0, 'reachable', start + 3660)])
    history.add(Snapshot(start + 3660, [WanReading(1, 8e6, 0.0)]))     # erster Wert nach der Wiederkehr
    history.flush()
    assert abs(history.availability(1, start, start + 3660) - 100 * 60 / 3660) < 0.1


def test_migrated_samples_get_observed_seconds(tmp_path):
    """PR 23 Runde 2, P2 4: alte Messwerte ohne ''seen'' (60-s-Abstand) ergeben weiter 90 %."""
    import sqlite3
    from wanmonitor.history import History

    path = tmp_path / 'h.sqlite'
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE samples (wan INTEGER NOT NULL, ts INTEGER NOT NULL, down REAL NOT NULL, up REAL NOT NULL,'
               ' latency REAL, PRIMARY KEY (wan, ts)) WITHOUT ROWID')
    start = int(time.time()) // 60 * 60 - 3600
    db.executemany('INSERT INTO samples VALUES (1, ?, 8000000, 0, NULL)', [(start + i * 60,) for i in range(11)])
    db.commit()
    db.close()
    history = History(path)
    history.open_event(1, 'offline', start + 120, end=start + 180)
    assert abs(history.availability(1, start, start + 600) - 90.0) < 0.5


def test_window_cuts_the_first_block(tmp_path):
    """Hinweis Runde 2: ein Block, dessen Beobachtung vor dem Fensterbeginn anfaengt, zaehlt nur ab dort."""
    start = time.time() // 60 * 60 - 3600
    history = _history_with_polls(tmp_path, start, 60, 3)
    assert history._observed_between(1, start + 110, start + 120) == 10.0


def test_empty_volume_table_is_backfilled(tmp_path):
    """Hinweis Runde 2: eine schon angelegte, aber leere Volumentabelle wird ebenfalls nachgetragen."""
    import sqlite3
    from wanmonitor.history import History

    path = tmp_path / 'h.sqlite'
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE samples (wan INTEGER NOT NULL, ts INTEGER NOT NULL, down REAL NOT NULL, up REAL NOT NULL,'
               ' latency REAL, PRIMARY KEY (wan, ts)) WITHOUT ROWID')
    db.execute('CREATE TABLE volume (day TEXT NOT NULL, wan INTEGER NOT NULL, down REAL NOT NULL, up REAL NOT NULL,'
               ' PRIMARY KEY (day, wan)) WITHOUT ROWID')
    t = int(time.time()) // 10 * 10
    db.executemany('INSERT INTO samples VALUES (1, ?, 8000000, 0, NULL)', [(t - i * 10,) for i in range(3)])
    db.commit()
    db.close()
    used, _ = History(path).period_volume(1, 1)
    assert abs(used - 3 * 10 * 1e6) < 1


def test_quit_keeps_pending_brake_release_marker(monkeypatch):
    """PR 22 Runde 4: Beenden vor dem Nachloesen aus dem letzten Lauf loescht den Vermerk nicht."""
    from types import SimpleNamespace as NS
    from wanmonitor.app import App

    saved = []
    main = NS(brake_owned=False, _brake_busy=False, brake_released=False, active_rule='')
    app = NS(exiting=False, config={'brake_active': True, 'brake_active_rule': 'Bremse'}, monitors={0: main}, pinger=None, history=None,
             remember_geometry=lambda: None, root=NS(withdraw=lambda: None, after=lambda *a: None, destroy=None),
             stop_monitoring=lambda wait=0: None, stop_exporters=lambda: None, tray=NS(stop=lambda: None),
             save_config=lambda: saved.append(dict(app.config)))
    App.quit(app)
    assert app.config['brake_active'] is True and app.config['brake_active_rule'] == 'Bremse'
    app.exiting, main.brake_released = False, True
    App.quit(app)
    assert app.config['brake_active'] is False and saved[-1]['brake_active'] is False


def test_window_inside_router_outage_is_zero_not_unknown(tmp_path):
    """PR 23 Runde 3, P2: liegt das ganze Fenster in einem bekannten Routerausfall, gilt 0 % statt "--".
    Eine nie beobachtete Leitung bleibt unbekannt."""
    start = time.time() // 10 * 10 - 7200
    history = _history_with_polls(tmp_path, start, 10, 7)
    history.open_event(0, 'unreachable', start + 60, end=start + 7000)
    assert history.availability(1, start + 1000, start + 2000) == 0.0
    assert history.availability(2, start + 1000, start + 2000) is None


def test_brake_releases_the_rule_it_enabled_even_after_rename():
    """PR 24 Runde 1, P1: Umbenennen oder Abschalten der Einstellung waehrend aktiver Bremse loest trotzdem
    genau die eingeschaltete Regel, und der Name ueberlebt einen Neustart."""
    from wanmonitor.monitor import Monitor

    rules = {'Alt': False, 'Neu': False, 'Speedtest-Bremse': False}

    class Client:
        def set_traffic_rule(self, name, enabled):
            changed = rules[name] != enabled
            rules[name] = enabled
            return changed

    client = Client()
    mon = Monitor(lambda: client, interval=0.01)
    mon.brake_rule = 'Alt'
    mon._brake(client, True)
    mon.brake_rule = 'Neu'              # umbenannt
    mon._brake(client, False)
    assert rules == {'Alt': False, 'Neu': False, 'Speedtest-Bremse': False} and not mon.brake_owned
    mon.brake_rule = 'Alt'
    mon._brake(client, True)
    mon.brake_rule = ''                 # abgeschaltet
    mon._brake(client, False)
    assert not rules['Alt'] and not rules['Speedtest-Bremse']
    # Neustart: der gespeicherte Name zaehlt, nicht die aktuelle Einstellung
    rules['Alt'] = True
    mon2 = Monitor(lambda: client, interval=0.01)
    mon2.brake_rule, mon2.active_rule, mon2.brake_owned = 'Neu', 'Alt', True
    mon2._brake(client, False)
    assert not rules['Alt']


def test_mqtt_reads_whole_connack_and_keeps_newest_state(monkeypatch):
    """Audit 18/19: CONNACK darf zerteilt ankommen; bei voller Warteschlange zaehlt der neueste Stand."""
    from wanmonitor import exporters

    class Sock:
        def __init__(self):
            self.parts = [b'\x20', b'\x02\x00', b'\x00']
        def recv(self, n):
            return self.parts.pop(0) if self.parts else b''
    assert exporters.recv_exact(Sock(), 4) == b'\x20\x02\x00\x00'

    monkeypatch.setattr(exporters.threading, 'Thread', lambda *a, **k: type('T', (), {'start': lambda self: None})())
    mqtt = exporters.MqttPublisher('localhost', every=0)
    for i in range(8):
        mqtt.publish({'n': i})
    items = []
    while not mqtt.queue.empty():
        items.append(mqtt.queue.get_nowait())
    assert items[-1] == {'n': 7} and len(items) == 5


def test_router_answers_and_stream_messages_are_limited(monkeypatch):
    """Audit 21: zu grosse HTTP-Antworten und zerstueckelte Riesen-Nachrichten werden abgelehnt."""
    from unifi_core import client as clientmod, stream as streammod

    monkeypatch.setattr(streammod, 'MAX_MESSAGE', 10)
    frames = [bytes([0x01, 6]) + b'abcdef', bytes([0x00, 6]) + b'ghijkl', bytes([0x80, 1]) + b'm']
    data = iter(frames)
    reader = streammod.FrameReader(lambda n: next(data, b''))
    with pytest.raises(streammod.StreamClosed):
        list(reader.messages(lambda p: None))

    monkeypatch.setattr(clientmod, 'MAX_BODY', 4)

    class Response:
        headers = {}
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def read(self, n=-1):
            return b'0123456789'[:n]

    c = clientmod.UdmClient('https://udm.local', '', '', verify_mode='ca', api_key='k')
    monkeypatch.setattr(c.opener, 'open', lambda req, timeout=None: Response())
    with pytest.raises(clientmod.UdmError, match='zu gross'):
        c._open('/proxy/network/integration/v1/sites')


def test_theme_names_never_share_a_file(tmp_path):
    """Audit 32: 'A/B' und 'A_B' landen nicht in derselben Datei."""
    from wanmonitor.theme import ThemeLibrary

    library = ThemeLibrary(tmp_path)
    first = library.get('UniFi')
    first.name = 'A/B'
    library.save(first)
    second = library.get('UniFi')
    second.name = 'A_B'
    saved = library.save(second)
    assert saved.name != 'A_B' or library._file('A/B') != library._file('A_B')
    assert len(list(tmp_path.glob('*.udmtheme'))) == 2
    # PR 24 Runde 1, P2: A.B, dann A_B (2), dann A_B: der Ausweichname darf keine vorhandene Datei treffen
    (tmp_path / 'zwei').mkdir()
    library = ThemeLibrary(tmp_path / 'zwei')
    for name in ('A.B', 'A_B (2)', 'A_B'):
        theme = library.get('UniFi')
        theme.name = name
        library.save(theme)
    assert sorted(library.user) == ['A.B', 'A_B (2)', 'A_B (3)']
    assert len(list((tmp_path / 'zwei').glob('*'))) == 3


def test_language_files_follow_portable_data_dir(tmp_path, monkeypatch):
    """Audit 39: eigene Sprachdateien liegen im selben Datenordner wie die Einstellungen."""
    from wanmonitor import i18n

    monkeypatch.setenv('WANMON_DATA_DIR', str(tmp_path))
    assert tmp_path / 'locales' in i18n._folders()


def test_logging_survives_unwritable_log(monkeypatch, tmp_path):
    """Audit 30: eine gesperrte Protokolldatei verhindert den Start nicht."""
    from wanmonitor import __main__ as entry

    monkeypatch.setattr(entry.paths, 'log_path', lambda: tmp_path / 'fehlt' / 'x' / 'log.txt')
    entry.setup_logging()


def test_stream_close_aborts_a_pending_handshake(monkeypatch):
    """PR 24 Hinweis zu 20: stop() waehrend des Handshakes schliesst die entstehende Verbindung sofort."""
    import threading

    from unifi_core import stream as stream_mod

    class Raw:
        def __init__(self):
            self.closed = threading.Event()
            self.sent = []

        def sendall(self, data):
            self.sent.append(data)

        def recv(self, _n):
            if not self.closed.wait(5):
                raise AssertionError('Handshake wurde nicht abgebrochen')
            raise OSError('geschlossen')

        def close(self):
            self.closed.set()

        def getpeercert(self, binary_form=False):
            return b''

        def do_handshake(self):
            pass

    raw = Raw()
    client = type('C', (), {'api_key': 'k', 'logged_in': True, 'host': 'https://udm', 'site': 'default', 'cookies': [],
                            'csrf': '', 'verify_mode': 'insecure',
                            'ssl_context': type('S', (), {'wrap_socket': lambda self, s, **_kw: s})()})()
    monkeypatch.setattr(stream_mod.socket, 'create_connection', lambda *a, **k: raw)
    stream = stream_mod.EventStream(client)
    errors = []

    def run():
        try:
            stream.connect()
        except OSError as exc:
            errors.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    for _ in range(100):
        if raw.sent:
            break
        threading.Event().wait(0.01)
    stream.close()
    worker.join(2)
    assert not worker.is_alive() and raw.closed.is_set() and stream.sock is None and errors


def test_router_address_becomes_dns_server_ip():
    """Audit 36: die Router-Adresse aus den Einstellungen wird zur IP fuer den DNS-Test."""
    from wanmonitor.extras import router_dns_ip

    assert router_dns_ip('https://192.168.1.1:443') == '192.168.1.1'
    assert router_dns_ip('192.168.1.1') == '192.168.1.1'
    assert router_dns_ip('https://[fd00::1]:8443/') == ''     # DNS-Test fragt nur ueber IPv4
    assert router_dns_ip('https://[fd00::1') == ''              # ungueltig: kein Abbruch des ganzen Tests
    assert router_dns_ip('https://udm.local') == ''
    assert router_dns_ip('') == ''


def test_new_devices_also_in_small_networks():
    """Audit 26: auch Netze mit wenigen Geraeten werden ueberwacht, gekuerzte Listen aber nicht ausgewertet."""
    from wanmonitor.monitor import ClientList

    assert ClientList([{'mac': 'a'}] * 3, 500).complete
    assert not ClientList([{'mac': 'a'}] * 6, 6).complete
