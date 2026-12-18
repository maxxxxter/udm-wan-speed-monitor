"""Store-Pruefung (Dezember 2026): Speedtest-Bremse nur ueber Regel-ID mit Marke vor dem Schalten,
Demo-Modus abgeschottet, Schutz vor Mehrfachstart."""
import json
import threading
import time
from pathlib import Path

from unifi_core.client import RuleLookupError
from wanmonitor.monitor import Monitor


class Rules:
    """Router mit Traffic-Regeln, auf Host und Site festgelegt."""

    def __init__(self, host='https://udm', site='default', rules=None, fail=None):
        self.host, self.site = host, site
        self.rules = rules if rules is not None else {'r1': {'_id': 'r1', 'description': 'Bremse', 'enabled': False}}
        self.fail = fail or set()   # 'read', 'on', 'off'
        self.calls = []

    def find_traffic_rule(self, name):
        if 'read' in self.fail:
            raise RuleLookupError('nicht lesbar')
        for rule in self.rules.values():
            if rule['description'].lower() == name.lower():
                return dict(rule)
        raise RuleLookupError('fehlt')

    def set_traffic_rule_by_id(self, rule_id, enabled):
        self.calls.append((rule_id, enabled))
        if ('on' if enabled else 'off') in self.fail:
            raise OSError('Zeitueberschreitung')
        if rule_id not in self.rules:
            raise RuleLookupError(f'Regel {rule_id} gibt es auf diesem Router nicht (mehr).')
        changed = self.rules[rule_id]['enabled'] != enabled
        self.rules[rule_id]['enabled'] = enabled
        return changed


def _monitor(client, marker=None):
    mon = Monitor(lambda: client, interval=0.01)
    mon.brake_rule = 'Bremse'
    mon.brake_marker = marker
    return mon


def test_marker_is_written_before_the_rule_is_switched_on(tmp_path):
    """Absturz direkt nach dem PUT: die Marke liegt schon auf der Platte, der Neustart loest genau diese Regel."""
    marker = tmp_path / 'brake-pending.json'
    client = Rules()
    seen = []
    original = client.set_traffic_rule_by_id

    def spy(rule_id, enabled):
        seen.append(marker.exists())
        return original(rule_id, enabled)

    client.set_traffic_rule_by_id = spy
    mon = _monitor(client, marker)
    mon._brake(client, True)
    assert seen == [True] and client.rules['r1']['enabled']
    data = json.loads(marker.read_text(encoding='utf-8'))
    assert data['rule_id'] == 'r1' and data['host'] == 'https://udm' and data['site'] == 'default'
    # "Absturz": neuer Lauf uebernimmt die Marke und loest
    again = _monitor(client, marker)
    assert again.adopt_marker()
    again._brake(client, False)
    assert not client.rules['r1']['enabled'] and not marker.exists() and not again.brake_owned


def test_no_marker_no_switch(tmp_path):
    """Laesst sich die Marke nicht schreiben, wird gar nicht erst eingeschaltet."""
    client = Rules()
    mon = _monitor(client, tmp_path / 'fehlt' / 'brake-pending.json')
    mon._brake(client, True)
    assert client.calls == [] and not mon.brake_owned


def test_other_router_or_site_never_switches_a_namesake(tmp_path):
    """Nach Router- oder Site-Wechsel bleibt eine gleichnamige fremde Regel unangetastet."""
    marker = tmp_path / 'brake-pending.json'
    first = Rules()
    _monitor(first, marker)._brake(first, True)
    for other in (Rules(host='https://anderer'), Rules(site='filiale')):
        other.rules['r1']['enabled'] = True    # gleichnamig, gleiche ID, aber fremd und vom Nutzer an
        mon = _monitor(other, marker)
        assert mon.adopt_marker()
        mon._brake(other, False)
        assert other.calls == [] and other.rules['r1']['enabled']
        assert not mon.brake_owned
        assert ('brake_error' in [k for k, _v in list(mon.results.queue)])
        marker.write_text(json.dumps({'host': 'https://udm', 'site': 'default', 'rule_id': 'r1', 'rule': 'Bremse'}),
                          encoding='utf-8')


def test_switches_only_by_id_even_if_renamed(tmp_path):
    """Eine andere Regel bekommt den alten Namen: geloest wird trotzdem nur die eingeschaltete (per ID)."""
    client = Rules(rules={'r1': {'_id': 'r1', 'description': 'Bremse', 'enabled': False},
                          'r2': {'_id': 'r2', 'description': 'Andere', 'enabled': True}})
    mon = _monitor(client, tmp_path / 'm.json')
    mon._brake(client, True)
    client.rules['r1']['description'], client.rules['r2']['description'] = 'Umbenannt', 'Bremse'
    mon.brake_rule = 'Bremse'
    mon._brake(client, False)
    assert not client.rules['r1']['enabled'] and client.rules['r2']['enabled']


def test_never_switches_off_a_rule_it_did_not_switch_on(tmp_path):
    for client in (Rules(fail={'read'}),
                   Rules(rules={'r1': {'_id': 'r1', 'description': 'Bremse', 'enabled': True}})):
        mon = _monitor(client, tmp_path / 'm.json')
        mon._brake(client, True)
        mon._brake(client, False)
        assert client.calls == [] and mon.brake_since == 0.0 and not mon.brake_owned


def test_ownership_survives_failed_release(tmp_path):
    marker = tmp_path / 'm.json'
    client = Rules(fail={'off'})
    mon = _monitor(client, marker)
    mon._brake(client, True)
    mon._brake(client, False)            # scheitert
    assert mon.brake_owned and marker.exists() and client.rules['r1']['enabled']
    mon._brake(client, True)             # neuer Test: schon an, aber unsere
    assert mon.brake_owned and mon.brake_since
    client.fail.clear()
    mon._brake(client, False)
    assert not mon.brake_owned and not marker.exists() and not client.rules['r1']['enabled']


def test_deleted_rule_counts_as_released(tmp_path):
    marker = tmp_path / 'm.json'
    client = Rules()
    mon = _monitor(client, marker)
    mon._brake(client, True)
    del client.rules['r1']
    mon._brake(client, False)
    assert not mon.brake_owned and not marker.exists()


def test_unreadable_marker_is_reported_not_guessed(tmp_path):
    marker = tmp_path / 'm.json'
    marker.write_text('kaputt', encoding='utf-8')
    client = Rules()
    client.rules['r1']['enabled'] = True
    mon = _monitor(client, marker)
    assert mon.adopt_marker()
    mon._brake(client, False)
    assert client.calls == [] and not marker.exists()


def test_stop_during_activation_releases_and_skips_test(tmp_path):
    entered, proceed = threading.Event(), threading.Event()
    client = Rules()
    client.logged_in = True
    original = client.set_traffic_rule_by_id
    order = []

    def slow(rule_id, enabled):
        order.append(enabled)
        if enabled:
            entered.set()
            proceed.wait(2)
        return original(rule_id, enabled)

    client.set_traffic_rule_by_id = slow
    client.start_speedtest = lambda: order.append('test')
    client.logout = lambda: order.append('logout')

    def snapshot():
        raise AssertionError('nach Stop keine Abfrage')

    client.snapshot = snapshot
    mon = _monitor(client, tmp_path / 'm.json')
    mon.commands.put('speedtest')
    mon.start()
    assert entered.wait(2)
    stopper = threading.Thread(target=mon.stop, kwargs={'wait': 3})
    stopper.start()
    time.sleep(0.1)
    proceed.set()
    stopper.join(5)
    mon._thread.join(5)
    assert 'test' not in order and order[0] is True and False in order and order[-1] == 'logout'
    assert not client.rules['r1']['enabled'] and mon.brake_since == 0.0


def test_import_never_silently_enables_sharing(tmp_path):
    """Eine fremde Einstellungsdatei schaltet MQTT, Prometheus oder die Bremse nur nach Bestaetigung ein."""
    from wanmonitor import config as cfg
    current = cfg.normalize({'host': '192.168.1.1'})
    source = tmp_path / 's.json'
    source.write_text(json.dumps({'udm_wan_speed_monitor_settings': 1, 'mqtt_enabled': True, 'mqtt_host': 'evil',
                                  'prometheus_enabled': True, 'prometheus_lan': True, 'brake_enabled': True,
                                  'theme': 'Terminal'}), encoding='utf-8')
    changes = cfg.sharing_changes(current, source)
    assert len(changes) == 3 and any('evil' in c for c in changes)
    quiet = cfg.import_settings(current, source)
    assert not quiet['mqtt_enabled'] and not quiet['prometheus_enabled'] and not quiet['brake_enabled']
    assert quiet['mqtt_host'] == current['mqtt_host'] and quiet['theme'] == 'Terminal'
    loud = cfg.import_settings(current, source, allow_sharing=True)
    assert loud['mqtt_enabled'] and loud['mqtt_host'] == 'evil' and loud['prometheus_lan']
    assert cfg.DEFAULTS['mqtt_enabled'] is False and cfg.DEFAULTS['prometheus_enabled'] is False


def test_single_instance_per_data_folder(tmp_path):
    from wanmonitor import winapi
    assert winapi.single_instance(tmp_path / 'a' if (tmp_path / 'a').mkdir() is None else tmp_path)
    assert not winapi.single_instance(tmp_path / 'a')
    (tmp_path / 'b').mkdir()
    assert winapi.single_instance(tmp_path / 'b')


def test_demo_sandbox_never_touches_real_data(tmp_path, monkeypatch):
    import os
    from wanmonitor import __main__ as entry, paths
    monkeypatch.setenv('WANMON_DATA_DIR', str(tmp_path / 'echt'))
    monkeypatch.delenv('WANMON_DEMO', raising=False)
    entry.start_demo_sandbox()
    folder = paths.data_dir()
    assert folder != tmp_path / 'echt' and 'udm-wan-demo-' in folder.name and os.environ['WANMON_DEMO'] == '1'


def test_migration_keeps_store_choices_and_copies_classic_beside(tmp_path):
    """Store hat schon Sprache/Theme gewaehlt und Ping-Werte gesammelt: nichts davon wird ueberschrieben,
    alter Verlauf und alte Einstellungen liegen als Kopie daneben, der Nutzer bekommt einen Hinweis."""
    import sqlite3
    from wanmonitor import paths
    from wanmonitor.history import History
    source, target = tmp_path / 'alt', tmp_path / 'LocalState'
    source.mkdir()
    target.mkdir()
    (source / 'config.json').write_text('{"host": "10.0.0.1", "language": "de"}', encoding='utf-8')
    db = sqlite3.connect(source / 'history.sqlite')
    db.execute('CREATE TABLE samples (wan INTEGER, ts INTEGER, down REAL)')
    db.execute('INSERT INTO samples VALUES (1, 1, 1.0)')
    db.commit()
    db.close()
    store = History(target / 'history.sqlite')
    store.db.execute('INSERT INTO quality (ts, rtt, jitter, loss) VALUES (1, 10, 1, 0)')   # nur Ping-Werte
    store.db.commit()
    store.close()
    (target / 'config.json').write_text(json.dumps({'language': 'en', 'window_width': 900}), encoding='utf-8')
    assert paths.migrate_classic(source, target) is True
    assert json.loads((target / 'config.json').read_text(encoding='utf-8'))['language'] == 'en'
    assert (target / 'config-classic.json').exists()
    assert (target / paths.MIGRATION_NOTE).exists()
    copy = sqlite3.connect(target / paths.CLASSIC_HISTORY_COPY)
    assert copy.execute('SELECT COUNT(*) FROM samples').fetchone()[0] == 1
    copy.close()


def test_exe_manifest_declares_per_monitor_dpi():
    # WACK (DPIAwarenessValidation) liest die DPI-Angabe aus dem Manifest der EXE, nicht aus dem Laufzeitaufruf.
    import xml.dom.minidom
    root = Path(__file__).resolve().parents[1]
    text = (root / 'packaging' / 'app.manifest').read_text(encoding='utf-8')
    xml.dom.minidom.parseString(text.encode('utf-8'))
    assert '>true/pm</dpiAware>' in text and '>PerMonitorV2, PerMonitor</dpiAwareness>' in text
    assert "--manifest 'packaging/app.manifest'" in (root / 'build_release.ps1').read_text(encoding='utf-8')


def test_lookup_error_on_retest_keeps_ownership_from_failed_release(tmp_path):
    """Codex-Nachpruefung: Loesen scheitert, beim naechsten Speedtest ist die Regel nicht lesbar. Das Eigentum
    (und die Marke) darf dabei nicht verloren gehen, sonst bleibt die Drossel dauerhaft an."""
    marker = tmp_path / 'm.json'
    client = Rules(fail={'off'})
    mon = _monitor(client, marker)
    mon._brake(client, True)
    mon._brake(client, False)            # scheitert, Regel bleibt an
    real_set = client.set_traffic_rule_by_id

    def unreadable(rule_id, enabled):
        if enabled:
            raise RuleLookupError('Antwort nicht lesbar')
        return real_set(rule_id, enabled)
    client.set_traffic_rule_by_id = unreadable
    mon._brake(client, True)
    assert mon.brake_owned and marker.exists()
    client.fail.clear()
    mon._brake(client, False)
    assert not mon.brake_owned and not marker.exists() and not client.rules['r1']['enabled']


def test_failed_classic_config_copy_leaves_migration_open(tmp_path, monkeypatch):
    from wanmonitor import paths
    source, target = tmp_path / 'alt', tmp_path / 'LocalState'
    source.mkdir()
    target.mkdir()
    (source / 'config.json').write_text('{"host": "10.0.0.1"}', encoding='utf-8')
    (target / 'config.json').write_text(json.dumps({'language': 'en'}), encoding='utf-8')
    real_copy = paths.shutil.copy2

    def broken(src, dst, *a, **k):
        if 'config-classic.json' in str(dst):
            Path(dst).write_text('{"ho', encoding='utf-8')   # halb geschrieben
            raise OSError('Platte voll')
        return real_copy(src, dst, *a, **k)
    monkeypatch.setattr(paths.shutil, 'copy2', broken)
    assert paths.migrate_classic(source, target) is False
    assert not (target / paths.MIGRATED_MARK).exists()
    assert not (target / 'config-classic.json').exists()
    assert not list(target.glob('*.migrating'))
    monkeypatch.setattr(paths.shutil, 'copy2', real_copy)
    assert paths.migrate_classic(source, target) is True
    assert json.loads((target / 'config-classic.json').read_text(encoding='utf-8'))['host'] == '10.0.0.1'


def test_late_release_never_deletes_the_marker_of_a_newer_test(tmp_path):
    """Codex Runde 2: Nach dem Neuverbinden kommt das Loesen des alten Monitors verspaetet zurueck. Es darf die
    Marke des neuen Tests nicht loeschen, sonst liesse sich die Regel nach einem Absturz nicht mehr loesen."""
    marker = tmp_path / 'm.json'
    client = Rules(rules={'r1': {'_id': 'r1', 'description': 'Bremse', 'enabled': False}})
    old = _monitor(client, marker)
    old._brake(client, True)
    client.rules['r1']['enabled'] = False      # alter Test ist auf dem Router schon vorbei
    new = _monitor(client, marker)
    new._brake(client, True)                   # neuer Test schreibt eigene Marke
    new_token = json.loads(marker.read_text(encoding='utf-8'))['token']
    old._brake(client, False)                  # verspaetete Antwort des alten Monitors
    assert marker.exists() and json.loads(marker.read_text(encoding='utf-8'))['token'] == new_token
    new._brake(client, False)
    assert not marker.exists()


def test_rule_enabled_by_someone_else_between_read_and_switch_is_not_ours(tmp_path):
    marker = tmp_path / 'm.json'
    client = Rules()
    real_find = client.find_traffic_rule

    def racing(name):
        rule = real_find(name)                 # liest "aus" ...
        client.rules['r1']['enabled'] = True   # ... dann schaltet der Nutzer sie selbst ein
        return rule
    client.find_traffic_rule = racing
    mon = _monitor(client, marker)
    mon._brake(client, True)
    assert not mon.brake_owned and not marker.exists()
    mon._brake(client, False)
    assert client.rules['r1']['enabled'] and ('r1', False) not in client.calls


def test_adopted_legacy_marker_without_token_is_still_removed(tmp_path):
    marker = tmp_path / 'm.json'
    marker.write_text(json.dumps({'host': 'https://udm', 'site': 'default', 'rule_id': 'r1', 'rule': 'Bremse'}),
                      encoding='utf-8')
    client = Rules(rules={'r1': {'_id': 'r1', 'description': 'Bremse', 'enabled': True}})
    mon = _monitor(client, marker)
    assert mon.adopt_marker()
    mon._brake(client, False)
    assert not marker.exists() and not client.rules['r1']['enabled']


def test_marker_check_and_delete_is_atomic_across_monitors(tmp_path, monkeypatch):
    """Codex Runde 3: Zwischen Tokenpruefung und Loeschen darf kein neuer Monitor seine Marke schreiben."""
    marker = tmp_path / 'm.json'
    client = Rules()
    old = _monitor(client, marker)
    old._brake(client, True)
    new = _monitor(client, marker)
    real_read = Path.read_text
    writer: list[threading.Thread] = []

    def read_then_race(self, *a, **k):
        text = real_read(self, *a, **k)
        if self == marker and not writer:
            t = threading.Thread(target=new._write_marker, args=({'rule_id': 'r1', 'token': 'neu'},))
            writer.append(t)
            t.start()
            t.join(0.2)          # ohne gemeinsame Sperre schreibt der neue Monitor genau jetzt
        return text
    monkeypatch.setattr(Path, 'read_text', read_then_race)
    old._remove_marker()
    writer[0].join()
    monkeypatch.setattr(Path, 'read_text', real_read)
    assert marker.exists() and json.loads(marker.read_text(encoding='utf-8'))['token'] == 'neu'
