"""Echtzeit-Werte ueber den Event-Stream von UniFi OS (WebSocket), ohne Zusatzpakete.

Die UDM schickt ueber ``/proxy/network/wss/s/<site>/events`` laufend ``device:sync``-Nachrichten
mit dem kompletten Geraete-Objekt. Aus dem Gateway-Objekt entstehen dieselben Messwerte wie bei der
Abfrage, nur ohne Wartezeit. Faellt der Stream aus, fragt die App einfach wieder regelmaessig ab.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import ssl
import struct
from typing import Any
from collections.abc import Callable, Iterator
from urllib import parse as urlparse

from .client import UdmClient, UdmError

GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'


class StreamClosed(UdmError):
    pass


def encode_frame(payload: bytes, opcode: int = 0x1, mask: bytes | None = None) -> bytes:
    """Client-Frame (immer maskiert, wie RFC 6455 verlangt)."""
    mask = mask or os.urandom(4)
    header = bytes([0x80 | opcode])
    length = len(payload)
    if length < 126:
        header += bytes([0x80 | length])
    elif length < 65536:
        header += bytes([0x80 | 126]) + struct.pack('!H', length)
    else:
        header += bytes([0x80 | 127]) + struct.pack('!Q', length)
    return header + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


MAX_MESSAGE = 32 * 1024 * 1024   # groesste Nachricht, die wir annehmen (auch ueber Fragmente)

class FrameReader:
    """Setzt Frames aus einem Byte-Strom zusammen, inklusive Fragmentierung."""

    def __init__(self, recv: Callable[[int], bytes]) -> None:
        self.recv = recv
        self.buffer = b''

    def _read(self, count: int) -> bytes:
        while len(self.buffer) < count:
            chunk = self.recv(65536)
            if not chunk:
                raise StreamClosed('Event-Stream geschlossen')
            self.buffer += chunk
        data, self.buffer = self.buffer[:count], self.buffer[count:]
        return data

    def frame(self) -> tuple[bool, int, bytes]:
        first, second = self._read(2)
        fin, opcode = bool(first & 0x80), first & 0x0F
        length = second & 0x7F
        if length == 126:
            length = struct.unpack('!H', self._read(2))[0]
        elif length == 127:
            length = struct.unpack('!Q', self._read(8))[0]
        if length > MAX_MESSAGE:
            raise StreamClosed('Nachricht zu gross')
        mask = self._read(4) if second & 0x80 else None
        payload = self._read(length)
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return fin, opcode, payload

    def messages(self, send_pong: Callable[[bytes], None]) -> Iterator[str]:
        parts: list[bytes] = []
        while True:
            fin, opcode, payload = self.frame()
            if opcode == 0x8:
                raise StreamClosed('Event-Stream vom Router beendet')
            if opcode == 0x9:
                send_pong(payload)
                continue
            if opcode == 0xA:
                continue
            if opcode in (0x1, 0x2, 0x0):
                parts.append(payload)
                if sum(len(p) for p in parts) > MAX_MESSAGE:   # auch zerstueckelt nicht unbegrenzt sammeln
                    raise StreamClosed('Nachricht zu gross')
                if fin:
                    text = b''.join(parts).decode('utf-8', 'replace')
                    parts = []
                    yield text


def gateway_devices(message: str) -> list[dict[str, Any]]:
    """Gateway-Objekte aus einer Stream-Nachricht (``device:sync``), sonst leer."""
    try:
        data = json.loads(message)
    except ValueError:
        return []
    if not isinstance(data, dict):
        return []
    meta = data.get('meta') if isinstance(data.get('meta'), dict) else {}
    if meta.get('message') not in ('device:sync', 'device:update'):
        return []
    items = data.get('data') if isinstance(data.get('data'), list) else []
    return [d for d in items if isinstance(d, dict) and (str(d.get('type', '')).lower() in ('udm', 'ugw', 'uxg')
                                                         or any(k.startswith('wan') and k[3:].isdigit() for k in d))]


class EventStream:
    """Haelt eine WebSocket-Verbindung zur UDM. Nutzt Anmeldung, Zertifikats-Pinning und Cookies des ``UdmClient``."""

    def __init__(self, client: UdmClient, timeout: float = 30.0) -> None:
        self.client = client
        self.timeout = timeout
        self.sock: socket.socket | None = None
        self._open = False     # WebSocket-Handshake abgeschlossen (erst dann ein Close-Frame senden)
        self._closed = False   # close() wurde gerufen; gilt auch fuer eine Verbindung, die gerade erst entsteht

    def connect(self) -> FrameReader:
        """Verbindung aufbauen. Schon waehrend des Aufbaus haelt ''self.sock'' den Socket, damit close() aus einem
        anderen Thread auch einen haengenden Handshake sofort abbricht."""
        try:
            return self._connect()
        except BaseException:
            self.close()
            raise

    def _connect(self) -> FrameReader:
        client = self.client
        if not client.api_key and not client.logged_in:
            client.login()
        url = urlparse.urlsplit(client.host)
        host, port = url.hostname or '', url.port or 443
        raw = socket.create_connection((host, port), timeout=self.timeout)
        self.sock = raw
        if self._closed:
            raise StreamClosed('Event-Stream beendet')
        # erst einpacken, dann verhandeln: so kann close() auch einen haengenden TLS-Handshake abbrechen
        sock = client.ssl_context.wrap_socket(raw, server_hostname=host if client.verify_mode == 'ca' else None,
                                              do_handshake_on_connect=False)
        self.sock = sock
        if self._closed:
            raise StreamClosed('Event-Stream beendet')
        sock.do_handshake()
        if client.verify_mode == 'pin':
            client._check_fingerprint(hashlib.sha256(sock.getpeercert(binary_form=True) or b'').hexdigest())
        key = base64.b64encode(os.urandom(16)).decode()
        site = urlparse.quote(client.site, safe='')
        headers = [f'GET /proxy/network/wss/s/{site}/events?clients=v2 HTTP/1.1', f'Host: {url.netloc}', 'Upgrade: websocket',
                   'Connection: Upgrade', f'Sec-WebSocket-Key: {key}', 'Sec-WebSocket-Version: 13', 'User-Agent: udm-wan-speed-monitor',
                   f'Origin: {client.host}']
        if client.api_key:
            headers.append(f'X-API-KEY: {client.api_key}')
        cookies = '; '.join(f'{c.name}={c.value}' for c in client.cookies)
        if cookies:
            headers.append(f'Cookie: {cookies}')
        if client.csrf:
            headers.append(f'X-CSRF-Token: {client.csrf}')
        sock.sendall(('\r\n'.join(headers) + '\r\n\r\n').encode())
        response = b''
        while b'\r\n\r\n' not in response:
            chunk = sock.recv(4096)
            if not chunk:
                raise StreamClosed('Kein Handshake vom Event-Stream')
            response += chunk
            if len(response) > 16384:
                raise StreamClosed('Ungueltiger Handshake')
        head, rest = response.split(b'\r\n\r\n', 1)
        status = head.split(b'\r\n', 1)[0].decode('latin-1')
        if ' 101 ' not in status + ' ':
            raise StreamClosed(f'Event-Stream abgelehnt ({status.strip()})')
        expected = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()  # noqa: S324 (RFC 6455)
        if expected.encode() not in head:
            raise StreamClosed('Handshake-Pruefsumme stimmt nicht')
        self._open = True
        reader = FrameReader(sock.recv)
        reader.buffer = rest
        return reader

    def pong(self, payload: bytes) -> None:
        if self.sock is not None:
            self.sock.sendall(encode_frame(payload, opcode=0xA))

    def close(self) -> None:
        self._closed = True
        sock, self.sock = self.sock, None
        if sock is not None:
            if self._open:
                try:
                    sock.sendall(encode_frame(b'', opcode=0x8))
                except OSError:
                    pass
            try:
                sock.close()
            except OSError:
                pass

    def gateways(self) -> Iterator[dict[str, Any]]:
        """Liefert Gateway-Objekte, sobald sie kommen. Endet mit ``StreamClosed`` oder ``OSError``."""
        reader = self.connect()
        try:
            for message in reader.messages(self.pong):
                yield from gateway_devices(message)
        except (TimeoutError, ssl.SSLError) as exc:
            raise StreamClosed(str(exc)) from exc
        finally:
            self.close()
