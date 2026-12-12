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
