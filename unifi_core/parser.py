"""Auswertung der UniFi-Antworten (stat/device, stat/health) zu WAN-Messwerten.

Reine Funktionen ohne Netzwerkzugriff, damit sie mit gespeicherten Antworten getestet werden koennen.
Weg 1 liest das Gateway-Objekt strukturiert (wan1, wan2, wan3 ...). Liefert das nichts, sucht Weg 2
wie in Version 1.x heuristisch nach WAN-Schluesseln in beliebiger Tiefe.
"""
from __future__ import annotations

import re
import time
from typing import Any

from .model import Snapshot, WanReading

GATEWAY_TYPES = {'udm', 'ugw', 'uxg', 'ucg'}
WAN_KEY = re.compile(r'^wan(\d+)$')
RATE_ALIASES = {
    'down': ('rx_bytes-r', 'download_bps', 'xput_down', 'rx_rate', 'wan_rx_bps', 'throughput_down'),
    'up': ('tx_bytes-r', 'upload_bps', 'xput_up', 'tx_rate', 'wan_tx_bps', 'throughput_up'),
}
LATENCY_KEYS = ('latency', 'latency_ms', 'latency_average', 'avg_latency', 'ping', 'ping_ms', 'rtt', 'rtt_ms')


def wan_label(index: int) -> str:
    """UniFi benennt WAN 1 als ``WAN`` und weitere als ``WAN2``, ``WAN3`` ..."""
    return 'WAN' if index == 1 else f'WAN{index}'


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value.strip().lower().replace('ms', '').strip())
        except ValueError:
            return None
    if isinstance(value, (int, float)) and value >= 0:
        return float(value)
    return None


def to_bps(value: Any, key: str) -> float | None:
    number = _number(value)
    if number is None:
        return None
    key = key.lower()
    if 'bytes-r' in key:
        return number * 8.0
    if 'kbps' in key:
        return number * 1_000.0
    if 'mbps' in key or key.startswith('xput'):
        return number * 1_000_000.0
    if key.endswith('_bytes'):
        return None
    return number


def extract_rate(item: dict[str, Any], direction: str) -> float | None:
    for key in RATE_ALIASES[direction]:
        if key in item:
            rate = to_bps(item[key], key)
            if rate is not None:
                return rate
    return None


def extract_latency(item: dict[str, Any] | None) -> float | None:
    if not isinstance(item, dict):
        return None
    for key in LATENCY_KEYS:
        value = item.get(key)
        if isinstance(value, dict):
            value = value.get('avg', value.get('value'))
        number = _number(value)
        if number is not None:
            return number
    return None


def _first_known(*values: float | None) -> float | None:
    """Erster vorhandener Wert; anders als `or` zaehlt 0 als vorhanden."""
    return next((v for v in values if v is not None), None)


def _status_online(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.lower()
        if lowered in {'online', 'ok', 'up', 'connected', 'active'}:
            return True
        if lowered in {'offline', 'down', 'error', 'disconnected', 'unreachable'}:
            return False
    if isinstance(value, dict):
        for key in ('alive', 'up', 'online', 'status'):
            if key in value:
                return _status_online(value[key])
    return None


def find_gateway(device_payload: Any) -> dict[str, Any] | None:
    items = device_payload.get('data', []) if isinstance(device_payload, dict) else []
    fallback = None
    for item in items:
        if not isinstance(item, dict):
            continue
        has_wan = any(WAN_KEY.match(str(key)) and isinstance(value, dict) for key, value in item.items())
        if str(item.get('type', '')).lower() in GATEWAY_TYPES and has_wan:
            return item
        if has_wan and fallback is None:
            fallback = item
    return fallback


def _health_wan(health_payload: Any) -> dict[str, Any]:
    for item in health_payload.get('data', []) if isinstance(health_payload, dict) else []:
        if isinstance(item, dict) and str(item.get('subsystem', '')).lower() == 'wan':
            return item
    return {}


def _active_index(gateway: dict[str, Any], wans: dict[int, dict[str, Any]]) -> int | None:
    uplink = gateway.get('uplink') if isinstance(gateway.get('uplink'), dict) else {}
    comment = str(uplink.get('comment', '')).upper().replace(' ', '')
    for index in wans:
        if comment and comment == wan_label(index):
            return index
    ifname = uplink.get('name') or uplink.get('ifname')
    if ifname:
        for index, wan in wans.items():
            if wan.get('ifname') == ifname:
                return index
    for index, wan in wans.items():
        if wan.get('is_uplink') is True or wan.get('active') is True:
            return index
    return None


def parse_structured(device_payload: Any, health_payload: Any, now: float | None = None) -> Snapshot | None:
    gateway = find_gateway(device_payload)
    if gateway is None:
        return None
    now = time.time() if now is None else now
    wans: dict[int, dict[str, Any]] = {}
    for key, value in gateway.items():
        match = WAN_KEY.match(str(key))
        if match and isinstance(value, dict) and value.get('enable', True) is not False:
            wans[int(match.group(1))] = value
    if not wans:
        return None

    health = _health_wan(health_payload)
    status = gateway.get('last_wan_status') if isinstance(gateway.get('last_wan_status'), dict) else {}
    interfaces = gateway.get('last_wan_interfaces') if isinstance(gateway.get('last_wan_interfaces'), dict) else {}
    uptime = gateway.get('uptime_stats') or health.get('uptime_stats') or {}
    geo = gateway.get('geo_info') if isinstance(gateway.get('geo_info'), dict) else {}
    uplink = gateway.get('uplink') if isinstance(gateway.get('uplink'), dict) else {}
    active = _active_index(gateway, wans)

    readings: list[WanReading] = []
    for index in sorted(wans):
        wan = wans[index]
        label = wan_label(index)
        down = extract_rate(wan, 'down')
        up = extract_rate(wan, 'up')
        if index == active and (down is None or up is None):
            # nur fehlende Werte ergaenzen: eine gemeldete 0 ist ein echter Messwert
            down = _first_known(down, extract_rate(uplink, 'down'), extract_rate(health, 'down'))
            up = _first_known(up, extract_rate(uplink, 'up'), extract_rate(health, 'up'))
        online = _status_online(status.get(label))
        if online is None:
            online = _status_online(interfaces.get(label))
        if online is None and 'up' in wan:
            online = _status_online(wan['up'])
        latency = extract_latency(wan)
        if latency is None and isinstance(uptime, dict):
            latency = extract_latency(uptime.get(label))
        if latency is None and index == active:
            latency = _first_known(extract_latency(uplink), extract_latency(health))
        geo_entry = geo.get(label) if isinstance(geo.get(label), dict) else {}
        isp = str(geo_entry.get('isp_name') or wan.get('isp_name') or (health.get('isp_name') if index == active else '') or '')
        is_active = (index == active) if active is not None else None
        readings.append(WanReading(
            index=index,
            down_bps=down or 0.0,
            up_bps=up or 0.0,
            latency_ms=latency,
            online=online,
            active=is_active,
            ip=str(wan.get('ip') or ''),
            isp=isp,
            source='stat/device',
            # Fehlen beide Raten, ist 0 nur bei einer Leitung richtig, die sicher keinen Verkehr traegt. Fehlt nur eine,
            # bleibt die andere sichtbar und die fehlende zaehlt wie bisher als 0.
            rates_known=down is not None or up is not None or online is False or is_active is False,
        ))
    return Snapshot(timestamp=now, readings=readings, gateway=str(gateway.get('name') or gateway.get('model') or ''))


# --- Weg 2: Heuristik aus Version 1.x, verallgemeinert auf beliebig viele WANs -------------------

_LABEL_FIELDS = ('wan_name', 'name', 'display_name', 'ifname', 'interface', 'port_name', 'network', 'role',
                 'target', 'key', 'uplink', 'uplink_name', 'link_name', 'wan_role', 'type')
_LABEL = re.compile(r'^(?:wan|internet|uplink)(\d+)$')


def _label_index(text: Any) -> int | None:
    compact = str(text or '').strip().lower().replace('_', '').replace(' ', '').replace('-', '')
    match = _LABEL.match(compact)
    return int(match.group(1)) if match else None


def _generic_walk(value: Any, path: tuple[str, ...], found: dict[int, WanReading]) -> None:
    if isinstance(value, dict):
        index = None
        for field_name in _LABEL_FIELDS:
            index = _label_index(value.get(field_name))
            if index:
                break
        if index is None and path:
            index = _label_index(path[-1])
        if index:
            down, up = extract_rate(value, 'down'), extract_rate(value, 'up')
            latency = extract_latency(value)
            if down is not None or up is not None or latency is not None:
                current = found.get(index)
                total = (down or 0.0) + (up or 0.0)
                if current is None or total > current.down_bps + current.up_bps:
                    found[index] = WanReading(index, down or 0.0, up or 0.0,
                                              latency if latency is not None else (current.latency_ms if current else None),
                                              source='heuristic', rates_known=down is not None or up is not None)
                elif current.latency_ms is None and latency is not None:
                    current.latency_ms = latency
        for key, child in value.items():
            _generic_walk(child, (*path, str(key)), found)
    elif isinstance(value, list):
        for position, child in enumerate(value):
            _generic_walk(child, (*path, str(position)), found)


def parse_heuristic(*payloads: Any, now: float | None = None) -> Snapshot | None:
    found: dict[int, WanReading] = {}
    for payload in payloads:
        _generic_walk(payload, (), found)
    if not found:
        health = None
        for payload in payloads:
            health = _health_wan(payload) or health
        if health:
            down, up = extract_rate(health, 'down'), extract_rate(health, 'up')
            if down is not None or up is not None:
                found[1] = WanReading(1, down or 0.0, up or 0.0, extract_latency(health), active=True, source='stat/health',
                                      rates_known=down is not None or up is not None)
    if not found:
        return None
    return Snapshot(timestamp=time.time() if now is None else now, readings=[found[i] for i in sorted(found)])


def parse(device_payload: Any, health_payload: Any, now: float | None = None) -> Snapshot | None:
    return parse_structured(device_payload, health_payload, now) or parse_heuristic(health_payload, device_payload, now=now)
