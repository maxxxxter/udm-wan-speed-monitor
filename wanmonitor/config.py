"""Einstellungen: laden, pruefen, speichern (atomar), Migration aus Version 1.x, Export ohne Passwort."""
from __future__ import annotations

import json
import logging
from copy import deepcopy
from pathlib import Path
from typing import Any

from . import paths
from .winapi import decrypt_secret, encrypt_secret

log = logging.getLogger('wanmon')

DEFAULTS: dict[str, Any] = {
    # Verbindung
    'host': '', 'username': '', 'password_encrypted': '', 'remember_password': True,
    'site': 'default', 'poll_seconds': 2.0, 'tls_mode': 'pin', 'tls_fingerprint': '',
    # Anzeige
    'language': 'de', 'theme': 'UniFi', 'theme_light': 'Hell', 'follow_windows_theme': False,
    'units': 'bits', 'chart_range': '5m', 'visible_wans': [], 'wan_names': {},
    'always_on_top': False, 'start_minimized': False, 'minimize_to_tray': True, 'close_to_tray': False,
    'mini_window': False, 'mini_x': -1, 'mini_y': -1, 'tray_values': True,
    # Tarif (Mbit/s, 0 = aus)
    'plans': {},
    # Verlauf
    'history_enabled': True, 'history_days': 30,
    # Benachrichtigungen und Alarme
    'notify_offline': True, 'notify_failover': True, 'notify_recovered': True,
    'alert_low_enabled': False, 'alert_low_mbps': 100.0, 'alert_low_minutes': 5,
    'alert_latency_enabled': False, 'alert_latency_ms': 80.0, 'alert_latency_minutes': 2,
    'alert_cooldown_minutes': 30, 'webhook_url': '',
    # System
    'autostart': False, 'check_updates': True, 'skipped_version': '',
    'window_width': 1100, 'window_height': 360, 'window_x': 120, 'window_y': 120,
}

CHOICES: dict[str, tuple[Any, ...]] = {
    'tls_mode': ('pin', 'ca', 'off'),
    'language': ('de', 'en'),
    'units': ('bits', 'bps', 'mbit', 'gbit', 'bytes', 'mbyte', 'bytes_bin'),
    'chart_range': ('5m', '1h', '24h', '7d', '30d'),
}

RANGES: dict[str, tuple[float, float]] = {  # (Bereich in Sekunden, Breite einer Saeule/Punkt)
    '5m': (300, 2), '1h': (3600, 15), '24h': (86400, 300), '7d': (604800, 1800), '30d': (2592000, 7200),
}
LIMITS: dict[str, tuple[float, float]] = {
    'poll_seconds': (1.0, 60.0), 'history_days': (1, 365), 'alert_low_mbps': (0.1, 100000), 'alert_low_minutes': (1, 240),
    'alert_latency_ms': (1, 10000), 'alert_latency_minutes': (1, 240), 'alert_cooldown_minutes': (1, 1440),
    'window_width': (220, 10000), 'window_height': (120, 10000),
}
SECRET_KEYS = {'password', 'password_encrypted'}


def normalize(loaded: dict[str, Any]) -> dict[str, Any]:
    """Unbekannte Schluessel verwerfen, fehlende ergaenzen, falsche Typen und Werte auf Standard setzen."""
    config = deepcopy(DEFAULTS)
    for key, default in DEFAULTS.items():
        if key not in loaded:
            continue
        value = loaded[key]
        if isinstance(default, bool):
            if isinstance(value, bool):
                config[key] = value
        elif isinstance(default, (int, float)):
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                low, high = LIMITS.get(key, (float('-inf'), float('inf')))
                value = min(high, max(low, value))
                config[key] = int(value) if isinstance(default, int) else float(value)
        elif isinstance(default, str):
            if isinstance(value, str) and (key not in CHOICES or value in CHOICES[key]):
                config[key] = value
        elif isinstance(default, list):
            if isinstance(value, list):
                config[key] = [int(v) for v in value if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 8]
        elif isinstance(default, dict):
            if isinstance(value, dict):
                config[key] = _normalize_map(key, value)
    # Uebernahme aus 1.x
    if 'show_wan2' in loaded and 'visible_wans' not in loaded:
        config['visible_wans'] = [1, 2] if loaded.get('show_wan2') else [1]
    if 'minimize_to_tray' in loaded and isinstance(loaded['minimize_to_tray'], bool):
        config['minimize_to_tray'] = loaded['minimize_to_tray']
    return config


def _normalize_map(key: str, value: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for wan, entry in value.items():
        if not str(wan).isdigit():
            continue
        if key == 'wan_names' and isinstance(entry, str):
            result[str(wan)] = entry.strip()[:24]
        elif key == 'plans' and isinstance(entry, dict):
            plan = {}
            for direction in ('down', 'up'):
                number = entry.get(direction)
                if isinstance(number, (int, float)) and not isinstance(number, bool) and number >= 0:
                    plan[direction] = float(number)
            result[str(wan)] = plan
    return result


def load() -> dict[str, Any]:
    path = paths.config_path()
    if not path.exists():
        for legacy in paths.legacy_config_paths():
            if legacy.exists() and legacy != path:
                try:
                    path.write_text(legacy.read_text(encoding='utf-8'), encoding='utf-8')
                    log.info('Einstellungen aus %s uebernommen', legacy)
                    break
                except OSError:
                    pass
    loaded: dict[str, Any] = {}
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError) as exc:
            log.warning('Einstellungen nicht lesbar, Standardwerte werden genutzt: %s', exc)
    if not isinstance(loaded, dict):
        loaded = {}
    config = normalize(loaded)
    config['password'] = decrypt_secret(config['password_encrypted'])
    return config


def save(config: dict[str, Any]) -> None:
    data = normalize(config)
    data['password_encrypted'] = ''
    if config.get('remember_password') and config.get('password'):
        try:
            data['password_encrypted'] = encrypt_secret(config['password'])
        except OSError as exc:
            log.warning('Passwort konnte nicht verschluesselt werden: %s', exc)
    path = paths.config_path()
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path)


def export_settings(config: dict[str, Any], target: Path) -> None:
    data = {k: v for k, v in normalize(config).items() if k not in SECRET_KEYS and k != 'tls_fingerprint'}
    target.write_text(json.dumps({'udm_wan_speed_monitor_settings': 1, **data}, indent=2, ensure_ascii=False), encoding='utf-8')


def import_settings(current: dict[str, Any], source: Path) -> dict[str, Any]:
    loaded = json.loads(source.read_text(encoding='utf-8-sig'))
    if not isinstance(loaded, dict) or 'udm_wan_speed_monitor_settings' not in loaded:
        raise ValueError('Keine Einstellungsdatei des UDM WAN Speed Monitor.')
    merged = {**current, **{k: v for k, v in loaded.items() if k not in SECRET_KEYS}}
    result = normalize(merged)
    result['password'] = current.get('password', '')
    result['tls_fingerprint'] = current.get('tls_fingerprint', '') if merged.get('host') == current.get('host') else ''
    return result


def plan_for(config: dict[str, Any], wan: int, direction: str) -> float:
    """Gebuchte Bandbreite in bit/s, 0 wenn nicht gesetzt."""
    return float(config.get('plans', {}).get(str(wan), {}).get(direction, 0.0)) * 1_000_000.0


def wan_name(config: dict[str, Any], wan: int) -> str:
    return config.get('wan_names', {}).get(str(wan)) or f'WAN {wan}'
