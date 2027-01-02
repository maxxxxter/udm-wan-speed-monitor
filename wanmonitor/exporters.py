"""Werte weitergeben: Prometheus-Endpunkt und MQTT mit Home-Assistant-Discovery. Ohne Zusatzpakete.

Prometheus  http://<pc>:<port>/metrics, standardmaessig nur von diesem PC erreichbar (127.0.0.1)
MQTT        Zustand als JSON unter ``<prefix>/state``, Home Assistant legt die Sensoren automatisch an
"""
from __future__ import annotations

import json
import logging
import queue
import socket
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from collections.abc import Callable

log = logging.getLogger('wanmon')


# --- Prometheus ----------------------------------------------------------------------------------
def prometheus_text(state: dict[str, Any]) -> str:
    """``state`` wie von ``App.export_state``: wans (Liste), quality (dict) und gateway."""
    lines = []

    def metric(name: str, kind: str, help_text: str, samples: list[tuple[dict[str, str], float | None]]) -> None:
        values = [(labels, value) for labels, value in samples if value is not None]
        if not values:
            return
        lines.append(f'# HELP {name} {help_text}')
        lines.append(f'# TYPE {name} {kind}')
        for labels, value in values:
            label_text = ','.join(f'{k}="{_escape(v)}"' for k, v in labels.items())
            lines.append(f'{name}{{{label_text}}} {_number(value)}' if label_text else f'{name} {_number(value)}')

    wans = state.get('wans', [])
    lab = lambda w: {'wan': str(w['index']), 'name': w['name']}  # noqa: E731
    metric('udm_wan_download_bps', 'gauge', 'Aktueller Download in bit/s', [(lab(w), w['down_bps']) for w in wans])
    metric('udm_wan_upload_bps', 'gauge', 'Aktueller Upload in bit/s', [(lab(w), w['up_bps']) for w in wans])
    metric('udm_wan_latency_ms', 'gauge', 'Ping laut UDM in ms', [(lab(w), w.get('latency_ms')) for w in wans])
    metric('udm_wan_up', 'gauge', '1 = online, 0 = offline', [(lab(w), None if w.get('online') is None else int(bool(w['online']))) for w in wans])
    metric('udm_wan_active', 'gauge', '1 = traegt gerade den Verkehr',
           [(lab(w), None if w.get('active') is None else int(bool(w['active']))) for w in wans])
    metric('udm_wan_stale', 'gauge', '1 = seit einer Weile keine frischen Werte vom Router', [(lab(w), int(bool(w.get('stale')))) for w in wans])
    metric('udm_wan_period_bytes', 'gauge', 'Datenmenge im Abrechnungszeitraum', [(lab(w), w.get('period_bytes')) for w in wans])
    quality = state.get('quality') or {}
    metric('udm_internet_rtt_ms', 'gauge', 'Eigener Ping ins Internet', [({}, quality.get('rtt_ms'))])
    metric('udm_internet_jitter_ms', 'gauge', 'Jitter des eigenen Pings', [({}, quality.get('jitter_ms'))])
    metric('udm_internet_loss_percent', 'gauge', 'Paketverlust des eigenen Pings', [({}, quality.get('loss_pct'))])
    return '\n'.join(lines) + '\n'


def _mbps(bps: float | None) -> float | None:
    return None if bps is None else round(bps / 1e6, 2)


def _number(value: float) -> str:
    """Volle Genauigkeit statt der 6 Stellen von %g: ganze Zahlen ohne Komma, sonst die kuerzeste exakte Form."""
    number = float(value)
    if number.is_integer() and abs(number) < 1e15:
        return str(int(number))
    return repr(number)


def _escape(value: str) -> str:
    return str(value).replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ')



def recv_exact(sock, count: int) -> bytes:
    """Genau ``count`` Byte lesen (TCP darf Antworten zerteilen). Kuerzer nur, wenn die Gegenseite schliesst."""
    data = b''
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            break
        data += chunk
    return data

class PrometheusServer:
    def __init__(self, port: int, state: Callable[[], dict[str, Any]], bind: str = '127.0.0.1') -> None:
        provider = state

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path.split('?')[0] != '/metrics':
                    self.send_response(404)
                    self.end_headers()
                    return
                body = prometheus_text(provider()).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; version=0.0.4; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer((bind, port), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, name='prometheus', daemon=True).start()

    def stop(self) -> None:
        """Beendet die Schleife und gibt den Port sofort frei, damit ein Neustart auf demselben Port klappt."""
        self.server.shutdown()
        self.server.server_close()


# --- MQTT 3.1.1 (nur Publish, QoS 0) ---------------------------------------------------------------
def _string(value: str) -> bytes:
    data = value.encode('utf-8')
    return struct.pack('!H', len(data)) + data


def _remaining_length(length: int) -> bytes:
    out = bytearray()
    while True:
        byte, length = length % 128, length // 128
        out.append(byte | (0x80 if length else 0))
        if not length:
            return bytes(out)


def connect_packet(client_id: str, username: str = '', password: str = '', keepalive: int = 60,
                   will: tuple[str, str] | None = None) -> bytes:
    flags = 0x02  # clean session
    payload = _string(client_id)
    if will:
        flags |= 0x04 | 0x20  # Will, Will retain
        payload += _string(will[0]) + _string(will[1])
    if username:
        flags |= 0x80
        payload += _string(username)
        if password:
            flags |= 0x40
            payload += _string(password)
    variable = _string('MQTT') + bytes([4, flags]) + struct.pack('!H', keepalive)
    body = variable + payload
    return bytes([0x10]) + _remaining_length(len(body)) + body


def publish_packet(topic: str, payload: str, retain: bool = False) -> bytes:
    body = _string(topic) + payload.encode('utf-8')
    return bytes([0x30 | (0x01 if retain else 0)]) + _remaining_length(len(body)) + body


PINGREQ = b'\xc0\x00'
DISCONNECT = b'\xe0\x00'


def discovery_messages(prefix: str, wans: list[dict[str, Any]], device_name: str = 'UDM WAN Speed Monitor') -> list[tuple[str, str]]:
    """Home-Assistant-Discovery: ein Sensor je Wert, alle aus ``<prefix>/state``."""
    node = prefix.replace('/', '_')
    device = {'identifiers': [node], 'name': device_name, 'manufacturer': 'Radler Labs', 'model': 'UDM WAN Speed Monitor'}
    messages = []

    def sensor(key: str, name: str, template: str, unit: str, device_class: str | None = None, icon: str | None = None) -> None:
        config = {'name': name, 'unique_id': f'{node}_{key}', 'state_topic': f'{prefix}/state', 'value_template': template,
                  'unit_of_measurement': unit, 'state_class': 'measurement', 'availability_topic': f'{prefix}/status',
                  'device': device}
        if device_class:
            config['device_class'] = device_class
        if icon:
            config['icon'] = icon
        messages.append((f'homeassistant/sensor/{node}/{key}/config', json.dumps(config)))

    for wan in wans:
        i, name = wan['index'], wan['name']
        sensor(f'wan{i}_down', f'{name} Download', f"{{{{ value_json.wan{i}.down_mbps }}}}", 'Mbit/s', 'data_rate')
        sensor(f'wan{i}_up', f'{name} Upload', f"{{{{ value_json.wan{i}.up_mbps }}}}", 'Mbit/s', 'data_rate')
        sensor(f'wan{i}_ping', f'{name} Ping', f"{{{{ value_json.wan{i}.latency_ms }}}}", 'ms', 'duration')
    sensor('loss', 'Paketverlust', '{{ value_json.quality.loss_pct }}', '%', icon='mdi:lan-disconnect')
    sensor('jitter', 'Jitter', '{{ value_json.quality.jitter_ms }}', 'ms', 'duration')
    return messages


def state_payload(state: dict[str, Any]) -> str:
    data: dict[str, Any] = {'gateway': state.get('gateway', ''), 'quality': state.get('quality') or {}}
    for wan in state.get('wans', []):
        data[f"wan{wan['index']}"] = {
            'name': wan['name'], 'down_mbps': _mbps(wan.get('down_bps')), 'up_mbps': _mbps(wan.get('up_bps')),
            'latency_ms': wan.get('latency_ms'), 'online': wan.get('online'), 'active': wan.get('active'),
            'stale': bool(wan.get('stale')),
            'period_gb': None if wan.get('period_bytes') is None else round(wan['period_bytes'] / 1e9, 2)}
    return json.dumps(data)


class MqttPublisher:
    """Veroeffentlicht den Zustand hoechstens alle ``every`` Sekunden. Verbindet bei Fehlern im Hintergrund neu."""

    def __init__(self, host: str, port: int = 1883, username: str = '', password: str = '', prefix: str = 'udm_wan',
                 every: float = 5.0, tls: bool = False) -> None:
        self.host, self.port, self.username, self.password = host, port, username, password
        self.tls = tls or port == 8883   # 8883 ist der Standard-Port fuer MQTT ueber TLS
        self.prefix = prefix.strip('/') or 'udm_wan'
        self.every = every
        self.queue: queue.Queue = queue.Queue(maxsize=5)
        self.last = 0.0
        self.announced: set[int] = set()
        self._stop = threading.Event()
        threading.Thread(target=self._run, name='mqtt', daemon=True).start()

    def publish(self, state: dict[str, Any], force: bool = False) -> None:
        now = time.time()
        if now - self.last < self.every and not force:
            return
        self.last = now
        while True:
            try:
                self.queue.put_nowait(state)
                return
            except queue.Full:
                try:   # Verbindung haengt: den aeltesten Stand verwerfen, der neueste zaehlt
                    self.queue.get_nowait()
                except queue.Empty:
                    pass

    def stop(self) -> None:
        self._stop.set()
        while True:
            try:
                self.queue.put_nowait(None)
                return
            except queue.Full:
                try:
                    self.queue.get_nowait()
                except queue.Empty:
                    pass

    def _run(self) -> None:
        sock: socket.socket | None = None
        backoff = 5.0
        while not self._stop.is_set():
            try:
                state = self.queue.get(timeout=30)
            except queue.Empty:
                state = 'ping'
            if state is None:
                break
            try:
                if sock is None:
                    sock = socket.create_connection((self.host, self.port), timeout=10)
                    if self.tls:
                        import ssl
                        ctx = ssl.create_default_context()
                        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                        sock = ctx.wrap_socket(sock, server_hostname=self.host)
                    sock.sendall(connect_packet(f'udm-wan-{socket.gethostname()}'[:23], self.username, self.password,
                                                will=(f'{self.prefix}/status', 'offline')))
                    ack = recv_exact(sock, 4)
                    if len(ack) < 4 or ack[0] != 0x20 or ack[3] != 0:
                        raise OSError(f'MQTT-Anmeldung abgelehnt (Code {ack[3] if len(ack) > 3 else "?"})')
                    sock.sendall(publish_packet(f'{self.prefix}/status', 'online', retain=True))
                    self.announced.clear()
                    backoff = 5.0
                if state == 'ping':
                    sock.sendall(PINGREQ)
                    continue
                wans = state.get('wans', [])
                new = {w['index'] for w in wans} - self.announced
                if new:
                    for topic, payload in discovery_messages(self.prefix, wans):
                        sock.sendall(publish_packet(topic, payload, retain=True))
                    self.announced |= new
                sock.sendall(publish_packet(f'{self.prefix}/state', state_payload(state)))
            except OSError as exc:
                log.info('MQTT: %s', exc)
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass
                sock = None
                self._stop.wait(backoff)
                backoff = min(300.0, backoff * 2)
        if sock is not None:
            try:
                sock.sendall(publish_packet(f'{self.prefix}/status', 'offline', retain=True) + DISCONNECT)
                sock.close()
            except OSError:
                pass
