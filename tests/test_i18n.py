"""Jeder Text, der mit _() uebersetzt wird, muss in jeder mitgelieferten Sprache vorhanden sein."""
import ast
from pathlib import Path

import json

import pytest

ROOT = Path(__file__).resolve().parent.parent / 'wanmonitor'
LOCALES = sorted((ROOT / 'locales').glob('*.json'))


def load(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    return {k: v for k, v in data.items() if not k.startswith('_')}


EN = load(ROOT / 'locales' / 'en.json')
DYNAMIC = ['Neues Gerät', 'Neue IP-Adresse', 'Verbindung', 'Anzeige', 'Tarif', 'Benachrichtigungen', 'Verlauf', 'System', 'Ausfall',
           'UDM nicht erreichbar',
           'Umschaltung', 'Alarm', 'Speedtest', 'Fläche', 'Linie', 'Säulen', 'Standard', 'Kompakt', 'Eine Zeile', 'Nur Zahlen',
           'Module', 'Weitere Router', 'Tarif und Volumen', 'Qualität und Speedtest', 'Weitergabe', 'Flach', 'Metallisch',
           'Automatisch: kbit/s, Mbit/s, Gbit/s', 'Automatisch: kbps, Mbps, Gbps', 'Immer Mbit/s', 'Immer Gbit/s',
           'Automatisch: kB/s, MB/s, GB/s', 'Immer MB/s', 'Binär: KiB/s, MiB/s, GiB/s']
SAME_IN_BOTH = {'Ping', 'Theme', 'Site', 'System', 'Layout', 'Name', 'Details', 'Download Mbit/s', 'Upload Mbit/s', 'Themes',
                'Webhook (optional)', 'Theme-Editor', 'offline', 'online', 'Standard', 'Speedtest', 'Port', 'LAN', 'WLAN'}


def strings():
    from wanmonitor import modules
    found = set(DYNAMIC) | modules.texts()
    for file in ROOT.rglob('*.py'):
        for node in ast.walk(ast.parse(file.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Call) and getattr(node.func, 'id', None) == '_' and node.args \
                    and isinstance(node.args[0], ast.Constant):
                found.add(node.args[0].value)
    return found


@pytest.mark.parametrize('path', LOCALES, ids=lambda p: p.stem)
def test_every_text_is_translated(path):
    catalog = load(path)
    missing = sorted(s for s in strings() if s not in catalog and s not in SAME_IN_BOTH)
    assert not missing, missing


@pytest.mark.parametrize('path', LOCALES, ids=lambda p: p.stem)
def test_placeholders_match(path):
    import string
    names = lambda t: sorted(f[1] for f in string.Formatter().parse(t) if f[1])  # noqa: E731
    for de, text in load(path).items():
        assert names(de) == names(text), (path.stem, de)


def test_meta_and_fallback(tmp_path):
    from wanmonitor import i18n
    (tmp_path / 'xx.json').write_text(json.dumps({'_meta': {'name': 'Test', 'decimal': ',', 'group': ' '}, 'Sprache': 'Lingo'}),
                                      encoding='utf-8')
    i18n.load([ROOT / 'locales', tmp_path])
    assert i18n.languages()['xx'] == 'Test'
    i18n.set_language('xx')
    try:
        assert i18n._('Sprache') == 'Lingo'
        assert i18n._('Einstellungen …') == EN['Einstellungen …']      # fehlt: Englisch
        assert i18n.number(1234.5, 1) == '1 234,5'
    finally:
        i18n.set_language('de')
