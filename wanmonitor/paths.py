"""Datei- und Ordnerpfade. ``WANMON_DATA_DIR`` ueberschreibt den Datenordner (Tests, portabler Betrieb)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
RUNTIME_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else APP_DIR
BUNDLE_DIR = Path(getattr(sys, '_MEIPASS', APP_DIR))


def backup_path(path: Path) -> Path:
    """Freier Name ``<datei>.broken-<Zeit>[-n]`` neben ``path``; ueberschreibt nie ein vorhandenes Backup."""
    import time
    stamp = time.strftime('%Y%m%d-%H%M%S')
    candidate = path.with_name(f'{path.name}.broken-{stamp}')
    n = 1
    while candidate.exists():
        n += 1
        candidate = path.with_name(f'{path.name}.broken-{stamp}-{n}')
    return candidate


CLASSIC_NAME = 'UDM WAN Speed Monitor'
MIGRATE_DIRS = ('themes', 'locales')   # dazu history.sqlite (per SQLite-Sicherung) und zuletzt config.json
_store_dir: Path | None = None
_store_checked = False


def _local_appdata() -> Path:
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home())))


def store_data_dir() -> Path | None:
    """Store-Fassung: der echte Paketordner ``Packages\\<Familie>\\LocalState``. Dorthin schreibt Windows ohne
    Umleitung, so sieht auch der Explorer („Datenordner öffnen“) die Dateien. Sonst None."""
    global _store_dir, _store_checked
    if not _store_checked:
        _store_checked = True
        from .winapi import package_family_name
        family = package_family_name()
        if family:
            _store_dir = _local_appdata() / 'Packages' / family / 'LocalState'
            _store_dir.mkdir(parents=True, exist_ok=True)
            migrate_classic(_local_appdata() / CLASSIC_NAME, _store_dir)
    return _store_dir


def migrate_classic(source: Path, target: Path) -> bool:
    """Beim ersten Start der Store-Fassung die Daten einer vorher installierten EXE/MSI-Fassung übernehmen
    (Kopie, das Original bleibt). Nur wenn am Ziel noch keine Einstellungen liegen.

    Der Verlauf wird per SQLite-Sicherung kopiert, damit er auch dann stimmig ist, wenn die alte Fassung
    gerade läuft und schreibt. config.json kommt zuletzt und markiert die fertige Übernahme: Scheitert
    vorher etwas Vorübergehendes (Datei gesperrt), wird beim nächsten Start neu versucht."""
    import shutil
    import sqlite3
    if (target / 'config.json').exists() or not (source / 'config.json').is_file():
        return False
    for name in MIGRATE_DIRS:
        if (source / name).is_dir():
            try:
                shutil.copytree(source / name, target / name, dirs_exist_ok=True)
            except OSError:
                return False
    history = source / 'history.sqlite'
    if history.is_file():
        partial = target / 'history.sqlite.migrating'
        partial.unlink(missing_ok=True)
        try:
            src = sqlite3.connect(f'{history.as_uri()}?mode=ro', uri=True, timeout=10)
            try:
                dst = sqlite3.connect(partial)
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            finally:
                src.close()
            partial.replace(target / 'history.sqlite')
        except sqlite3.DatabaseError as exc:
            partial.unlink(missing_ok=True)
            if 'locked' in str(exc).lower() or 'busy' in str(exc).lower():
                return False   # alte Fassung hält die Datenbank gerade fest: beim nächsten Start erneut
            # sonst ist der alte Verlauf kaputt: ohne ihn weiter, die Einstellungen sind wichtiger
        except OSError:
            partial.unlink(missing_ok=True)
            return False
    tmp = target / 'config.json.migrating'
    try:
        shutil.copy2(source / 'config.json', tmp)
        tmp.replace(target / 'config.json')
    except OSError:
        tmp.unlink(missing_ok=True)
        return False
    return True


def data_dir() -> Path:
    override = os.environ.get('WANMON_DATA_DIR')
    if override:
        path = Path(override)
    elif (RUNTIME_DIR / 'portable.flag').exists():
        path = RUNTIME_DIR / 'Daten'
    else:
        path = store_data_dir() or _local_appdata() / CLASSIC_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return data_dir() / 'config.json'


def history_path() -> Path:
    return data_dir() / 'history.sqlite'


def themes_dir() -> Path:
    path = data_dir() / 'themes'
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_path() -> Path:
    return data_dir() / 'monitor.log'


def icon_path() -> Path | None:
    for base in (BUNDLE_DIR, RUNTIME_DIR, APP_DIR):
        candidate = base / 'udm-wan-speed-monitor-v2.ico'
        if candidate.exists():
            return candidate
    return None


def legacy_config_paths() -> list[Path]:
    local = Path(os.environ.get('LOCALAPPDATA', str(Path.home())))
    return [APP_DIR / 'config.json', RUNTIME_DIR / 'config.json', local / 'WesternMGs' / 'UDM WAN Monitor' / 'config.json']
