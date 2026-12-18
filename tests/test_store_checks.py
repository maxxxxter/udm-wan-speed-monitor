"""Store-Pruefung (Dezember 2026): Speedtest-Bremse nur ueber Regel-ID mit Marke vor dem Schalten,
Demo-Modus abgeschottet, Schutz vor Mehrfachstart."""
import json
import threading
import time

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
