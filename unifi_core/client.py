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
import re
import ssl
import threading
import time
from typing import Any
from collections.abc import Callable
from urllib import error, parse as urlparse, request

from .model import Snapshot
from .parser import parse

USER_AGENT = 'udm-wan-speed-monitor'
MAX_BODY = 16 * 1024 * 1024   # groesste Antwort, die wir lesen (schuetzt vor endlosen Antworten)


class UdmError(RuntimeError):
    pass


class UdmAuthError(UdmError):
    pass


class _LegacyRejected(UdmError):
    """Der API-Schluessel gilt fuer diesen klassischen Endpunkt nicht."""


class RuleLookupError(UdmError):
    """Traffic-Regel nicht lesbar oder nicht gefunden: es wurde nichts geschrieben."""


class CertificateMismatch(UdmError):
    def __init__(self, expected: str, actual: str) -> None:
        super().__init__(f'Zertifikat der UDM hat sich geaendert (erwartet {short_fp(expected)}, erhalten {short_fp(actual)}).')
        self.expected = expected
        self.actual = actual


class CertificateUnknown(CertificateMismatch):
    """Erstes Verbinden: noch kein Zertifikat gemerkt. Der Nutzer muss den Fingerabdruck bestaetigen, bevor
    Zugangsdaten gesendet werden (die Pruefung laeuft direkt nach dem TLS-Handshake, vor der ersten Anfrage)."""

    def __init__(self, actual: str) -> None:
        UdmError.__init__(self, f'Neues Zertifikat, bitte bestaetigen ({short_fp(actual)}).')
        self.expected = ''
        self.actual = actual


def full_fp(fingerprint: str) -> str:
    """Ganzer SHA-256-Fingerabdruck in Zweiergruppen, wie ihn Browser anzeigen."""
    return ':'.join(fingerprint[i:i + 2] for i in range(0, len(fingerprint), 2)).upper()


def short_fp(fingerprint: str) -> str:
    return ':'.join(fingerprint[i:i + 2] for i in range(0, min(len(fingerprint), 16), 2)).upper() + ('…' if len(fingerprint) > 16 else '')


def normalize_host(host: str) -> str:
    host = (host or '').strip().rstrip('/')
    if not host:
        return ''
    if '://' in host:
        host = host.split('://', 1)[1]  # nur HTTPS: Zugangsdaten nie unverschluesselt senden
    return 'https://' + host


class _SafeRedirects(request.HTTPRedirectHandler):
    """Folgt Umleitungen nur innerhalb desselben HTTPS-Hosts, damit Cookies und API-Schluessel nicht abwandern."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        from urllib.parse import urljoin, urlsplit
        old, new = urlsplit(req.full_url), urlsplit(urljoin(req.full_url, newurl))
        if new.scheme != 'https' or new.netloc.lower() != old.netloc.lower():
            raise UdmError(f'Umleitung nach {new.scheme}://{new.netloc} abgelehnt.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _PinningHandler(request.HTTPSHandler):
    """HTTPS-Handler, der nach dem TLS-Handshake den Fingerabdruck prueft."""

    def __init__(self, client: UdmClient) -> None:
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


_SECRET_HINTS = ('pass', 'secret', 'token', 'key', 'psk', 'auth', 'cookie', 'csrf', 'cert', 'private')


_URL_USERINFO = re.compile(r'(?i)\b([a-z][a-z0-9+.-]*://)[^/\s@]+@')
_SECRET_PARAM = re.compile(r'(?i)([?&;][a-z0-9_.-]*(?:pass|secret|token|key|psk|auth|sig|session|cookie)[a-z0-9_.-]*=)[^&#\s"\']*')


def _secret_forms(secrets: tuple[str, ...]) -> list[str]:
    """Jedes bekannte Geheimnis so, wie es in Texten auftauchen kann: roh, ohne Rand-Leerzeichen, als repr()
    (\\n statt Umbruch) und als bytes-repr in UTF-8 und Latin-1 (HTTP-Header), dazu Teile eines Werts mit Umbruch."""
    forms: set[str] = set()
    for secret in secrets:
        if not isinstance(secret, str) or not secret.strip():
            continue
        for value in {secret, secret.strip()}:
            forms.add(value)
            forms.add(repr(value)[1:-1])
            for codec in ('utf-8', 'latin-1'):
                forms.add(repr(value.encode(codec, 'replace'))[2:-1])
        forms.update(part for part in secret.split() if len(part) >= 4)
    forms.discard('')
    return sorted(forms, key=len, reverse=True)


def redact_text(text: str, secrets: tuple[str, ...] = ()) -> str:
    """Schwaerzt Zugangsdaten in Texten: zuerst ``user:pass@`` in URLs und geheime Query-Parameter (?token=...),
    danach bekannte Geheimnisse aus den Einstellungen. Werte ab 4 Zeichen ueberall, kuerzere nur als ganzes Wort,
    damit z. B. ein Passwort "err" nicht "Connection error" zerstoert."""
    text = _SECRET_PARAM.sub(r'\1***', _URL_USERINFO.sub(r'\1***@', text))
    for form in _secret_forms(secrets):
        whole_word = rf'(?<![\w*]){re.escape(form)}(?![\w*])'
        text = text.replace(form, '***') if len(form) >= 4 else re.sub(whole_word, '***', text)
    return text


def redact(value: Any, secrets: tuple[str, ...] = ()) -> Any:
    """Ersetzt Werte von Feldern, die nach Geheimnis klingen (x_authkey, x_passphrase, wpa_psk ...), durch '***'
    und schwaerzt Zugangsdaten in allen uebrigen Texten (URLs mit Benutzer/Passwort, ?token=...)."""
    if isinstance(value, str):
        return redact_text(value, secrets)
    if isinstance(value, dict):
        return {k: ('***' if isinstance(k, str) and any(h in k.lower() for h in _SECRET_HINTS) and value[k] not in (None, '', [], {})
                    else redact(value[k], secrets)) for k in value}
    if isinstance(value, list):
        return [redact(v, secrets) for v in value]
    return value


def describe_connection_error(host: str, reason: object) -> str:
    """Verstaendliche Meldung fuer Verbindungsfehler: falscher Port, kein HTTPS, Zertifikat."""
    if isinstance(reason, ssl.SSLCertVerificationError):
        return (f'Das Zertifikat von {host} ist nicht vertrauenswürdig. Für das selbst signierte '
                'UniFi-Zertifikat bitte die TLS-Prüfung „Zertifikat merken“ wählen.')
    if isinstance(reason, ssl.SSLError):
        text = f'{getattr(reason, "reason", "")} {reason}'.upper()
        if 'WRONG_VERSION_NUMBER' in text or 'UNKNOWN_PROTOCOL' in text or 'RECORD_LAYER' in text or 'HTTP_REQUEST' in text:
            return (f'{host} spricht dort kein HTTPS. Vermutlich falscher Port: '
                    'UniFi OS nutzt https:// auf Port 443 (UniFi Network Server: 8443).')
        return f'TLS-Verbindung zu {host} fehlgeschlagen ({reason}).'
    if isinstance(reason, ConnectionRefusedError):
        return (f'{host} lehnt die Verbindung ab. Adresse und Port prüfen: UniFi OS nutzt Port 443, '
                'UniFi Network Server 8443.')
    return f'{host} nicht erreichbar ({reason})'


class UdmClient:
    """Thread-sicherer Minimal-Client. ``verify_mode``: ``pin`` (Standard), ``ca`` oder ``off``."""

    def __init__(self, host: str, username: str, password: str, site: str = 'default',
                 verify_mode: str = 'pin', fingerprint: str = '', timeout: float = 6.0,
                 on_new_fingerprint: Callable[[str], None] | None = None, api_key: str = '',
                 trust_first: bool = False) -> None:
        self.host = normalize_host(host)
        self.username = username
        self.password = password
        self.api_key = (api_key or '').strip()
        self.integration_only = False   # API-Schluessel wird von den klassischen Endpunkten abgelehnt
        self._site_id = ''
        self.last_health: Any = None
        self._gateway_id = ''
        self.site = site or 'default'
        self.verify_mode = verify_mode if verify_mode in {'pin', 'ca', 'off'} else 'pin'
        self.fingerprint = (fingerprint or '').lower()
        self.timeout = timeout
        self.on_new_fingerprint = on_new_fingerprint
        self.trust_first = trust_first   # True: erstes Zertifikat ohne Rueckfrage merken (nur fuer Tests/Werkzeuge)
        self.csrf = ''
        self.logged_in = False
        self._lock = threading.RLock()
        if self.verify_mode == 'ca':
            self.ssl_context = ssl.create_default_context()
        else:
            self.ssl_context = ssl.create_default_context()
            self.ssl_context.check_hostname = False
            self.ssl_context.verify_mode = ssl.CERT_NONE
        self.ssl_context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.cookies = http.cookiejar.CookieJar()
        self.opener = request.build_opener(request.HTTPCookieProcessor(self.cookies), _PinningHandler(self), _SafeRedirects())

    # --- Zertifikat -----------------------------------------------------------------------------
    def _check_fingerprint(self, actual: str) -> None:
        if not self.fingerprint:
            if not self.trust_first:
                raise CertificateUnknown(actual)
            self.fingerprint = actual
            if self.on_new_fingerprint:
                self.on_new_fingerprint(actual)
            return
        if actual != self.fingerprint:
            raise CertificateMismatch(self.fingerprint, actual)

    # --- HTTP -----------------------------------------------------------------------------------
    def _open(self, path: str, payload: Any = None, retry: bool = True, method: str | None = None) -> Any:
        if not self.host:
            raise UdmError('Keine Router-Adresse eingetragen.')
        headers = {'Accept': 'application/json', 'User-Agent': USER_AGENT}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        if self.api_key:
            headers['X-API-KEY'] = self.api_key
        elif self.csrf:
            headers['X-CSRF-Token'] = self.csrf
        # self.host ist durch normalize_host immer https://
        req = request.Request(self.host + path, data=data, headers=headers,  # noqa: S310
                              method=method or ('POST' if data is not None else 'GET'))
        try:
            with self.opener.open(req, timeout=self.timeout) as response:
                token = response.headers.get('X-Updated-CSRF-Token') or response.headers.get('X-CSRF-Token')
                if token:
                    self.csrf = token
                body = response.read(MAX_BODY + 1)
                if len(body) > MAX_BODY:
                    raise UdmError('Antwort des Routers ist zu gross.')
        except CertificateMismatch:
            raise
        except error.HTTPError as exc:
            if self.api_key and exc.code in (401, 403):
                if path.startswith('/proxy/network/integration/'):
                    raise UdmAuthError('API-Schlüssel abgelehnt. Bitte in UniFi unter Einstellungen › Control Plane › Integrationen prüfen.') from exc
                raise _LegacyRejected(path) from exc
            if exc.code == 401 and path != '/api/auth/login':
                self.logged_in = False
                if retry:
                    self.login()
                    return self._open(path, payload, retry=False, method=method)
            if path == '/api/auth/login':
                if exc.code in (400, 401, 403):
                    raise UdmAuthError('Anmeldung abgelehnt. Benutzername und Passwort pruefen (lokales Konto ohne 2FA).') from exc
                if exc.code == 429:
                    raise UdmAuthError('Zu viele Anmeldeversuche. UniFi OS sperrt kurzzeitig, bitte einige Minuten warten.') from exc
                if exc.code == 499:
                    raise UdmAuthError('Das Konto verlangt eine Zwei-Faktor-Anmeldung (2FA). '
                                       'Bitte ein lokales Konto ohne 2FA oder einen API-Schlüssel verwenden.') from exc
            raise UdmError(f'HTTP {exc.code} bei {path}') from exc
        except error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, CertificateMismatch):
                raise reason from exc
            raise UdmError(describe_connection_error(self.host, reason)) from exc
        except ssl.SSLError as exc:
            raise UdmError(describe_connection_error(self.host, exc)) from exc
        except ConnectionRefusedError as exc:
            raise UdmError(describe_connection_error(self.host, exc)) from exc
        except (TimeoutError, OSError) as exc:
            raise UdmError(f'{self.host} antwortet nicht ({exc})') from exc
        if not body:
            return {}
        try:
            return json.loads(body.decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise UdmError(f'Antwort von {path} war kein JSON') from exc

    def login(self) -> None:
        if self.api_key:
            self.logged_in = True
            return
        with self._lock:
            self.csrf = ''
            self._open('/api/auth/login', {'username': self.username, 'password': self.password, 'rememberMe': True}, retry=False)
            self.logged_in = True

    def logout(self) -> None:
        with self._lock:
            if not self.logged_in or self.api_key:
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

    def integration(self, path: str) -> Any:
        """Offizielle Integration-API (nur mit API-Schluessel)."""
        with self._lock:
            return self._open('/proxy/network/integration/v1/' + path.lstrip('/'))

    # --- Fachliche Abfragen ---------------------------------------------------------------------
    def snapshot(self) -> Snapshot:
        if self.integration_only:
            return self._integration_snapshot()
        try:
            device = self.api('stat/device')
            health = self.api('stat/health')
        except _LegacyRejected:
            self.integration_only = True
            return self._integration_snapshot()
        self.last_health = health
        result = parse(device, health, now=time.time())
        if result is None:
            raise UdmError('Keine WAN-Werte in der Antwort der UDM gefunden.')
        return result

    def _integration_snapshot(self) -> Snapshot:
        """Fallback fuer API-Schluessel ohne Zugriff auf die klassischen Endpunkte: nur das aktive Uplink."""
        if not self._site_id:
            sites = _items(self.integration('sites'))
            match = next((s for s in sites if s.get('internalReference') == self.site), sites[0] if sites else None)
            if not match:
                raise UdmError('Keine Site über die Integration-API gefunden.')
            self._site_id = str(match.get('id'))
        if not self._gateway_id:
            devices = _items(self.integration(f'sites/{self._site_id}/devices?limit=200'))
            gateway = pick_gateway(devices)
            if not gateway:
                raise UdmError('Kein Gateway über die Integration-API gefunden.')
            self._gateway_id = str(gateway.get('id'))
            self._gateway_name = str(gateway.get('name') or gateway.get('model') or '')
        stats = self.integration(f'sites/{self._site_id}/devices/{self._gateway_id}/statistics/latest')
        return parse_integration_stats(stats, getattr(self, '_gateway_name', ''), time.time())

    # --- Speedtest-Bremse (experimentell, braucht Schreibrechte) -----------------------------------
    def traffic_rules(self) -> list[dict[str, Any]]:
        with self._lock:
            if not self.logged_in:
                self.login()
            site = urlparse.quote(self.site, safe='')
            return _items(self._open(f'/proxy/network/v2/api/site/{site}/trafficrules'))

    def find_traffic_rule(self, name: str) -> dict[str, Any]:
        """Die vom Nutzer angelegte Regel mit dieser Beschreibung (oder diesem Namen). Nur lesend.

        Scheitert das Lesen oder fehlt die Regel, kommt ``RuleLookupError``."""
        wanted = name.strip().lower()
        try:
            rules = self.traffic_rules()
        except CertificateMismatch:
            raise
        except (UdmError, OSError, ValueError) as exc:
            raise RuleLookupError(str(exc)) from exc
        rule = next((r for r in rules if str(r.get('description') or r.get('name') or '').strip().lower() == wanted), None)
        if rule is None or not rule.get('_id'):
            raise RuleLookupError(f'Regel "{name}" nicht gefunden. Bitte in UniFi unter Traffic-Regeln anlegen.')
        return rule

    def set_traffic_rule_by_id(self, rule_id: str, enabled: bool) -> bool:
        """Schaltet genau die Regel mit dieser Kennung (nie eine gleichnamige andere).

        Gibt zurueck, ob tatsaechlich geschaltet wurde. Fehlt die Regel, kommt ``RuleLookupError``."""
        try:
            rules = self.traffic_rules()
        except CertificateMismatch:
            raise
        except (UdmError, OSError, ValueError) as exc:
            raise RuleLookupError(str(exc)) from exc
        rule = next((r for r in rules if str(r.get('_id') or '') == rule_id), None)
        if rule is None:
            raise RuleLookupError(f'Regel {rule_id} gibt es auf diesem Router nicht (mehr).')
        if bool(rule.get('enabled')) == enabled:
            return False
        rule = dict(rule, enabled=enabled)
        site = urlparse.quote(self.site, safe='')
        with self._lock:
            self._open(f"/proxy/network/v2/api/site/{site}/trafficrules/{urlparse.quote(rule_id, safe='')}",
                       rule, method='PUT')
        return True

    def set_traffic_rule(self, name: str, enabled: bool) -> bool:
        """Schaltet eine vom Nutzer angelegte Regel ein oder aus. Sucht sie ueber Beschreibung oder Namen.

        Gibt zurueck, ob tatsaechlich geschaltet wurde (False: war schon so). Scheitert schon das Lesen,
        kommt ``RuleLookupError``: dann wurde nichts veraendert."""
        wanted = name.strip().lower()
        try:
            rules = self.traffic_rules()
        except CertificateMismatch:
            raise
        except (UdmError, OSError, ValueError) as exc:
            raise RuleLookupError(str(exc)) from exc
        rule = next((r for r in rules if str(r.get('description') or r.get('name') or '').strip().lower() == wanted), None)
        if rule is None:
            raise RuleLookupError(f'Regel "{name}" nicht gefunden. Bitte in UniFi unter Traffic-Regeln anlegen.')
        if bool(rule.get('enabled')) == enabled:
            return False
        rule = dict(rule, enabled=enabled)
        site = urlparse.quote(self.site, safe='')
        with self._lock:
            self._open(f"/proxy/network/v2/api/site/{site}/trafficrules/{urlparse.quote(str(rule.get('_id')), safe='')}",
                       rule, method='PUT')
        return True

    def clients(self, limit: int = 10) -> list[dict[str, Any]]:
        """Die Geraete mit dem meisten Verkehr gerade jetzt (bit/s)."""
        if self.integration_only:
            return []
        try:
            data = self.api('stat/sta')
        except _LegacyRejected:
            return []
        return top_clients(data, limit)

    def dpi_by_app(self) -> Any:
        """Verkehrserkennung je Geraet und Anwendung (fuer die Klartext-Warnung). Leer, wenn nicht verfuegbar."""
        if self.integration_only:
            return []
        try:
            return self.api('stat/stadpi', {'type': 'by_app'})
        except (_LegacyRejected, UdmError):
            return []

    def dashboard_history(self, seconds: int) -> Any:
        """Verlauf, den der Router selbst aufhebt (Daten der Dashboard-Seite, nur lesend): 24 h in 5-Minuten-,
        7 Tage in Stunden-Abschnitten. Ausgewertet in ``wanmonitor.backfill``."""
        if self.integration_only:
            raise UdmError('Verlauf des Routers braucht die klassischen Endpunkte.')
        with self._lock:
            if not self.logged_in:
                self.login()
            site = urlparse.quote(self.site, safe='')
            try:
                return self._open(f'/proxy/network/v2/api/site/{site}/aggregated-dashboard?historySeconds={int(seconds)}')
            except _LegacyRejected as exc:
                raise UdmError('Der API-Schlüssel darf den Verlauf des Routers nicht lesen.') from exc

    def raw(self) -> dict[str, Any]:
        """Rohdaten fuer die Diagnose-Datei, ohne Schluessel und Passwoerter (die Datei wird oft in Issues geteilt)."""
        data = {'device': self.api('stat/device'), 'health': self.api('stat/health')}
        data['stadpi'] = self.dpi_by_app()
        return redact(data)

    def start_speedtest(self) -> None:
        try:
            self.api('cmd/devmgr', {'cmd': 'speedtest'})
        except _LegacyRejected as exc:
            raise UdmError('Speedtest braucht ein lokales Konto, der API-Schlüssel darf ihn nicht starten.') from exc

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


# --- Auswertung ohne Netzwerk (testbar) ---------------------------------------------------------
GATEWAY_MODELS = ('UDM', 'UDR', 'UDW', 'UCG', 'UXG', 'UX', 'EFG', 'USG', 'UGW', 'UCK-G')


def _items(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        payload = payload.get('data', [])
    return [item for item in payload if isinstance(item, dict)] if isinstance(payload, list) else []


def pick_gateway(devices: list[dict[str, Any]]) -> dict[str, Any] | None:
    for device in devices:
        features = [str(f).lower() for f in device.get('features') or []]
        if 'gateway' in features or 'routing' in features:
            return device
    for device in devices:
        model = str(device.get('model') or '').upper().replace(' ', '')
        if model.startswith(GATEWAY_MODELS) or 'DREAM' in model or 'GATEWAY' in model:
            return device
    return None


def parse_integration_stats(stats: Any, gateway: str, now: float) -> Snapshot:
    from .model import WanReading
    stats = stats if isinstance(stats, dict) else {}
    uplink = stats.get('uplink') if isinstance(stats.get('uplink'), dict) else {}
    down, up = uplink.get('rxRateBps'), uplink.get('txRateBps')
    if not isinstance(down, (int, float)) or not isinstance(up, (int, float)):
        raise UdmError('Integration-API liefert keine Uplink-Werte.')
    # Die Integration-API meldet nur Raten, keinen Zustand der Leitung: online bleibt unbekannt statt immer „online“.
    # Einen Ausfall erkennt die App in dieser Betriebsart ueber den eigenen Ping.
    reading = WanReading(index=1, down_bps=float(down), up_bps=float(up), online=None, active=True, source='integration')
    return Snapshot(timestamp=now, readings=[reading], gateway=gateway)


def top_clients(payload: Any, limit: int = 10) -> list[dict[str, Any]]:
    result = []
    for client in _items(payload):
        # Aus Sicht des Access Points: tx = zum Client (Download), rx = vom Client (Upload)
        down = client.get('tx_bytes-r') or client.get('wired-tx_bytes-r') or 0
        up = client.get('rx_bytes-r') or client.get('wired-rx_bytes-r') or 0
        if not isinstance(down, (int, float)) or not isinstance(up, (int, float)):
            continue
        name = client.get('name') or client.get('hostname') or client.get('oui') or client.get('mac') or '?'
        result.append({'name': str(name)[:40], 'ip': str(client.get('ip') or ''), 'mac': str(client.get('mac') or ''),
                       'down_bps': float(down) * 8, 'up_bps': float(up) * 8, 'wired': bool(client.get('is_wired')),
                       'kind': device_kind(client)})
    result.sort(key=lambda c: c['down_bps'] + c['up_bps'], reverse=True)
    return result[:limit]


DEVICE_KINDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ('console', ('playstation', 'ps4', 'ps5', 'xbox', 'nintendo', 'switch', 'steamdeck', 'steam deck')),
    ('tv', ('tv', 'fernseher', 'bravia', 'webos', 'tizen', 'chromecast', 'fire stick', 'firetv', 'roku', 'shield', 'beamer')),
    ('tablet', ('ipad', 'tablet', 'tab ', 'galaxy tab', 'kindle')),
    ('phone', ('iphone', 'android', 'pixel', 'galaxy', 'phone', 'handy', 'xiaomi', 'oneplus', 'huawei')),
    ('speaker', ('sonos', 'echo', 'homepod', 'speaker', 'lautsprecher', 'alexa')),
    ('camera', ('cam', 'kamera', 'protect', 'doorbell', 'klingel')),
    ('server', ('nas', 'synology', 'qnap', 'server', 'unraid', 'proxmox', 'truenas', 'raspberry', 'pi-hole', 'homeassistant')),
    ('pc', ('pc', 'desktop', 'laptop', 'notebook', 'macbook', 'imac', 'mac-mini', 'mac mini', 'workstation', 'gaming', 'windows')),
)


def device_kind(client: dict[str, Any]) -> str:
    """Grobe Geraeteart fuer das Symbol in der Liste, aus Name, Hostname und Hersteller."""
    text = ' '.join(str(client.get(k) or '') for k in ('name', 'hostname', 'oui', 'dev_vendor', 'os_name')).lower()
    for kind, words in DEVICE_KINDS:
        if any(word in text for word in words):
            return kind
    return 'pc' if client.get('is_wired') else 'device'
