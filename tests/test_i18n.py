"""Jeder Text, der mit _() uebersetzt wird, muss eine englische Fassung haben."""
import ast
from pathlib import Path

from wanmonitor.i18n_en import EN

ROOT = Path(__file__).resolve().parent.parent / 'wanmonitor'
DYNAMIC = ['Neues Gerät', 'Neue IP-Adresse', 'Verbindung', 'Anzeige', 'Tarif', 'Benachrichtigungen', 'Verlauf', 'System', 'Ausfall', 'UDM nicht erreichbar',
           'Umschaltung', 'Alarm', 'Speedtest', 'Fläche', 'Linie', 'Säulen', 'Standard', 'Kompakt', 'Eine Zeile', 'Nur Zahlen',
           'Weitere Router', 'Tarif und Volumen', 'Qualität und Speedtest', 'Weitergabe', 'Flach', 'Metallisch',
           'Automatisch: kbit/s, Mbit/s, Gbit/s', 'Automatisch: kbps, Mbps, Gbps', 'Immer Mbit/s', 'Immer Gbit/s',
           'Automatisch: kB/s, MB/s, GB/s', 'Immer MB/s', 'Binär: KiB/s, MiB/s, GiB/s']
SAME_IN_BOTH = {'Ping', 'Theme', 'Site', 'System', 'Layout', 'Name', 'Details', 'Download Mbit/s', 'Upload Mbit/s', 'Themes',
                'Webhook (optional)', 'Theme-Editor', 'offline', 'online', 'Standard', 'Speedtest', 'Port', 'LAN', 'WLAN'}


def strings():
    found = set(DYNAMIC)
    for file in ROOT.rglob('*.py'):
        for node in ast.walk(ast.parse(file.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Call) and getattr(node.func, 'id', None) == '_' and node.args \
                    and isinstance(node.args[0], ast.Constant):
                found.add(node.args[0].value)
    return found


def test_every_text_has_english():
    missing = sorted(s for s in strings() if s not in EN and s not in SAME_IN_BOTH)
    assert not missing, missing


def test_placeholders_match():
    import string
    for de, en in EN.items():
        names = lambda t: sorted(f[1] for f in string.Formatter().parse(t) if f[1])  # noqa: E731
        assert names(de) == names(en), de
