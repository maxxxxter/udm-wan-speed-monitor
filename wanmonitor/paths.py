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


def data_dir() -> Path:
    override = os.environ.get('WANMON_DATA_DIR')
    if override:
        path = Path(override)
    elif (RUNTIME_DIR / 'portable.flag').exists():
        path = RUNTIME_DIR / 'Daten'
    else:
        path = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'UDM WAN Speed Monitor'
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
