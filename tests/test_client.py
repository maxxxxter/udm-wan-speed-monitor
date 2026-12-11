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

    def do_GET(self):
        self.calls.append(self.path)
        if 'TOKEN=abc' not in (self.headers.get('Cookie') or ''):
            return self._send(401, {})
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
    context.load_cert_chain(*make_cert(tmp_path, 'udm'))
    httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield {'url': f'https://127.0.0.1:{httpd.server_address[1]}'}
    httpd.shutdown()


def test_login_snapshot_and_pinning(server):
    seen = []
    client = UdmClient(server['url'], 'monitor', 'richtig', on_new_fingerprint=seen.append)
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
    client = UdmClient(server['url'], 'monitor', 'falsch')
    with pytest.raises(UdmAuthError):
        client.snapshot()


def test_ca_mode_rejects_self_signed(server):
    client = UdmClient(server['url'], 'monitor', 'richtig', verify_mode='ca')
    with pytest.raises(Exception):
        client.snapshot()
