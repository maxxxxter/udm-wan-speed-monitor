"""Einstellungen: laden, pruefen, speichern (atomar), Migration aus Version 1.x, Export ohne Passwort."""
from __future__ import annotations

import json
import logging
import math
import os
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any

from . import paths
from .quality import valid_target
from .winapi import decrypt_secret, encrypt_secret

log = logging.getLogger('wanmon')

DEFAULTS: dict[str, Any] = {
    # Verbindung
    'host': '', 'username': '', 'password_encrypted': '', 'remember_password': True,
    'site': 'default', 'poll_seconds': 2.0, 'tls_mode': 'pin', 'tls_fingerprint': '',
    'auth_mode': 'password', 'api_key_encrypted': '', 'realtime': True,
    'routers': [],  # weitere Router: id, name, host, auth_mode, username, password_encrypted, api_key_encrypted, site, tls_mode, tls_fingerprint
    'router_next_id': 1,  # naechste freie Router-Kennung; Kennungen werden moeglichst nicht wiederverwendet
    # Anzeige
    'language': 'de', 'theme': 'UniFi', 'theme_light': 'Hell', 'follow_windows_theme': False,
    'units': 'bits', 'chart_range': '5m', 'visible_wans': [], 'wan_names': {},
    'always_on_top': False, 'start_minimized': False, 'minimize_to_tray': True, 'close_to_tray': False,
    'mini_window': False, 'mini_desktop': False, 'mini_x': -1, 'mini_y': -1,
    'mini_width': 0, 'mini_height': 0,  # eigene Groesse des Mini-Fensters/Widgets in Pixeln, 0 = automatisch
    'main_desktop': False,  # Hauptfenster am Desktop festgepinnt (hinter allen Fenstern)
    'tray_values': True,
    # Tarif (Mbit/s, 0 = aus): down, up und optional down_normal, down_min, up_normal, up_min
    'plans': {},
    # Datenvolumen: Limit in GB je WAN, Stichtag des Abrechnungszeitraums
    'volume_limits': {}, 'billing_day': 1, 'alert_volume': True,
    # Leitungsqualitaet (eigener Ping) und Speedtests
    'quality_enabled': True, 'quality_target': '1.1.1.1', 'quality_gateway_check': True, 'alert_loss_enabled': False, 'alert_loss_pct': 2.0,
    'speedtest_every_hours': 0,
    'brake_enabled': False, 'brake_rule': 'Speedtest-Bremse', 'brake_active': False,
    'brake_active_rule': '',
    # Grossverbraucher
    'top_clients': True, 'top_expanded': False, 'heavy_share_pct': 25.0, 'heavy_min_mbps': 10.0,
    'plaintext_warn': True, 'plaintext_min_mb': 100.0,
    # Taskleisten-Anzeige
    'taskbar_widget': False, 'taskbar_x': -1, 'taskbar_y': -1,
    # Weitergabe an Prometheus und MQTT / Home Assistant
    'prometheus_enabled': False, 'prometheus_port': 9877, 'prometheus_lan': False,
    'mqtt_enabled': False, 'mqtt_host': '', 'mqtt_port': 1883, 'mqtt_username': '', 'mqtt_password_encrypted': '',
    'mqtt_prefix': 'udm_wan', 'mqtt_tls': False,
    # Extras: Ampel, Warnungen, Berichte, Strom sparen
    'call_light': False, 'notify_new_devices': False, 'known_devices': [], 'failover_measure': False,
    'notify_ip_change': True, 'weekly_report': True, 'weekly_last': 0.0, 'power_saver': True,
    # Verlauf
    'history_enabled': True, 'history_days': 30, 'router_backfill': True,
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
    'auth_mode': ('password', 'api_key'),
    'units': ('bits', 'bps', 'mbit', 'gbit', 'bytes', 'mbyte', 'bytes_bin'),
    'chart_range': ('5m', '1h', '24h', '7d', '30d'),
}

RANGES: dict[str, tuple[float, float]] = {  # (Bereich in Sekunden, Breite einer Saeule/Punkt)
    '5m': (300, 2), '1h': (3600, 15), '24h': (86400, 300), '7d': (604800, 1800), '30d': (2592000, 7200),
}
LIMITS: dict[str, tuple[float, float]] = {
    'poll_seconds': (1.0, 60.0), 'history_days': (1, 365), 'alert_low_mbps': (0.1, 100000), 'alert_low_minutes': (1, 240),
    'alert_latency_ms': (1, 10000), 'alert_latency_minutes': (1, 240), 'alert_cooldown_minutes': (1, 1440),
    'window_width': (220, 10000), 'window_height': (120, 10000), 'mini_width': (0, 10000), 'mini_height': (0, 10000),
    'billing_day': (1, 28), 'alert_loss_pct': (0.1, 100), 'speedtest_every_hours': (0, 24), 'heavy_share_pct': (5, 100),
    'heavy_min_mbps': (0, 100000), 'router_next_id': (1, 100), 'plaintext_min_mb': (10, 100000),
    'prometheus_port': (1024, 65535), 'mqtt_port': (1, 65535),
}
SECRET_KEYS = {'password', 'password_encrypted', 'api_key', 'api_key_encrypted', 'mqtt_password', 'mqtt_password_encrypted'}
ROUTER_OFFSET = 100  # WAN 2 des Routers mit Kennung 1 heisst intern 102
MAX_ROUTERS = 4
MAX_ROUTER_ID = 99   # Kennungen 1..99; WAN-Nummern bis 9999. So grosszuegig, dass Kennungen praktisch nie wiederverwendet werden


def _number(value: Any) -> bool:
    """Endliche Zahl, die sich als float darstellen laesst (kein bool, kein inf/nan wie 1e309, keine Riesen-Ganzzahl)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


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
            if _number(value):
                low, high = LIMITS.get(key, (float('-inf'), float('inf')))
                value = min(high, max(low, value))
                config[key] = int(value) if isinstance(default, int) else float(value)
        elif isinstance(default, str):
            if isinstance(value, str) and (key not in CHOICES or value in CHOICES[key]):
                if key == 'quality_target' and not valid_target(value.strip()):
                    continue   # kein Hostname/IP: Standardziel behalten
                config[key] = value.strip() if key == 'quality_target' else value
        elif key == 'routers':
            if isinstance(value, list):
                config[key] = [_normalize_router(r) for r in value if isinstance(r, dict)][:MAX_ROUTERS]
        elif key == 'known_devices':
            if isinstance(value, list):
                config[key] = [str(v).lower()[:17] for v in value if isinstance(v, str)][:2000]
        elif isinstance(default, list):
            if isinstance(value, list):
                config[key] = [int(v) for v in value if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 9999]
        elif isinstance(default, dict) and isinstance(value, dict):
            config[key] = _normalize_map(key, value)
    # Uebernahme aus 1.x
    if 'show_wan2' in loaded and 'visible_wans' not in loaded:
        config['visible_wans'] = [1, 2] if loaded.get('show_wan2') else [1]
    if 'minimize_to_tray' in loaded and isinstance(loaded['minimize_to_tray'], bool):
        config['minimize_to_tray'] = loaded['minimize_to_tray']
    # Bis 2.0.1 hing die Router-Nummer an der Position in der Liste: alte Eintraege behalten genau diese Nummer
    ensure_router_ids(config, legacy='router_next_id' not in loaded)
    return config


def ensure_router_ids(config: dict[str, Any], legacy: bool = False) -> None:
    """Gibt jedem weiteren Router eine feste Kennung (1..99). Vorhandene bleiben, auch wenn ein anderer Router
    entfernt wird; daran haengen die WAN-Nummern (Kennung * 100 + WAN) im Verlauf und in den Einstellungen.
    Neue Router bekommen moeglichst eine noch nie vergebene Kennung, damit sie keinen fremden Verlauf erben.
    ``legacy``: Einstellungen aus 2.0.1 oder aelter, dort war die Nummer die Position in der Liste."""
    routers = config.get('routers', [])
    used: set[int] = set()
    for router in routers:
        rid = router.get('id')
        if isinstance(rid, int) and not isinstance(rid, bool) and 1 <= rid <= MAX_ROUTER_ID and rid not in used:
            used.add(rid)
        else:
            router.pop('id', None)
    next_id = config.get('router_next_id', 1)
    if not isinstance(next_id, int) or isinstance(next_id, bool):
        next_id = 1
    for position, router in enumerate(routers, start=1):
        if 'id' in router:
            continue
        if legacy and position not in used:
            rid = position
        else:
            free = [i for i in range(1, MAX_ROUTER_ID + 1) if i not in used]
            rid = next((i for i in free if i >= next_id), free[0])
        router['id'] = rid
        used.add(rid)
        if not legacy:
            next_id = max(next_id, rid + 1)
    config['router_next_id'] = min(MAX_ROUTER_ID + 1, max([next_id, *(i + 1 for i in used)]))


def reserve_router_ids(config: dict[str, Any], wans: Any) -> None:
    """Kennungen, unter denen schon Verlauf liegt, nicht an neue Router vergeben (soweit noch Kennungen frei sind)."""
    highest = max((int(w) // ROUTER_OFFSET for w in wans), default=0)
    if highest:
        config['router_next_id'] = min(MAX_ROUTER_ID + 1, max(config.get('router_next_id', 1), highest + 1))


def router_ids(config: dict[str, Any]) -> list[int]:
    """Kennungen der eingetragenen weiteren Router in Listenreihenfolge."""
    return [r['id'] for r in config.get('routers', []) if isinstance(r.get('id'), int)]


def router_entry(config: dict[str, Any], rid: int) -> dict[str, Any] | None:
    """Eintrag des weiteren Routers mit dieser Kennung, None fuer den Hauptrouter oder unbekannte Kennungen."""
    if not rid:
        return None
    return next((r for r in config.get('routers', []) if r.get('id') == rid), None)


def router_label(config: dict[str, Any], rid: int) -> str:
    """Name eines Routers; ohne Namen 'Router n' nach Position (Hauptrouter = Router 1)."""
    if not rid:
        return 'Router 1'
    routers = config.get('routers', [])
    for position, router in enumerate(routers, start=2):
        if router.get('id') == rid:
            return router.get('name') or f'Router {position}'
    return f'Router {rid + 1}'


def prune_router_wans(config: dict[str, Any], removed: set[int]) -> None:
    """Entfernt Namen, Tarife, Volumenlimits und Sichtbarkeit der Leitungen entfernter Router."""
    if not removed:
        return

    def gone(wan: Any) -> bool:
        try:
            return int(wan) // ROUTER_OFFSET in removed
        except (TypeError, ValueError):
            return False
    for key in ('wan_names', 'plans', 'volume_limits'):
        config[key] = {k: v for k, v in config.get(key, {}).items() if not gone(k)}
    config['visible_wans'] = [w for w in config.get('visible_wans', []) if not gone(w)]


ROUTER_FIELDS = {'name': '', 'host': '', 'auth_mode': 'password', 'username': '', 'password_encrypted': '',
                 'api_key_encrypted': '', 'site': 'default', 'tls_mode': 'pin', 'tls_fingerprint': '',
                 'role': 'parallel', 'enabled': 'on'}
ROUTER_CHOICES = {'role': ('parallel', 'standby'), 'enabled': ('on', 'off')}


def _normalize_router(value: dict[str, Any]) -> dict[str, Any]:
    router = {}
    for key, default in ROUTER_FIELDS.items():
        item = value.get(key, default)
        if not isinstance(item, str) or (key in CHOICES and item not in CHOICES[key]) \
                or (key in ROUTER_CHOICES and item not in ROUTER_CHOICES[key]):
            item = default
        router[key] = item.strip()[:200] if key not in ('password_encrypted', 'api_key_encrypted') else item
    router['name'] = router['name'][:24]
    rid = value.get('id')
    if isinstance(rid, int) and not isinstance(rid, bool) and 1 <= rid <= MAX_ROUTER_ID:
        router['id'] = rid
    # Klartext-Geheimnisse gibt es nur zur Laufzeit
    for secret in ('password', 'api_key'):
        if isinstance(value.get(secret), str):
            router[secret] = value[secret]
    return router


def router_secrets_decrypt(router: dict[str, Any]) -> dict[str, Any]:
    router = dict(router)
    router['password'] = decrypt_secret(router.get('password_encrypted', ''))
    router['api_key'] = decrypt_secret(router.get('api_key_encrypted', ''))
    return router


def _normalize_map(key: str, value: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for wan, entry in value.items():
        if not str(wan).isdigit():
            continue
        if key == 'wan_names' and isinstance(entry, str):
            result[str(wan)] = entry.strip()[:24]
        elif key == 'volume_limits' and _number(entry) and entry > 0:
            result[str(wan)] = float(min(entry, 1e6))
        elif key == 'plans' and isinstance(entry, dict):
            plan = {}
            for direction in ('down', 'up', 'down_normal', 'down_min', 'up_normal', 'up_min'):
                number = entry.get(direction)
                if _number(number) and number >= 0:
                    plan[direction] = float(number)
            result[str(wan)] = plan
    return result


# Laden ist an einem Lesefehler gescheitert: Die Datei auf der Platte ist vermutlich in Ordnung, die App laeuft aber
# mit Standardwerten. Vor dem ersten Speichern wird sie deshalb gesichert statt still ueberschrieben.
_unread_config = False


def _keep_broken(path: Path) -> None:
    """Beschaedigte Einstellungen beiseitelegen, damit das naechste Speichern sie nicht ueberschreibt."""
    if isinstance(path, Path) and path.is_file():
        backup = paths.backup_path(path)
        try:
            path.rename(backup)
            log.warning('Beschaedigte Einstellungen gesichert als %s', backup.name)
        except OSError as exc:
            log.warning('Beschaedigte Einstellungen nicht gesichert: %s', exc)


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
        except OSError as exc:   # voruebergehend gesperrt o. ae.: Datei jetzt nicht anfassen, erst vor dem Speichern sichern
            log.warning('Einstellungen nicht lesbar, Standardwerte werden genutzt: %s', exc)
            global _unread_config
            _unread_config = True
        except ValueError as exc:   # kaputtes JSON: sichern, bevor das naechste Speichern es ueberschreibt
            log.warning('Einstellungen beschaedigt, Standardwerte werden genutzt: %s', exc)
            _keep_broken(path)
        else:
            if not isinstance(loaded, dict):
                log.warning('Einstellungen haben ein unerwartetes Format, Standardwerte werden genutzt')
                _keep_broken(path)
    if not isinstance(loaded, dict):
        loaded = {}
    config = normalize(loaded)
    config['password'] = decrypt_secret(config['password_encrypted'])
    config['api_key'] = decrypt_secret(config['api_key_encrypted'])
    config['mqtt_password'] = decrypt_secret(config['mqtt_password_encrypted'])
    config['routers'] = [router_secrets_decrypt(r) for r in config['routers']]
    return config


def _encrypt(value: str) -> str:
    """Verschluesseln; ein Fehler wird weitergereicht, damit save() nicht ein leeres Geheimnis speichert."""
    return encrypt_secret(value) if value else ''


def known_secrets(config: dict[str, Any]) -> tuple[str, ...]:
    """Alle Passwoerter und Schluessel aus den Einstellungen (Hauptrouter, weitere Router, MQTT), zum Schwaerzen."""
    entries = [config, *[r for r in config.get('routers', []) if isinstance(r, dict)]]
    values = [e.get(k) for e in entries for k in ('password', 'api_key')] + [config.get('mqtt_password')]
    return tuple(v for v in values if isinstance(v, str) and v)


def save(config: dict[str, Any]) -> None:
    ensure_router_ids(config)   # neue Router bekommen ihre Kennung auch im laufenden Programm
    data = normalize(config)
    remember = bool(config.get('remember_password'))
    try:
        _encrypt_into(data, config, remember)
    except OSError as exc:
        # Lieber gar nicht speichern als die gespeicherten Zugangsdaten durch leere Werte zu ersetzen
        log.warning('Einstellungen nicht gespeichert, Zugangsdaten liessen sich nicht verschluesseln: %s', exc)
        return
    _write(data)


def _encrypt_into(data: dict[str, Any], config: dict[str, Any], remember: bool) -> None:
    data['password_encrypted'] = _encrypt(config.get('password', '')) if remember else ''
    data['api_key_encrypted'] = _encrypt(config.get('api_key', '')) if remember else ''
    data['mqtt_password_encrypted'] = _encrypt(config.get('mqtt_password', ''))
    routers = []
    for entry in data['routers']:
        router = {k: v for k, v in entry.items() if k not in ('password', 'api_key')}
        source = next((r for r in config.get('routers', []) if r.get('id') == router.get('id')), None) or \
            next((r for r in config.get('routers', []) if r.get('host') == router['host'] and r.get('name') == router['name']), {})
        router['password_encrypted'] = _encrypt(source.get('password', '')) if remember else ''
        router['api_key_encrypted'] = _encrypt(source.get('api_key', '')) if remember else ''
        routers.append(router)
    data['routers'] = routers


def _write(data: dict[str, Any]) -> None:
    path = paths.config_path()
    global _unread_config
    if _unread_config and path.exists():
        backup = paths.backup_path(path)
        try:
            path.rename(backup)
        except OSError as exc:
            log.warning('Einstellungen nicht gespeichert, die alte Datei liess sich nicht sichern: %s', exc)
            return
        log.warning('Nicht lesbare Einstellungen vor dem Speichern gesichert als %s', backup.name)
    _unread_config = False
    # eindeutiger Name: zwei Prozesse (oder Threads) duerfen sich die halbfertige Datei nie teilen
    tmp = path.with_name(f'{path.stem}.{os.getpid()}.{threading.get_ident()}.tmp')
    try:
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


EXPORT_SKIP = {'tls_fingerprint', 'webhook_url', 'brake_active', 'brake_active_rule'}


def export_settings(config: dict[str, Any], target: Path) -> None:
    data = {k: v for k, v in normalize(config).items() if k not in SECRET_KEYS and k not in EXPORT_SKIP}
    data['routers'] = [{k: v for k, v in r.items() if (k in ROUTER_FIELDS or k == 'id') and k not in SECRET_KEYS and k != 'tls_fingerprint'}
                       for r in data.get('routers', [])]
    target.write_text(json.dumps({'udm_wan_speed_monitor_settings': 1, **data}, indent=2, ensure_ascii=False), encoding='utf-8')


# Schalter, mit denen Werte den PC verlassen oder die App auf den Router schreibt: ein Import darf sie nicht still
# einschalten oder ihr Ziel aendern, nur nach eigener Bestaetigung (``allow_sharing``)
SHARING_KEYS = ('mqtt_enabled', 'mqtt_host', 'mqtt_port', 'mqtt_username', 'mqtt_tls', 'mqtt_prefix',
                'prometheus_enabled', 'prometheus_port', 'prometheus_lan', 'brake_enabled', 'brake_rule')


def sharing_changes(current: dict[str, Any], source: Path) -> list[str]:
    """Welche Weitergabe die Datei neu einschalten oder umlenken wuerde (fuer die Rueckfrage vor dem Import)."""
    loaded = json.loads(source.read_text(encoding='utf-8-sig'))
    if not isinstance(loaded, dict):
        return []
    new, old = normalize({**current, **{k: v for k, v in loaded.items() if k in SHARING_KEYS}}), normalize(dict(current))
    found = []
    if new['mqtt_enabled'] and (not old['mqtt_enabled'] or any(new[k] != old[k] for k in SHARING_KEYS if k.startswith('mqtt_'))):
        found.append(f"MQTT → {new['mqtt_host']}:{new['mqtt_port']}")
    if new['prometheus_enabled'] and (not old['prometheus_enabled'] or new['prometheus_lan'] != old['prometheus_lan']
                                      or new['prometheus_port'] != old['prometheus_port']):
        found.append(f"Prometheus :{new['prometheus_port']}" + (' (LAN)' if new['prometheus_lan'] else ''))
    if new['brake_enabled'] and (not old['brake_enabled'] or new['brake_rule'] != old['brake_rule']):
        found.append(f"Speedtest-Bremse ({new['brake_rule']})")
    return found


def import_settings(current: dict[str, Any], source: Path, allow_sharing: bool = False) -> dict[str, Any]:
    loaded = json.loads(source.read_text(encoding='utf-8-sig'))
    if not isinstance(loaded, dict) or 'udm_wan_speed_monitor_settings' not in loaded:
        raise ValueError('Keine Einstellungsdatei des UDM WAN Speed Monitor.')
    if not allow_sharing:
        loaded = {k: v for k, v in loaded.items() if k not in SHARING_KEYS}
    merged = {**current, **{k: v for k, v in loaded.items() if k not in SECRET_KEYS and k not in EXPORT_SKIP}}
    result = normalize(merged)
    before = normalize(dict(current))   # nach der Normalisierung vergleichen, damit z. B. 1 statt true nichts umgeht
    same_router = (normalize_host_key(result.get('host')) == normalize_host_key(before.get('host'))
                   and result.get('username') == before.get('username'))
    # Gespeicherte Geheimnisse nur behalten, wenn das Ziel gleich bleibt; sonst neu abfragen
    result['password'] = current.get('password', '') if same_router else ''
    result['api_key'] = current.get('api_key', '') if same_router else ''
    result['tls_fingerprint'] = current.get('tls_fingerprint', '') if same_router else ''
    same_broker = all(type(result.get(k)) is type(before.get(k)) and result.get(k) == before.get(k)
                      for k in ('mqtt_host', 'mqtt_port', 'mqtt_username', 'mqtt_tls'))
    result['mqtt_password'] = current.get('mqtt_password', '') if same_broker else ''
    result['webhook_url'] = current.get('webhook_url', '')
    # Zertifikatspruefung nie per Import abschwaechen: der eigene Modus bleibt
    result['tls_mode'] = before.get('tls_mode', result.get('tls_mode'))
    result['routers'] = current.get('routers', [])
    result['router_next_id'] = before.get('router_next_id', result.get('router_next_id', 1))
    # Leitungseinstellungen weiterer Router gehoeren zu deren Kennung in der exportierten Datei. Ueber Adresse und Name
    # auf die hiesigen Kennungen abbilden; Leitungen von Routern, die es hier nicht gibt, fallen weg.
    _remap_router_wans(result, loaded.get('routers'), current.get('routers', []), before)
    return result


def _remap_router_wans(config: dict[str, Any], exported: Any, local: list[dict[str, Any]], current: dict[str, Any]) -> None:
    def identity(router: dict[str, Any]) -> tuple[str, str, str]:
        return (normalize_host_key(router.get('host')), str(router.get('name', '')).strip()[:24],
                str(router.get('site') or 'default').strip())
    # Nur eindeutige Paare zuordnen: gibt es dieselbe Identitaet mehrfach, lieber nichts uebernehmen als falsch
    local_by_key: dict[tuple, list[int]] = {}
    for router in local:
        if isinstance(router.get('id'), int):
            local_by_key.setdefault(identity(router), []).append(router['id'])
    exported_by_key: dict[tuple, list[int]] = {}
    if isinstance(exported, list):
        for position, router in enumerate(exported, start=1):
            if isinstance(router, dict):
                rid = router.get('id')
                source = rid if isinstance(rid, int) and not isinstance(rid, bool) else position   # Export aus 2.0.1: Position
                exported_by_key.setdefault(identity(router), []).append(source)
    mapping: dict[int, int] = {}
    for key, sources in exported_by_key.items():
        targets = local_by_key.get(key, [])
        if len(sources) == 1 and len(targets) == 1:
            mapping[sources[0]] = targets[0]

    def move(wan: Any) -> int | None:
        try:
            number = int(wan)
        except (TypeError, ValueError):
            return None
        router, index = divmod(number, ROUTER_OFFSET)
        if not router:
            return number
        target = mapping.get(router)
        return None if target is None else target * ROUTER_OFFSET + index

    untouched = {r['id'] for r in local if isinstance(r.get('id'), int)} - set(mapping.values())

    def mine(wan: Any) -> bool:
        try:
            return int(wan) // ROUTER_OFFSET in untouched
        except (TypeError, ValueError):
            return False
    for key in ('wan_names', 'plans', 'volume_limits'):
        moved = {}
        for wan, value in config.get(key, {}).items():
            target = move(wan)
            if target is not None:
                moved[str(target)] = value
        # Hiesige Router, die in der Datei nicht (eindeutig) vorkommen, behalten ihre Leitungseinstellungen
        moved.update({k: v for k, v in current.get(key, {}).items() if mine(k)})
        config[key] = moved
    # Sichtbarkeit nur uebernehmen, wenn sie sich vollstaendig auf hiesige Leitungen abbilden laesst und kein
    # hiesiger Router aussen vor bleibt; sonst bleibt die bisherige Auswahl dieses PCs
    imported_visible = config.get('visible_wans', [])
    mapped = [move(w) for w in imported_visible]
    if not untouched and all(m is not None for m in mapped):
        config['visible_wans'] = sorted({m for m in mapped if m is not None})
    else:
        config['visible_wans'] = list(current.get('visible_wans', []))


def normalize_host_key(host: Any) -> str:
    """Vergleichsschluessel: genau die Adresse, aus der der Client seine Anfragen baut. Nur der Hostname
    ist unabhaengig von Gross/Klein; jeder andere Unterschied (Pfad, Slash, Query) gilt als anderes Ziel."""
    from unifi_core.client import normalize_host
    url = normalize_host(str(host or ''))
    rest = url[len('https://'):]
    cut = min([k for k in (rest.find('/'), rest.find('?'), rest.find('#')) if k >= 0], default=len(rest))
    return 'https://' + rest[:cut].lower() + rest[cut:]


def plan_for(config: dict[str, Any], wan: int, direction: str) -> float:
    """Gebuchte Bandbreite in bit/s, 0 wenn nicht gesetzt."""
    return float(config.get('plans', {}).get(str(wan), {}).get(direction, 0.0)) * 1_000_000.0


def wan_name(config: dict[str, Any], wan: int) -> str:
    custom = config.get('wan_names', {}).get(str(wan))
    if custom:
        return custom
    router, index = divmod(wan, ROUTER_OFFSET)
    if router:
        return f'{router_label(config, router)} · WAN {index}'
    return f'WAN {index}'


def volume_limit(config: dict[str, Any], wan: int) -> float:
    """Monatslimit in Byte, 0 wenn keins gesetzt ist."""
    return float(config.get('volume_limits', {}).get(str(wan), 0.0)) * 1e9


def router_enabled(entry: dict[str, Any]) -> bool:
    return entry.get('enabled', 'on') != 'off'


def router_is_standby(config: dict[str, Any], router: int) -> bool:
    entry = router_entry(config, router)
    return entry is not None and entry.get('role') == 'standby'


def has_credentials(entry: dict[str, Any]) -> bool:
    if not entry.get('host'):
        return False
    if entry.get('auth_mode') == 'api_key':
        return bool(entry.get('api_key'))
    return bool(entry.get('username') and entry.get('password'))
