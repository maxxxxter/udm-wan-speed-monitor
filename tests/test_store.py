"""Store-Fassung (MSIX): kein eigener Updater, kein Run-Eintrag, Manifest passt zur App."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from wanmonitor import __version__, updates, winapi

ROOT = Path(__file__).resolve().parents[1]


def test_not_packaged_outside_windows():
    assert winapi.is_packaged() is False


def test_packaged_disables_self_update(monkeypatch):
    monkeypatch.setattr(winapi, 'is_packaged', lambda: True)
    monkeypatch.setattr(updates.sys, 'frozen', True, raising=False)
    assert updates.can_self_update() is False


def test_packaged_never_writes_run_key(monkeypatch):
    monkeypatch.setattr(winapi, 'IS_WINDOWS', True)
    monkeypatch.setattr(winapi, 'is_packaged', lambda: True)
    winapi.set_autostart(True)   # darf winreg gar nicht erst importieren
    winapi.repair_autostart()


def test_manifest_template():
    text = (ROOT / 'packaging' / 'msix' / 'AppxManifest.xml').read_text(encoding='utf-8')
    for placeholder in ('{IDENTITY_NAME}', '{PUBLISHER}', '{PUBLISHER_DISPLAY_NAME}', '{VERSION}', '{EXE}'):
        assert placeholder in text
    root = ET.fromstring(text.replace('{', '').replace('}', ''))
    ns = {'m': 'http://schemas.microsoft.com/appx/manifest/foundation/windows10',
          'rescap': 'http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities',
          'desktop': 'http://schemas.microsoft.com/appx/manifest/desktop/windows10'}
    assert root.find('m:Capabilities/rescap:Capability[@Name="runFullTrust"]', ns) is not None
    task = root.find('.//desktop:StartupTask', ns)
    assert task is not None and task.get('Enabled') == 'false'
    languages = {e.get('Language') for e in root.findall('m:Resources/m:Resource', ns)}
    shipped = {p.stem for p in (ROOT / 'wanmonitor' / 'locales').glob('*.json')}
    assert languages == {'de-DE'} | {'zh-Hant' if c == 'zh' else c for c in shipped}


def test_build_script_version_matches():
    script = (ROOT / 'build_msix.ps1').read_text(encoding='utf-8')
    assert re.search(r"\$version = '" + re.escape(__version__) + "'", script)


def test_migrate_classic_copies_once(tmp_path):
    from wanmonitor import paths
    source, target = tmp_path / 'alt', tmp_path / 'LocalState'
    (source / 'themes').mkdir(parents=True)
    target.mkdir()
    (source / 'config.json').write_text('{"host": "1.2.3.4"}', encoding='utf-8')
    (source / 'history.sqlite').write_bytes(b'db')
    (source / 'themes' / 'Mein.udmtheme').write_text('{}', encoding='utf-8')
    (source / 'monitor.log').write_text('alt', encoding='utf-8')
    assert paths.migrate_classic(source, target) is True
    assert (target / 'config.json').read_text(encoding='utf-8') == '{"host": "1.2.3.4"}'
    assert (target / 'history.sqlite').read_bytes() == b'db'
    assert (target / 'themes' / 'Mein.udmtheme').exists()
    assert not (target / 'monitor.log').exists()
    assert (source / 'config.json').exists()   # Original bleibt
    (source / 'config.json').write_text('{"host": "neu"}', encoding='utf-8')
    assert paths.migrate_classic(source, target) is False   # nie ueber vorhandene Einstellungen
    assert 'neu' not in (target / 'config.json').read_text(encoding='utf-8')


def test_migrate_without_old_install(tmp_path):
    from wanmonitor import paths
    assert paths.migrate_classic(tmp_path / 'gibtsnicht', tmp_path / 'ziel') is False


def test_listing_complete_and_within_limits():
    import json
    listing = json.loads((ROOT / 'docs' / 'store' / 'listing.json').read_text(encoding='utf-8'))
    shipped = {p.stem for p in (ROOT / 'wanmonitor' / 'locales').glob('*.json')} | {'de'}
    assert {c for c in listing if not c.startswith('_')} == shipped
    for texts in (v for k, v in listing.items() if not k.startswith('_')):
        assert len(texts['description']) <= 10000 and len(texts['short']) <= 1000 and len(texts['whats_new']) <= 1500
        assert 1 <= len(texts['features']) <= 20 and all(len(f) <= 200 for f in texts['features'])
        assert len(texts['keywords']) <= 7 and all(len(k) <= 40 for k in texts['keywords'])


def test_listing_fills_exported_csv():
    import json
    import sys
    sys.path.insert(0, str(ROOT / 'tools'))
    import store_listing
    listing = json.loads((ROOT / 'docs' / 'store' / 'listing.json').read_text(encoding='utf-8'))
    rows = [['Field', 'ID', 'Type (Type)', 'default', 'de-de', 'en-us', 'zh-tw'],
            ['Description', '2', 'Text', '', '', '', ''],
            ['Feature3', '702', 'Text', '', '', '', ''],
            ['SearchTerm7', '906', 'Text', '', '', '', ''],
            ['DesktopScreenshot1', '100', 'Relative path', '', 'alt.png', '', '']]
    rows, filled = store_listing.fill(rows, listing)
    assert rows[1][4] == listing['de']['description'] and rows[1][5] == listing['en']['description']
    assert rows[2][6] == listing['zh']['features'][2]
    assert rows[3][5] == listing['en']['keywords'][6]
    assert rows[4][4] == 'alt.png'   # Bilder bleiben, wie sie sind
    assert len(filled) == 9
