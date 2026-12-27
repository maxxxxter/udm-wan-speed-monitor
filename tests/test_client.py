"""Ende-zu-Ende gegen einen lokalen HTTPS-Server mit selbstsigniertem Zertifikat (wie eine UDM)."""
import json
import shutil
import ssl
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from conftest import load

from unifi_core import CertificateMismatch, UdmAuthError, UdmClient
from unifi_core.client import CertificateUnknown, RuleLookupError


def make_cert(folder: Path, name: str) -> tuple[str, str]:
    key, cert = folder / f'{name}.key', folder / f'{name}.crt'
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', str(key), '-out', str(cert),
                    '-days', '1', '-subj', '/CN=unifi'], check=True, capture_output=True)
    return str(cert), str(key)


class FakeUdm(BaseHTTPRequestHandler):
    calls: list[str] = []

    def log_message(self, *args):
        pass

    def _send(self, code, payload, headers=None):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        data = json.loads(self.rfile.read(length) or b'{}')
        self.calls.append(self.path)
        if self.path == '/api/auth/login':
            if data.get('password') != 'richtig':
                return self._send(401, {'error': 'bad'})
            return self._send(200, {}, {'X-CSRF-Token': 'tok', 'Set-Cookie': 'TOKEN=abc; Path=/'})
        if self.path.endswith('/cmd/devmgr'):
            assert self.headers.get('X-CSRF-Token') == 'tok'
            return self._send(200, {'data': [{'status_summary': 'done', 'xput_download': 900, 'xput_upload': 450, 'latency': 8}]})
        self._send(404, {})

    rules = [{'_id': 'r1', 'description': 'Speedtest-Bremse', 'enabled': False, 'action': 'BLOCK', 'extra': 1}]
    puts: list = []

    def do_PUT(self):
        length = int(self.headers.get('Content-Length', 0))
        data = json.loads(self.rfile.read(length) or b'{}')
        if 'TOKEN=abc' not in (self.headers.get('Cookie') or '') or self.headers.get('X-CSRF-Token') != 'tok':
            return self._send(401, {})
        FakeUdm.puts.append((self.path, data))
        FakeUdm.rules = [data]
        self._send(200, data)

    def do_GET(self):
        self.calls.append(self.path)
        key = self.headers.get('X-API-KEY')
        if '/integration/v1/' in self.path:
            if key not in ('voll', 'integration'):
                return self._send(401, {})
            if self.path.endswith('/sites'):
                return self._send(200, {'data': [{'id': 'site-1', 'internalReference': 'default'}]})
            if '/devices?' in self.path:
                return self._send(200, {'data': [{'id': 'ap', 'model': 'U7 Pro', 'features': ['accessPoint']},
                                                 {'id': 'gw', 'model': 'UDM Pro Max', 'name': 'Keller', 'features': ['switching', 'gateway']}]})
            if self.path.endswith('/devices/gw/statistics/latest'):
                return self._send(200, {'uptimeSec': 5, 'uplink': {'txRateBps': 40_000_000, 'rxRateBps': 700_000_000}})
            return self._send(404, {})
        if key == 'integration':
            return self._send(401, {})
        if key != 'voll' and 'TOKEN=abc' not in (self.headers.get('Cookie') or ''):
            return self._send(401, {})
        if self.path.endswith('/v2/api/site/default/trafficrules'):
            return self._send(200, FakeUdm.rules)
        if self.path.endswith('/stat/sta'):
            return self._send(200, {'data': [{'hostname': 'tv', 'tx_bytes-r': 1000, 'rx_bytes-r': 10},
                                             {'name': 'Gaming-PC', 'tx_bytes-r': 50_000_000, 'rx_bytes-r': 1_000_000, 'is_wired': True}]})
        if self.path.endswith('/stat/device'):
            return self._send(200, load('udm_pro_max_device.json'))
        if self.path.endswith('/stat/health'):
            return self._send(200, load('udm_health.json'))
        self._send(404, {})


@pytest.fixture()
def server(tmp_path):
    if shutil.which('openssl') is None:
        pytest.skip('openssl fehlt')
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), FakeUdm)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(*make_cert(tmp_path, 'udm'))
    httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield {'url': f'https://127.0.0.1:{httpd.server_address[1]}'}
    httpd.shutdown()


def test_login_snapshot_and_pinning(server):
    seen = []
    first = UdmClient(server['url'], 'monitor', 'richtig', on_new_fingerprint=seen.append)
    calls = len(FakeUdm.calls)
    with pytest.raises(CertificateUnknown) as unknown:   # erstes Verbinden: erst bestaetigen, dann Zugangsdaten
        first.snapshot()
    assert seen == [] and len(unknown.value.actual) == 64
    assert len(FakeUdm.calls) == calls   # kein Login gesendet
    client = UdmClient(server['url'], 'monitor', 'richtig', on_new_fingerprint=seen.append, trust_first=True)
    snap = client.snapshot()
    assert snap.get(1).down_bps == 850e6 and len(snap.readings) == 3
    assert len(seen) == 1 and len(seen[0]) == 64                 # Fingerabdruck beim ersten Verbinden gemerkt
    status = client.speedtest_status()
    assert status['down_mbps'] == 900 and status['running'] is False

    pinned = UdmClient(server['url'], 'monitor', 'richtig', fingerprint=seen[0])
    assert pinned.snapshot().get(2).isp == 'Kabel GmbH'

    wrong = UdmClient(server['url'], 'monitor', 'richtig', fingerprint='00' * 32)
    with pytest.raises(CertificateMismatch):
        wrong.snapshot()


def test_wrong_password(server):
    client = UdmClient(server['url'], 'monitor', 'falsch', trust_first=True)
    with pytest.raises(UdmAuthError):
        client.snapshot()


def test_ca_mode_rejects_self_signed(server):
    client = UdmClient(server['url'], 'monitor', 'richtig', verify_mode='ca')
    with pytest.raises(Exception):
        client.snapshot()


def test_api_key_uses_classic_endpoints_when_allowed(server):
    FakeUdm.calls.clear()
    client = UdmClient(server['url'], '', '', api_key='voll', trust_first=True)
    snap = client.snapshot()
    assert len(snap.readings) == 3 and not client.integration_only
    assert not any(c == '/api/auth/login' for c in FakeUdm.calls)
    top = client.clients()
    assert top[0]['name'] == 'Gaming-PC' and top[0]['down_bps'] == 400_000_000 and top[0]['wired']


def test_api_key_falls_back_to_integration_api(server):
    client = UdmClient(server['url'], '', '', api_key='integration', trust_first=True)
    snap = client.snapshot()
    assert client.integration_only and snap.gateway == 'Keller'
    assert snap.readings[0].down_bps == 700_000_000 and snap.readings[0].up_bps == 40_000_000
    assert client.clients() == []


def test_wrong_api_key(server):
    client = UdmClient(server['url'], '', '', api_key='falsch', trust_first=True)
    with pytest.raises(UdmAuthError):
        client.snapshot()


def test_speedtest_brake_toggles_only_enabled(server):
    client = UdmClient(server['url'], 'monitor', 'richtig', trust_first=True)
    assert client.set_traffic_rule('speedtest-bremse', True) is True
    path, body = FakeUdm.puts[-1]
    assert path.endswith('/trafficrules/r1') and body['enabled'] is True and body['extra'] == 1
    count = len(FakeUdm.puts)
    client.set_traffic_rule('Speedtest-Bremse', True)   # schon an: kein weiterer Schreibzugriff
    assert len(FakeUdm.puts) == count
    with pytest.raises(Exception):
        client.set_traffic_rule('gibt es nicht', True)


def test_traffic_rule_by_id_touches_only_that_rule(server):
    client = UdmClient(server['url'], 'monitor', 'richtig', trust_first=True)
    rule = client.find_traffic_rule('speedtest-bremse')
    assert rule['_id'] == 'r1'
    client.set_traffic_rule_by_id('r1', not rule['enabled'])   # Zustand des Prueflings unabhaengig vom Vortest
    count = len(FakeUdm.puts)
    path, body = FakeUdm.puts[-1]
    assert path.endswith('/trafficrules/r1') and body['enabled'] is (not rule['enabled'])
    with pytest.raises(RuleLookupError):
        client.set_traffic_rule_by_id('gibt-es-nicht', False)
    assert len(FakeUdm.puts) == count
