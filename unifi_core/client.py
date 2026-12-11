"""HTTP-Client fuer UniFi OS (UDM, UCG, UXG) mit Zertifikats-Pinning.

UniFi-Gateways nutzen meist ein selbstsigniertes Zertifikat. Statt die Pruefung ganz abzuschalten
(wie Version 1.x), merkt sich der Client beim ersten Verbinden den SHA-256-Fingerabdruck
("trust on first use") und prueft ihn bei jeder weiteren Verbindung. Aendert er sich, bricht
der Client mit ``CertificateMismatch`` ab. Optional ist eine normale CA-Pruefung moeglich.
"""
from __future__ import annotations

import hashlib
import http.client
import http.cookiejar
import json
import ssl
import threading
import time
from typing import Any, Callable
from urllib import error, parse as urlparse, request

from .model import Snapshot
from .parser import parse

USER_AGENT = 'udm-wan-speed-monitor'


class UdmError(RuntimeError):
    pass


class UdmAuthError(UdmError):
    pass


class CertificateMismatch(UdmError):
    def __init__(self, expected: str, actual: str) -> None:
        super().__init__(f'Zertifikat der UDM hat sich geaendert (erwartet {short_fp(expected)}, erhalten {short_fp(actual)}).')
        self.expected = expected
        self.actual = actual


def short_fp(fingerprint: str) -> str:
    return ':'.join(fingerprint[i:i + 2] for i in range(0, min(len(fingerprint), 16), 2)).upper() + ('…' if len(fingerprint) > 16 else '')


def normalize_host(host: str) -> str:
    host = (host or '').strip().rstrip('/')
    if not host:
        return ''
    if '://' not in host:
        host = 'https://' + host
    return host


class _PinningHandler(request.HTTPSHandler):
    """HTTPS-Handler, der nach dem TLS-Handshake den Fingerabdruck prueft."""

    def __init__(self, client: 'UdmClient') -> None:
        self.client = client
        super().__init__(context=client.ssl_context)

    def https_open(self, req):
        client = self.client

        class Connection(http.client.HTTPSConnection):
            def connect(self) -> None:
                super().connect()
                if client.verify_mode == 'pin':
                    der = self.sock.getpeercert(binary_form=True) or b''
                    client._check_fingerprint(hashlib.sha256(der).hexdigest())

        return self.do_open(Connection, req, context=client.ssl_context)


class UdmClient:
    """Thread-sicherer Minimal-Client. ``verify_mode``: ``pin`` (Standard), ``ca`` oder ``off``."""

    def __init__(self, host: str, username: str, password: str, site: str = 'default',
                 verify_mode: str = 'pin', fingerprint: str = '', timeout: float = 6.0,
                 on_new_fingerprint: Callable[[str], None] | None = None) -> None:
        self.host = normalize_host(host)
        self.username = username
        self.password = password
        self.site = site or 'default'
        self.verify_mode = verify_mode if verify_mode in {'pin', 'ca', 'off'} else 'pin'
        self.fingerprint = (fingerprint or '').lower()
        self.timeout = timeout
        self.on_new_fingerprint = on_new_fingerprint
        self.csrf = ''
        self.logged_in = False
        self._lock = threading.RLock()
        if self.verify_mode == 'ca':
            self.ssl_context = ssl.create_default_context()
        else:
            self.ssl_context = ssl.create_default_context()
            self.ssl_context.check_hostname = False
            self.ssl_context.verify_mode = ssl.CERT_NONE
        self.cookies = http.cookiejar.CookieJar()
        self.opener = request.build_opener(request.HTTPCookieProcessor(self.cookies), _PinningHandler(self))

    # --- Zertifikat -----------------------------------------------------------------------------
    def _check_fingerprint(self, actual: str) -> None:
        if not self.fingerprint:
            self.fingerprint = actual
            if self.on_new_fingerprint:
                self.on_new_fingerprint(actual)
            return
        if actual != self.fingerprint:
            raise CertificateMismatch(self.fingerprint, actual)

    # --- HTTP -----------------------------------------------------------------------------------
    def _open(self, path: str, payload: Any = None, retry: bool = True) -> Any:
        if not self.host:
            raise UdmError('Keine Router-Adresse eingetragen.')
        headers = {'Accept': 'application/json', 'User-Agent': USER_AGENT}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        if self.csrf:
            headers['X-CSRF-Token'] = self.csrf
        req = request.Request(self.host + path, data=data, headers=headers, method='POST' if data is not None else 'GET')
        try:
            with self.opener.open(req, timeout=self.timeout) as response:
                token = response.headers.get('X-Updated-CSRF-Token') or response.headers.get('X-CSRF-Token')
                if token:
                    self.csrf = token
                body = response.read()
        except CertificateMismatch:
            raise
        except error.HTTPError as exc:
            if exc.code == 401 and path != '/api/auth/login':
                self.logged_in = False
                if retry:
                    self.login()
                    return self._open(path, payload, retry=False)
            if path == '/api/auth/login':
                if exc.code in (400, 401, 403):
                    raise UdmAuthError('Anmeldung abgelehnt. Benutzername und Passwort pruefen (lokales Konto ohne 2FA).') from exc
                if exc.code == 429:
                    raise UdmAuthError('Zu viele Anmeldeversuche. UniFi OS sperrt kurzzeitig, bitte einige Minuten warten.') from exc
            raise UdmError(f'HTTP {exc.code} bei {path}') from exc
        except error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, CertificateMismatch):
                raise reason
            raise UdmError(f'{self.host} nicht erreichbar ({reason})') from exc
        except (TimeoutError, OSError) as exc:
            raise UdmError(f'{self.host} antwortet nicht ({exc})') from exc
        if not body:
            return {}
        try:
            return json.loads(body.decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise UdmError(f'Antwort von {path} war kein JSON') from exc

    def login(self) -> None:
        with self._lock:
            self.csrf = ''
            self._open('/api/auth/login', {'username': self.username, 'password': self.password, 'rememberMe': True}, retry=False)
            self.logged_in = True

    def logout(self) -> None:
        with self._lock:
            if not self.logged_in:
                return
            try:
                self._open('/api/auth/logout', {}, retry=False)
            except Exception:
                pass
            self.logged_in = False
            self.csrf = ''

    def api(self, endpoint: str, payload: Any = None) -> Any:
        with self._lock:
            if not self.logged_in:
                self.login()
            site = urlparse.quote(self.site, safe='')
            return self._open(f'/proxy/network/api/s/{site}/{endpoint}', payload)

    # --- Fachliche Abfragen ---------------------------------------------------------------------
    def snapshot(self) -> Snapshot:
        device = self.api('stat/device')
        health = self.api('stat/health')
        result = parse(device, health, now=time.time())
        if result is None:
            raise UdmError('Keine WAN-Werte in der Antwort der UDM gefunden.')
        return result

    def raw(self) -> dict[str, Any]:
        """Rohdaten fuer die Diagnose-Datei."""
        return {'device': self.api('stat/device'), 'health': self.api('stat/health')}

    def start_speedtest(self) -> None:
        self.api('cmd/devmgr', {'cmd': 'speedtest'})

    def speedtest_status(self) -> dict[str, Any]:
        result = self.api('cmd/devmgr', {'cmd': 'speedtest-status'})
        data = result.get('data') if isinstance(result, dict) else None
        entry = data[0] if isinstance(data, list) and data else {}
        return {
            'running': str(entry.get('status_summary', '')).lower() in {'running', 'in progress'} or entry.get('status_download') == 1,
            'down_mbps': entry.get('xput_download'),
            'up_mbps': entry.get('xput_upload'),
            'latency_ms': entry.get('latency'),
            'timestamp': entry.get('rundate'),
        }
