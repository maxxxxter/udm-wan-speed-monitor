"""Lesetest gegen eine echte UDM: welche Verlaufs- und Ereignisdaten liefert der Router selbst?

Nur lesend. Nutzt die Zugangsdaten der installierten App (Hauptrouter) und schreibt die Antworten
anonymisiert in einen Ordner: oeffentliche IPs, MAC-Adressen, Geraete- und Ortsnamen werden ersetzt,
Passwoerter und Schluessel geschwaerzt. Die Ausgabe ist fuer Entwickler gedacht (Testdaten, Formate).

    python tools/udm_probe.py                # Ausgabe in .\\udm-probe-<Zeit>
    python tools/udm_probe.py --out D:\\x     # eigener Ordner
    python tools/udm_probe.py --config PFAD  # andere settings.json

Schreibt nichts auf dem Router. Einige Abfragen sind POST, weil UniFi Filter im Rumpf erwartet
(stat/report, system-log); sie lesen trotzdem nur.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib import parse as urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from unifi_core.client import UdmClient, UdmError, redact  # noqa: E402

DAY = 86400
REPORT_ATTRS = ['time', 'wan-rx_bytes', 'wan-tx_bytes', 'wan2-rx_bytes', 'wan2-tx_bytes', 'wan3-rx_bytes',
                'wan3-tx_bytes', 'rx_bytes', 'tx_bytes', 'wan-latency', 'wan2-latency', 'latency',
                'wan-availability', 'wan2-availability', 'wan-packet_loss', 'wan2-packet_loss', 'mem', 'cpu']
NAME_KEYS = {'name', 'hostname', 'display_name', 'device_name', 'client_name', 'guest_name', 'ssid', 'essid',
             'city', 'address', 'street', 'postal_code', 'zip', 'latitude', 'longitude', 'lat', 'long', 'lon',
             'owner', 'email', 'user', 'username', 'admin', 'note', 'usergroup_name', 'network_name'}
MAC = re.compile(r'\b([0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b', re.I)
IPV4 = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')
IPV6 = re.compile(r'(?<![\w:.])[0-9a-f:]*:[0-9a-f:]*:[0-9a-f:]*(?![\w:.])', re.I)   # Kandidaten, geprueft per ipaddress
CGNAT = ipaddress.ip_network('100.64.0.0/10')


PRIVATE_KEY = re.compile(r'(?i)(user|login|sso|anonymous|controller_id|device_id|serial|account|uuid|owner|phone)')
EVENT_KEY = re.compile(r'^[A-Za-z0-9_:.\-]{2,80}$')


def _private_key(key: str) -> bool:
    """Felder, deren Wert einer Person oder einem Vertrag zugeordnet werden kann (PPPoE-Login, Konto-Kennungen)."""
    return bool(PRIVATE_KEY.search(key)) and key.lower() not in {'user_agent', 'num_user', 'usergroup_id'}


def keep_event_keys(value: Any) -> Any:
    """``redact`` schwaerzt jedes Feld ``key``. Ereignisschluessel wie ``EVT_GW_WANTransition`` vorher retten."""
    if isinstance(value, dict):
        out = {k: keep_event_keys(v) for k, v in value.items()}
        if isinstance(value.get('key'), str) and EVENT_KEY.match(value['key']):
            out['event_code'] = value['key']
        return out
    if isinstance(value, list):
        return [keep_event_keys(v) for v in value]
    return value


class Anonymizer:
    """Ersetzt wiedererkennbare Werte konsistent (gleicher Wert -> gleicher Ersatz), Art der Adresse bleibt sichtbar."""

    def __init__(self) -> None:
        self.map: dict[str, str] = {}

    def _sub(self, kind: str, value: str, make) -> str:
        key = kind + value.lower()
        if key not in self.map:
            self.map[key] = make(sum(1 for k in self.map if k.startswith(kind)) + 1)
        return self.map[key]

    def ip4(self, match: re.Match) -> str:
        text = match.group(0)
        try:
            ip = ipaddress.ip_address(text)
        except ValueError:
            return text
        if ip.is_loopback or ip.is_unspecified or text.startswith('255.') or text in {'1.1.1.1', '8.8.8.8', '9.9.9.9'}:
            return text
        if ip in CGNAT:
            return self._sub('cg', text, lambda n: f'100.64.0.{n}')
        if ip.is_private:
            return self._sub('pv', text, lambda n: f'{text.split(".")[0]}.x.x.{n}')
        return self._sub('pu', text, lambda n: f'203.0.113.{n}')

    def ip6(self, match: re.Match) -> str:
        text = match.group(0)
        try:
            ip = ipaddress.IPv6Address(text)
        except ValueError:
            return text
        if ip.is_loopback or ip.is_unspecified:
            return text
        prefix = 'fe80' if ip.is_link_local else 'fd00' if ip.is_private else '2001:db8'
        return self._sub('v6', text, lambda n: f'{prefix}::{n:x}')

    def text(self, value: str) -> str:
        value = MAC.sub(lambda m: self._sub('mac', m.group(0), lambda n: f'00:00:5e:00:53:{n:02x}'), value)
        value = IPV6.sub(self.ip6, value)
        return IPV4.sub(self.ip4, value)

    def walk(self, value: Any, key: str = '', entity: bool = True) -> Any:
        if isinstance(value, dict):
            # Namen nur bei Objekten, die ein Geraet, einen Nutzer oder einen Ort beschreiben (mit Kennung, MAC oder IP).
            # Reine Messwert-Parameter wie {"name": "-67"} (Signalstaerke, Kanal) bleiben lesbar.
            is_entity = any(k in value for k in ('id', '_id', 'mac', 'ip', 'hostname', 'email', 'user_id'))
            return {k: '***' if _private_key(k) and v not in (None, '', [], {}) else self.walk(v, k, is_entity)
                    for k, v in value.items()}
        if isinstance(value, list):
            return [self.walk(v, key, entity) for v in value]
        if isinstance(value, str):
            if key.lower() in NAME_KEYS and value and (entity or key.lower() != 'name'):
                return self._sub('nm', value, lambda n: f'name-{n}')
            return self.text(value)
        if isinstance(value, (int, float)) and key.lower() in NAME_KEYS:
            return 0
        return value


def shape(value: Any, depth: int = 0) -> Any:
    """Kurzbeschreibung einer Antwort: Schluessel und Typen, Listen nur mit dem ersten Eintrag."""
    if depth > 6:
        return '…'
    if isinstance(value, dict):
        return {k: shape(v, depth + 1) for k, v in list(value.items())[:60]}
    if isinstance(value, list):
        return [f'{len(value)} Einträge', shape(value[0], depth + 1)] if value else []
    return type(value).__name__


def load_entry(config_path: str | None) -> dict[str, Any]:
    if config_path:
        import os
        os.environ['WANMON_DATA_DIR'] = str(Path(config_path).resolve().parent)
    from wanmonitor import config
    loaded = config.load()
    if not loaded.get('host'):
        raise SystemExit('Keine Router-Adresse in den Einstellungen gefunden. Pfad mit --config angeben.')
    return loaded


def make_client(entry: dict[str, Any]) -> UdmClient:
    use_key = entry.get('auth_mode') == 'api_key'
    mode = entry.get('tls_mode') if entry.get('tls_mode') in {'pin', 'ca', 'off'} else 'pin'
    if mode == 'pin' and not entry.get('tls_fingerprint'):
        raise SystemExit('Noch kein Zertifikat bestätigt. Bitte erst die App einmal verbinden.')
    return UdmClient(entry.get('host', ''), '' if use_key else entry.get('username', ''),
                     '' if use_key else entry.get('password', ''), entry.get('site') or 'default', mode,
                     entry.get('tls_fingerprint', ''), api_key=entry.get('api_key', '') if use_key else '', timeout=15.0)


def wan_ids(enriched: Any) -> list[str]:
    """Kennungen der WAN-Netze aus wan/enriched-configuration (Form ungeprueft, deshalb grosszuegig)."""
    found: list[str] = []
    items = enriched if isinstance(enriched, list) else enriched.get('data', []) if isinstance(enriched, dict) else []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        conf = item.get('configuration') if isinstance(item.get('configuration'), dict) else item
        for key in ('_id', 'id', 'wan_networkgroup', 'networkgroup'):
            value = conf.get(key)
            if isinstance(value, str) and value and value not in found:
                found.append(value)
                break
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out', default='')
    parser.add_argument('--config', default='')
    args = parser.parse_args()

    entry = load_entry(args.config or None)
    secrets = tuple(v for v in (entry.get('password'), entry.get('api_key')) if v)
    client = make_client(entry)
    site = urlparse.quote(client.site, safe='')
    out = Path(args.out or f'udm-probe-{time.strftime("%Y%m%d-%H%M%S")}')
    out.mkdir(parents=True, exist_ok=True)
    anon = Anonymizer()
    now_ms = int(time.time() * 1000)
    results: list[dict[str, Any]] = []

    def probe(name: str, path: str, payload: Any = None) -> Any:
        started = time.time()
        try:
            with client._lock:
                if not client.logged_in:
                    client.login()
                data = client._open(path, payload)
            status = 'ok'
        except UdmError as exc:
            data, status = None, f'Fehler: {exc}'
        except Exception as exc:   # Werkzeug: jeder Fehler wird nur notiert
            data, status = None, f'Fehler: {type(exc).__name__}: {exc}'
        clean = anon.walk(redact(keep_event_keys(data), secrets)) if data is not None else None
        size = len(json.dumps(clean)) if clean is not None else 0
        if clean is not None:
            (out / f'{name}.json').write_text(json.dumps(clean, indent=1, ensure_ascii=False), encoding='utf-8')
        results.append({'name': name, 'path': path, 'post': payload is not None, 'status': status,
                        'bytes': size, 'ms': round((time.time() - started) * 1000), 'shape': shape(clean)})
        print(f'{status[:60]:60} {name}')
        return data

    legacy = f'/proxy/network/api/s/{site}/'
    v2 = f'/proxy/network/v2/api/site/{site}/'

    probe('health', legacy + 'stat/health')
    probe('sysinfo', legacy + 'stat/sysinfo')
    for report, span in (('5minutes', DAY), ('hourly', 7 * DAY), ('daily', 30 * DAY)):
        body = {'attrs': REPORT_ATTRS, 'start': now_ms - span * 1000, 'end': now_ms}
        probe(f'report-{report}-gw', legacy + f'stat/report/{report}.gw', body)
        probe(f'report-{report}-site', legacy + f'stat/report/{report}.site', body)
    # Varianten, falls die Berichte oben leer bleiben: Standard-Attribute wie in bekannten Clients, Gateway-MAC,
    # Sekunden statt Millisekunden, Speedtest-Archiv, Dashboard-Verlauf der Oberflaeche
    gw_mac = ''
    try:
        from unifi_core.client import pick_gateway
        with client._lock:
            if not client.logged_in:
                client.login()
            devices = client._open(legacy + 'stat/device')
        gateway = pick_gateway(devices.get('data', []) if isinstance(devices, dict) else [])
        gw_mac = str((gateway or {}).get('mac') or '')
    except Exception as exc:   # Werkzeug
        print(f'Gateway-MAC nicht gelesen: {exc}')
    day_ms = {'start': now_ms - DAY * 1000, 'end': now_ms}
    probe('report-5minutes-gw-default', legacy + 'stat/report/5minutes.gw', {'attrs': ['time', 'mem', 'cpu', 'loadavg_5'], **day_ms})
    probe('report-5minutes-site-default', legacy + 'stat/report/5minutes.site',
          {'attrs': ['bytes', 'wan-tx_bytes', 'wan-rx_bytes', 'wlan_bytes', 'num_sta', 'time'], **day_ms})
    if gw_mac:
        probe('report-5minutes-gw-mac', legacy + 'stat/report/5minutes.gw',
              {'attrs': ['time', 'wan-rx_bytes', 'wan-tx_bytes', 'wan2-rx_bytes', 'wan2-tx_bytes'], 'mac': gw_mac, **day_ms})
    probe('report-5minutes-site-seconds', legacy + 'stat/report/5minutes.site',
          {'attrs': ['bytes', 'wan-tx_bytes', 'wan-rx_bytes', 'time'], 'start': now_ms // 1000 - DAY, 'end': now_ms // 1000})
    probe('report-hourly-site-default', legacy + 'stat/report/hourly.site',
          {'attrs': ['bytes', 'wan-tx_bytes', 'wan-rx_bytes', 'num_sta', 'time'], 'start': now_ms - 7 * DAY * 1000, 'end': now_ms})
    probe('report-archive-speedtest', legacy + 'stat/report/archive.speedtest',
          {'attrs': ['xput_download', 'xput_upload', 'latency', 'time'], 'start': now_ms - 30 * DAY * 1000, 'end': now_ms})
    probe('aggregated-dashboard-24h', v2 + 'aggregated-dashboard?historySeconds=86400')
    probe('aggregated-dashboard-7d', v2 + 'aggregated-dashboard?historySeconds=604800')
    probe('event', legacy + 'stat/event?_limit=200')
    probe('alarm', legacy + 'stat/alarm?_limit=200')
    probe('list-alarm', legacy + 'list/alarm')
    enriched = probe('wan-enriched-configuration', v2 + 'wan/enriched-configuration')
    probe('wan-slas', v2 + 'wan-slas')
    probe('wan-load-balancing-status', v2 + 'wan/load-balancing/status')
    for i, wan in enumerate(wan_ids(enriched)[:4], 1):
        quoted = urlparse.quote(wan, safe='')
        probe(f'wan{i}-insights-overview', v2 + f'wan/{quoted}/insights/overview')
        probe(f'wan{i}-insights-history', v2 + f'wan/{quoted}/insights/history')
        probe(f'wan{i}-insights-history-24h', v2 + f'wan/{quoted}/insights/history?start={now_ms - DAY * 1000}&end={now_ms}')
    log_body = {'timestampFrom': now_ms - 7 * DAY * 1000, 'timestampTo': now_ms, 'pageSize': 200, 'pageNumber': 0}
    for kind in ('all', 'critical', 'device-alert', 'internet'):
        probe(f'system-log-{kind}', v2 + f'system-log/{kind}', log_body)
    catalog = probe('system-log-setting', v2 + 'system-log/setting')
    wanted = re.compile(r'(?i)(wan|internet|isp|failover|uplink|offline|outage|speed|latency|packet|ip_change|ipchange)')
    names = sorted({m for m in re.findall(r'"([A-Z][A-Z0-9_]{3,})"', json.dumps(catalog or {})) if wanted.search(m)})
    (out / 'system-log-wan-event-names.json').write_text(json.dumps(names, indent=1), encoding='utf-8')
    # Alle Seiten der letzten 7 Tage: nur Zaehlung je Ereignisart, dazu jedes Ereignis zu WAN/Internet vollstaendig
    counts: dict[str, int] = {}
    wan_events: list[Any] = []
    for page in range(0, 50):
        try:
            with client._lock:
                data = client._open(v2 + 'system-log/all', dict(log_body, pageNumber=page))
        except Exception as exc:   # Werkzeug
            print(f'Seite {page}: {exc}')
            break
        items = data.get('data', []) if isinstance(data, dict) else []
        for item in items if isinstance(items, list) else []:
            name = str(item.get('event') or item.get('key') or '?')
            counts[name] = counts.get(name, 0) + 1
            if wanted.search(name) or wanted.search(str(item.get('category', ''))) or wanted.search(str(item.get('subcategory', ''))):
                wan_events.append(item)
        if not items or page + 1 >= int(data.get('total_page_count') or 0):
            break
    clean_events = anon.walk(redact(keep_event_keys(wan_events), secrets))
    (out / 'system-log-7d-counts.json').write_text(json.dumps({'counts': counts, 'wan_events': clean_events}, indent=1,
                                                              ensure_ascii=False), encoding='utf-8')
    print(f'{"ok":60} system-log 7 Tage: {sum(counts.values())} Einträge, {len(wan_events)} zu WAN/Internet')
    if client.api_key:
        sites = probe('integration-sites', '/proxy/network/integration/v1/sites')
        items = sites.get('data') if isinstance(sites, dict) else None
        if isinstance(items, list) and items and isinstance(items[0], dict):
            sid = urlparse.quote(str(items[0].get('id', '')), safe='')
            probe('integration-devices', f'/proxy/network/integration/v1/sites/{sid}/devices?limit=50')
    client.logout()

    summary = {'created': time.strftime('%Y-%m-%d %H:%M:%S'), 'auth': 'api_key' if client.api_key else 'password',
               'results': results}
    (out / 'summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f'\nFertig: {out.resolve()}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
