"""Datei- und Ordnerpfade. ``WANMON_DATA_DIR`` ueberschreibt den Datenordner (Tests, portabler Betrieb)."""
from __future__ import annotations

import os
import shutil
import sys
import time
import uuid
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
MIGRATE_DIRS = ('themes', 'locales')   # dazu history.sqlite (Momentaufnahme) und config.json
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
            if not migrate_classic(_local_appdata() / CLASSIC_NAME, _store_dir):
                _wait_for_other_start(_store_dir)
    return _store_dir


MIGRATED_MARK = '.migrated'
MIGRATION_NOTE = '.migration-note'   # Hinweis fuer den Nutzer: alter Verlauf liegt als Kopie daneben
CLASSIC_HISTORY_COPY = 'history-classic.sqlite'
MIGRATE_LOCK = 'migrate.lock'
MIGRATE_LOCK_STALE = 600   # Sekunden; eine ältere Sperre stammt von einem abgestürzten Start


def _wait_for_other_start(target: Path, limit: float = 15.0) -> None:
    """Übernimmt gerade ein zweiter, gleichzeitiger Start die alten Daten, kurz auf ihn warten, damit diese
    Instanz nicht mit Standardwerten startet und sie später über die übernommenen Einstellungen speichert."""
    lock = target / MIGRATE_LOCK
    deadline = time.monotonic() + limit
    while lock.exists() and not (target / MIGRATED_MARK).exists() and time.monotonic() < deadline:
        time.sleep(0.2)


def _copy_missing(source: Path, target: Path) -> None:
    """Ordner rekursiv kopieren, aber nur Dateien, die am Ziel fehlen: was die Store-Fassung schon hat oder der
    Nutzer inzwischen geändert hat, bleibt."""
    for item in source.rglob('*'):
        dest = target / item.relative_to(source)
        if item.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
        elif item.is_file() and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = _unique(dest.parent, dest.name)   # nie eine halbe Datei unter dem echten Namen
            try:
                shutil.copy2(item, tmp)
                tmp.replace(dest)
            finally:
                _discard(tmp)


def _take_lock(target: Path) -> Path | None:
    lock = target / MIGRATE_LOCK
    for _attempt in range(2):
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return lock
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime < MIGRATE_LOCK_STALE:
                    return None   # ein zweiter Start übernimmt gerade
                lock.unlink()
            except OSError:
                return None
        except OSError:
            return None
    return None


def _unique(target: Path, name: str) -> Path:
    return target / f'{name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.migrating'


def _discard(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _store_history_in_use(path: Path) -> bool:
    """Hat die Store-Fassung schon eigene Daten (Zeilen in irgendeiner Tabelle)? Ein leerer Verlauf (nach einem gescheiterten ersten
    Versuch angelegt) zählt nicht und darf ersetzt werden."""
    import sqlite3
    if not path.exists():
        return False
    try:
        db = sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True, timeout=5)
        try:
            tables = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                                                   "AND name NOT LIKE 'sqlite_%'")]
            # Tabellennamen stammen aus sqlite_master der eigenen Datei, Anführungszeichen werden verdoppelt
            return any(db.execute('SELECT EXISTS (SELECT 1 FROM "{}")'.format(name.replace('"', '""')))  # noqa: S608
                       .fetchone()[0] for name in tables)
        finally:
            db.close()
    except sqlite3.DatabaseError:
        return True   # im Zweifel nichts ersetzen


def _store_config_in_use(path: Path) -> bool:
    """Hat die Store-Fassung schon eine eigene Verbindung eingerichtet? Nur Fenstergröße und Standardwerte
    (ohne Router-Adresse) zählen nicht."""
    import json
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return True   # im Zweifel nichts überschreiben
    if not isinstance(data, dict):
        return True
    from .config import DEFAULTS   # hier, weil config.py dieses Modul importiert
    # Fenster- und Verwaltungswerte schreibt die App von selbst; alles andere hat der Nutzer eingestellt
    automatic = {'window_width', 'window_height', 'window_x', 'window_y', 'mini_x', 'mini_y', 'mini_width', 'mini_height',
                 'router_next_id', 'udm_wan_speed_monitor_settings'}
    return any(key not in automatic and key in DEFAULTS and value != DEFAULTS[key] for key, value in data.items())


def _copy_history(source: Path, target: Path) -> bool:
    """Verlauf als stimmige Momentaufnahme kopieren (VACUUM INTO über eine Nur-Lese-Verbindung). Die Wartezeit
    auf Sperren begrenzt busy_timeout. True: kopiert oder alter Verlauf unbrauchbar. False: später erneut."""
    import sqlite3
    history = source / 'history.sqlite'
    if not history.is_file():
        return True   # nichts da
    final = target / 'history.sqlite'
    if _store_history_in_use(final):
        # Die Store-Fassung fuehrt schon einen eigenen Verlauf (z. B. nur Ping-Werte von einem frueheren Versuch):
        # nicht still verwerfen, sondern den alten Verlauf als Kopie daneben legen und den Nutzer informieren.
        final = target / CLASSIC_HISTORY_COPY
        if final.exists():
            return True
    partial = _unique(target, 'history.sqlite')
    try:
        src = sqlite3.connect(f'{history.resolve().as_uri()}?mode=ro', uri=True, timeout=5)
        try:
            src.execute('VACUUM INTO ?', (str(partial),))
        finally:
            src.close()
        if final.name == 'history.sqlite':
            for leftover in ('history.sqlite-wal', 'history.sqlite-shm'):   # vom leeren Store-Verlauf
                _discard(target / leftover)
        partial.replace(final)
        if final.name == CLASSIC_HISTORY_COPY:
            try:
                (target / MIGRATION_NOTE).write_text(str(final), encoding='utf-8')
            except OSError:
                pass
        return True
    except sqlite3.DatabaseError as exc:
        _discard(partial)
        text = str(exc).lower()
        return 'malformed' in text or 'not a database' in text   # kaputt: ohne Verlauf weiter, sonst erneut
    except OSError:
        _discard(partial)
        return False


def migrate_classic(source: Path, target: Path) -> bool:
    """Beim Start der Store-Fassung die Daten einer vorher installierten EXE/MSI-Fassung übernehmen (Kopie, das
    Original bleibt). Fertig ist die Übernahme erst mit der Marke ``.migrated``; bis dahin wird bei jedem Start
    erneut versucht, aber nie etwas überschrieben, das die Store-Fassung schon selbst angelegt hat. Eine
    Sperrdatei verhindert, dass zwei gleichzeitige Starts sich in die Quere kommen. True = jetzt abgeschlossen."""
    if (target / MIGRATED_MARK).exists() or not (source / 'config.json').is_file():
        return False
    lock = _take_lock(target)
    if lock is None:
        return False
    try:
        if (target / MIGRATED_MARK).exists():
            return False
        for name in MIGRATE_DIRS:
            if (source / name).is_dir():
                try:
                    _copy_missing(source / name, target / name)
                except OSError:
                    return False
        if not _copy_history(source, target):
            return False
        if _store_config_in_use(target / 'config.json'):
            # eigene Einstellungen der Store-Fassung gewinnen; die alten liegen als Kopie daneben
            # (atomar: liegt die Kopie da, ist sie vollständig; scheitert sie, bleibt die Übernahme offen)
            copy = target / 'config-classic.json'
            if not copy.exists():
                tmp = _unique(target, 'config-classic.json')
                try:
                    shutil.copy2(source / 'config.json', tmp)
                    tmp.replace(copy)
                except OSError:
                    _discard(tmp)
                    return False
            try:
                (target / MIGRATION_NOTE).write_text(str(copy), encoding='utf-8')
            except OSError:
                return False
        else:
            tmp = _unique(target, 'config.json')
            try:
                shutil.copy2(source / 'config.json', tmp)
                tmp.replace(target / 'config.json')
            except OSError:
                _discard(tmp)
                return False
        try:
            (target / MIGRATED_MARK).write_text(time.strftime('%Y-%m-%d %H:%M:%S'), encoding='utf-8')
        except OSError:
            return False
        return True
    finally:
        _discard(lock)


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
