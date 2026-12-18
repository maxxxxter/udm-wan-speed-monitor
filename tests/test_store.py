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
    import sqlite3
    from wanmonitor import paths
    source, target = tmp_path / 'alt', tmp_path / 'LocalState'
    (source / 'themes').mkdir(parents=True)
    target.mkdir()
    (source / 'config.json').write_text('{"host": "1.2.3.4"}', encoding='utf-8')
    writer = sqlite3.connect(source / 'history.sqlite')   # alte Fassung läuft weiter und hält WAL offen
    writer.execute('PRAGMA journal_mode=WAL')
    writer.execute('CREATE TABLE samples (v INTEGER)')
    writer.executemany('INSERT INTO samples VALUES (?)', [(i,) for i in range(500)])
    writer.commit()
    (source / 'themes' / 'Mein.udmtheme').write_text('{}', encoding='utf-8')
    (source / 'monitor.log').write_text('alt', encoding='utf-8')
    try:
        assert paths.migrate_classic(source, target) is True
    finally:
        writer.close()
    assert (target / 'config.json').read_text(encoding='utf-8') == '{"host": "1.2.3.4"}'
    copy = sqlite3.connect(target / 'history.sqlite')
    assert copy.execute('SELECT COUNT(*) FROM samples').fetchone()[0] == 500
    assert copy.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    copy.close()
    assert not (target / 'history.sqlite-wal').exists() and not (target / 'history.sqlite.migrating').exists()
    assert (target / 'themes' / 'Mein.udmtheme').exists()
    assert not (target / 'monitor.log').exists()
    assert (source / 'config.json').exists()   # Original bleibt
    (source / 'config.json').write_text('{"host": "neu"}', encoding='utf-8')
    assert paths.migrate_classic(source, target) is False   # nie ueber vorhandene Einstellungen
    assert 'neu' not in (target / 'config.json').read_text(encoding='utf-8')


def test_migrate_retries_when_history_locked(tmp_path, monkeypatch):
    import sqlite3
    from wanmonitor import paths
    source, target = tmp_path / 'alt', tmp_path / 'LocalState'
    source.mkdir()
    target.mkdir()
    (source / 'config.json').write_text('{}', encoding='utf-8')
    sqlite3.connect(source / 'history.sqlite').close()
    real_connect = sqlite3.connect

    def locked(*args, **kwargs):
        if 'mode=ro' in str(args[0]):
            raise sqlite3.OperationalError('database is locked')
        return real_connect(*args, **kwargs)
    monkeypatch.setattr(sqlite3, 'connect', locked)
    assert paths.migrate_classic(source, target) is False
    assert not (target / 'config.json').exists()   # kein Abschluss, nächster Start versucht es erneut
    monkeypatch.setattr(sqlite3, 'connect', real_connect)
    assert paths.migrate_classic(source, target) is True
    assert (target / 'config.json').exists()


def test_migrate_skips_broken_history(tmp_path):
    from wanmonitor import paths
    source, target = tmp_path / 'alt', tmp_path / 'LocalState'
    source.mkdir()
    target.mkdir()
    (source / 'config.json').write_text('{}', encoding='utf-8')
    (source / 'history.sqlite').write_bytes(b'kein sqlite' * 100)
    assert paths.migrate_classic(source, target) is True
    assert (target / 'config.json').exists() and not (target / 'history.sqlite').exists()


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


def test_migrate_retry_keeps_store_config(tmp_path, monkeypatch):
    import sqlite3
    from wanmonitor import paths
    source, target = tmp_path / 'alt', tmp_path / 'LocalState'
    source.mkdir()
    target.mkdir()
    (source / 'config.json').write_text('{"host": "alt"}', encoding='utf-8')
    db = sqlite3.connect(source / 'history.sqlite')
    db.execute('CREATE TABLE t (x)')
    db.commit()
    db.close()
    real_connect = sqlite3.connect

    def unavailable(*args, **kwargs):
        if 'mode=ro' in str(args[0]):
            raise sqlite3.OperationalError('unable to open database file')
        return real_connect(*args, **kwargs)
    monkeypatch.setattr(sqlite3, 'connect', unavailable)
    assert paths.migrate_classic(source, target) is False   # E/A-Fehler gilt nicht als kaputt
    (target / 'config.json').write_text('{"host": "store"}', encoding='utf-8')   # App lief inzwischen und speicherte
    monkeypatch.setattr(sqlite3, 'connect', real_connect)
    assert paths.migrate_classic(source, target) is True
    assert 'store' in (target / 'config.json').read_text(encoding='utf-8')   # nie überschrieben
    assert (target / 'history.sqlite').exists()   # Verlauf nachgeholt
    assert paths.migrate_classic(source, target) is False   # Marke gesetzt: fertig


def test_migrate_respects_lock(tmp_path):
    import os
    import time
    from wanmonitor import paths
    source, target = tmp_path / 'alt', tmp_path / 'LocalState'
    source.mkdir()
    target.mkdir()
    (source / 'config.json').write_text('{}', encoding='utf-8')
    lock = target / paths.MIGRATE_LOCK
    lock.write_text('', encoding='utf-8')
    assert paths.migrate_classic(source, target) is False   # anderer Start übernimmt gerade
    assert not (target / 'config.json').exists()
    old = time.time() - paths.MIGRATE_LOCK_STALE - 5
    os.utime(lock, (old, old))
    assert paths.migrate_classic(source, target) is True   # verwaiste Sperre wird aufgeräumt
    assert not lock.exists()


def test_migrate_replaces_empty_store_leftovers(tmp_path):
    import json
    import sqlite3
    from wanmonitor import paths
    from wanmonitor.history import History
    source, target = tmp_path / 'alt', tmp_path / 'LocalState'
    source.mkdir()
    target.mkdir()
    (source / 'config.json').write_text('{"host": "10.0.0.1"}', encoding='utf-8')
    db = sqlite3.connect(source / 'history.sqlite')
    db.execute('CREATE TABLE samples (wan INTEGER, ts INTEGER, down REAL)')
    db.execute('INSERT INTO samples VALUES (1, 1, 1.0)')
    db.commit()
    db.close()
    History(target / 'history.sqlite').close()   # leerer Verlauf nach gescheitertem ersten Versuch
    (target / 'config.json').write_text(json.dumps({'host': '', 'window': '300x200+1+1'}), encoding='utf-8')
    assert paths.migrate_classic(source, target) is True
    copy = sqlite3.connect(target / 'history.sqlite')
    assert copy.execute('SELECT COUNT(*) FROM samples').fetchone()[0] == 1
    copy.close()
    assert '10.0.0.1' in (target / 'config.json').read_text(encoding='utf-8')


def test_migrate_retry_keeps_edited_theme(tmp_path, monkeypatch):
    import sqlite3
    from wanmonitor import paths
    source, target = tmp_path / 'alt', tmp_path / 'LocalState'
    (source / 'themes').mkdir(parents=True)
    target.mkdir()
    (source / 'config.json').write_text('{}', encoding='utf-8')
    (source / 'themes' / 'A.udmtheme').write_text('alt', encoding='utf-8')
    (source / 'themes' / 'B.udmtheme').write_text('alt', encoding='utf-8')
    sqlite3.connect(source / 'history.sqlite').close()
    real_connect = sqlite3.connect

    def busy(*args, **kwargs):
        if 'mode=ro' in str(args[0]):
            raise sqlite3.OperationalError('database is locked')
        return real_connect(*args, **kwargs)
    monkeypatch.setattr(sqlite3, 'connect', busy)
    assert paths.migrate_classic(source, target) is False
    (target / 'themes' / 'A.udmtheme').write_text('bearbeitet', encoding='utf-8')
    (target / 'themes' / 'B.udmtheme').unlink()
    monkeypatch.setattr(sqlite3, 'connect', real_connect)
    assert paths.migrate_classic(source, target) is True
    assert (target / 'themes' / 'A.udmtheme').read_text(encoding='utf-8') == 'bearbeitet'
    assert (target / 'themes' / 'B.udmtheme').exists()   # fehlende werden nachgeholt


def test_second_start_waits_for_running_migration(tmp_path):
    import threading
    import time
    from wanmonitor import paths
    lock = tmp_path / paths.MIGRATE_LOCK
    lock.write_text('', encoding='utf-8')

    def finish() -> None:
        time.sleep(0.5)
        (tmp_path / paths.MIGRATED_MARK).write_text('x', encoding='utf-8')
        lock.unlink()
    threading.Thread(target=finish).start()
    started = time.monotonic()
    paths._wait_for_other_start(tmp_path, limit=5)
    assert 0.3 < time.monotonic() - started < 3
    lock.write_text('', encoding='utf-8')
    (tmp_path / paths.MIGRATED_MARK).unlink()
    started = time.monotonic()
    paths._wait_for_other_start(tmp_path, limit=0.5)   # hängende Sperre: Wartezeit begrenzt
    assert time.monotonic() - started < 2


def test_migrate_keeps_store_history_with_only_quality_rows(tmp_path):
    import sqlite3
    from wanmonitor import paths
    from wanmonitor.history import History
    source, target = tmp_path / 'alt', tmp_path / 'LocalState'
    source.mkdir()
    target.mkdir()
    (source / 'config.json').write_text('{}', encoding='utf-8')
    History(source / 'history.sqlite').close()
    History(target / 'history.sqlite').close()
    db = sqlite3.connect(target / 'history.sqlite')
    db.execute('INSERT INTO quality (ts, rtt, jitter, loss) VALUES (1, 9.0, 1.0, 0.0)')   # nur Pingwerte, keine Router
    db.commit()
    db.close()
    assert paths.migrate_classic(source, target) is True
    db = sqlite3.connect(target / 'history.sqlite')
    assert db.execute('SELECT COUNT(*) FROM quality').fetchone()[0] == 1   # eigene Daten bleiben
    db.close()


def test_third_party_license_texts_ship():
    import re
    notices = (ROOT / 'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8')
    named = set(re.findall(r'`([A-Za-z0-9.-]+\.(?:txt|terms\.txt))`', notices)) - {'LICENSE.txt'}
    folder = ROOT / 'packaging' / 'licenses'
    assert named and all((folder / name).is_file() for name in named), named
    assert "packaging\\licenses" in (ROOT / 'build_msix.ps1').read_text(encoding='utf-8')


def _export_template() -> list[list[str]]:
    """Nachbau einer Partner-Center-Exportvorlage (Store-Einträge › Exportieren): eine Zeile je Feld."""
    langs = ['de-de', 'en-us', 'es-es', 'fr-fr', 'it-it', 'nl-nl', 'pl-pl', 'pt-pt', 'ja-jp', 'ko-kr', 'zh-tw']
    rows = [['Field', 'ID', 'Type (Type)', 'default', *langs]]
    fields = [('Description', 'Text'), ('ReleaseNotes', 'Text'), ('Title', 'Text'), ('ShortDescription', 'Text'),
              ('DevStudio', 'Text'), ('CopyrightAndTrademarkInfo', 'Text'), ('AdditionalLicenseTerms', 'Text')]
    fields += [(f'DesktopScreenshot{i}', 'Relative path (or URL to file in Partner Center)') for i in range(1, 11)]
    fields += [(f'DesktopScreenshotCaption{i}', 'Text') for i in range(1, 11)]
    fields += [(f'Feature{i}', 'Text') for i in range(1, 21)] + [(f'SearchTerm{i}', 'Text') for i in range(1, 8)]
    fields += [('StoreLogo300x300', 'Relative path (or URL to file in Partner Center)')]
    for n, (field, kind) in enumerate(fields, 1):
        rows.append([field, str(n), kind, '', *([''] * len(langs))])
    return rows


def test_listing_folder_with_screenshots(tmp_path):
    import csv
    import json
    import sys
    sys.path.insert(0, str(ROOT / 'tools'))
    import store_listing
    from PIL import Image
    images = tmp_path / 'bilder'
    images.mkdir()
    for i in range(1, 8):
        Image.new('RGB', (1920, 1080)).save(images / f'store-{i:02d}-x.png')
    export = tmp_path / 'export.csv'
    with open(export, 'w', newline='', encoding='utf-8-sig') as handle:
        csv.writer(handle).writerows(_export_template())
    store_listing.main(export, tmp_path / 'import', images)
    folder = tmp_path / 'import'
    with open(folder / 'listing.csv', newline='', encoding='utf-8-sig') as handle:
        rows = {r[0]: r for r in csv.reader(handle)}
    header = rows['Field']
    listing = json.loads((ROOT / 'docs' / 'store' / 'listing.json').read_text(encoding='utf-8'))
    for col in range(4, len(header)):
        shots = [rows[f'DesktopScreenshot{i}'][col] for i in range(1, 11)]
        assert shots[:7] == [f'import/store-{i:02d}-x.png' for i in range(1, 8)] and shots[7:] == ['', '', '']
        assert all((folder.parent / s).is_file() for s in shots[:7])
        assert rows['Description'][col] and rows['DevStudio'][col] == 'Marc Radler'
        assert rows['StoreLogo300x300'][col] == ''   # andere Bildfelder bleiben, wie sie sind
    assert rows['Description'][header.index('zh-tw')] == listing['zh']['description']
    assert rows['SearchTerm1'][header.index('de-de')] == listing['de']['keywords'][0]
