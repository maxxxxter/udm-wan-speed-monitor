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
    fake = SimpleNamespace(root=SimpleNamespace(after=lambda _ms, fn: pending.append(fn)), _offer_update=lambda r: calls.append(r))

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
    assert ('brake', True) in items and items[-1] == ('brake', False)


def test_quit_keeps_pending_brake_release_marker(monkeypatch):
    """PR 22 Runde 4: Beenden vor dem Nachloesen aus dem letzten Lauf loescht den Vermerk nicht."""
    from types import SimpleNamespace as NS
    from wanmonitor.app import App

    saved = []
    main = NS(brake_owned=False, _brake_busy=False, brake_released=False)
    app = NS(exiting=False, config={'brake_active': True}, monitors={0: main}, pinger=None, history=None,
             remember_geometry=lambda: None, root=NS(withdraw=lambda: None, after=lambda *a: None, destroy=None),
             stop_monitoring=lambda wait=0: None, stop_exporters=lambda: None, tray=NS(stop=lambda: None),
             save_config=lambda: saved.append(dict(app.config)))
    App.quit(app)
    assert app.config['brake_active'] is True
    app.exiting, main.brake_released = False, True
    App.quit(app)
    assert app.config['brake_active'] is False and saved[-1]['brake_active'] is False
