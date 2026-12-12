import json

from wanmonitor import config as cfg, paths


def test_normalize_rejects_garbage():
    c = cfg.normalize({'poll_seconds': 0.01, 'units': 'furlongs', 'always_on_top': 'yes', 'evil': 1,
                       'plans': {'1': {'down': 1000, 'up': -5}, 'x': {}}, 'visible_wans': [1, 'a', 10000, True]})
    assert c['poll_seconds'] == 1.0 and c['units'] == 'bits' and c['always_on_top'] is False
    assert 'evil' not in c
    assert c['plans'] == {'1': {'down': 1000.0}}
    assert c['visible_wans'] == [1]


def test_migrates_v1_config():
    old = {'host': 'https://192.168.1.1', 'username': 'monitor', 'show_wan2': True, 'minimize_to_tray': False}
    c = cfg.normalize(old)
    assert c['visible_wans'] == [1, 2] and c['minimize_to_tray'] is False and c['host'] == old['host']


def test_save_load_and_export_without_password(tmp_path):
    c = cfg.load()
    c.update(host='192.168.1.1', username='u', password='geheim', tls_fingerprint='ab' * 32)
    cfg.save(c)
    stored = json.loads(paths.config_path().read_text())
    assert 'password' not in stored and stored['password_encrypted'] and 'geheim' not in json.dumps(stored)
    assert cfg.load()['password'] == 'geheim'
    target = tmp_path / 'export.json'
    cfg.export_settings(c, target)
    exported = json.loads(target.read_text())
    assert 'password_encrypted' not in exported and 'tls_fingerprint' not in exported
    merged = cfg.import_settings(c, target)
    assert merged['password'] == 'geheim' and merged['tls_fingerprint'] == 'ab' * 32


def test_plan_helpers():
    c = cfg.normalize({'plans': {'2': {'down': 250}}, 'wan_names': {'2': 'Kabel'}})
    assert cfg.plan_for(c, 2, 'down') == 250e6 and cfg.plan_for(c, 1, 'down') == 0
    assert cfg.wan_name(c, 2) == 'Kabel' and cfg.wan_name(c, 3) == 'WAN 3'


def test_routers_are_sanitized_and_named():
    c = cfg.normalize({'routers': [{'name': 'Büro', 'host': '10.0.0.1', 'auth_mode': 'hack', 'evil': 1, 'api_key': 'k'}, 'x'],
                       'auth_mode': 'api_key'})
    assert c['auth_mode'] == 'api_key'
    assert len(c['routers']) == 1 and c['routers'][0]['auth_mode'] == 'password' and 'evil' not in c['routers'][0]
    assert cfg.wan_name(c, 102) == 'Büro · WAN 2' and cfg.wan_name(c, 1) == 'WAN 1'
    assert cfg.has_credentials({'host': 'h', 'auth_mode': 'api_key', 'api_key': 'k'})
    assert not cfg.has_credentials({'host': 'h', 'auth_mode': 'password', 'username': 'u'})
