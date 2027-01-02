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
    from wanmonitor import i18n, modules
    found = set(DYNAMIC) | modules.texts() | set(i18n.ERROR_TEMPLATES)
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


def _raised_texts():
    """Alle festen Fehlertexte, die unifi_core wirft, mit Beispielwerten fuer die Platzhalter."""
    core = Path(__file__).resolve().parent.parent / 'unifi_core'
    texts = []
    for file in core.rglob('*.py'):
        if file.name == 'stream.py':   # Fehler des Event-Streams landen nur im Protokoll, die App faellt auf Abfragen zurueck
            continue
        tree = ast.parse(file.read_text(encoding='utf-8'))
        functions = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        nodes = [n for n in ast.walk(tree) if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and n.exc.args]
        values = [n.exc.args[0] for n in nodes]
        describe = functions.get('describe_connection_error')
        if describe is not None:
            values += [n.value for n in ast.walk(describe) if isinstance(n, ast.Return)]
        for value in values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                texts.append(value.value)
            elif isinstance(value, ast.JoinedStr):
                texts.append(''.join(p.value if isinstance(p, ast.Constant) else 'X1' for p in value.values))
    return texts


def test_core_error_texts_are_translated():
    from wanmonitor import i18n
    texts = _raised_texts()
    assert len(texts) > 20
    i18n.set_language('en')
    try:
        untranslated = [t for t in texts if i18n.error_text(t) == t]
        assert not untranslated, untranslated
        assert i18n.error_text('udm.local antwortet nicht (timed out)') == 'udm.local is not responding (timed out)'
        assert i18n.error_text('etwas ganz anderes') == 'etwas ganz anderes'
    finally:
        i18n.set_language('de')
    assert i18n.error_text('HTTP 500 bei /x') == 'HTTP 500 bei /x'
