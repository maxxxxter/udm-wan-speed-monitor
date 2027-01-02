"""Demo-Modus (``--demo``): erzeugt realistische Werte ohne Router, zum Ausprobieren und fuer Screenshots."""
from __future__ import annotations

import math
import random
import time
from typing import Any

from unifi_core import Snapshot, WanReading


class DemoClient:
    """Verhaelt sich wie ``UdmClient``; WAN 1 Glasfaser traegt den Verkehr, WAN 2 Kabel und WAN 3 LTE sind Reserve."""

    def __init__(self, *_: Any, **__: Any) -> None:
        self.logged_in = True
        self.start = time.time()
        self.random = random.Random(7)
        self.speedtest_started = 0.0
        self._rows: list[dict[str, Any]] | None = None

    def login(self) -> None:
        pass

    def logout(self) -> None:
        pass

    def snapshot(self) -> Snapshot:
        t = time.time() - self.start
        r = self.random
        burst = max(0.0, math.sin(t / 9.0)) ** 6
        self._rows = self._client_rows(t, burst)
        # Die Geraete laufen alle ueber die aktive Leitung: sie traegt deren Verkehr plus etwas Kleinkram
        down1 = sum(row['down_bps'] for row in self._rows) + 8e6 + r.uniform(0, 12e6)
        up1 = sum(row['up_bps'] for row in self._rows) + 2e6 + r.uniform(0, 4e6)
        if time.time() - self.speedtest_started < 20:
            down1 = 935e6 + r.uniform(0, 15e6)   # Speedtest fuellt die Leitung, andere Geraete laufen weiter
            up1 = 470e6 + r.uniform(0, 10e6)
        ping1 = 8.5 + 4 * burst + r.uniform(0, 1.5)
        ping2 = 17 + r.uniform(0, 5)
        # Reserveleitungen tragen keinen Nutzverkehr, nur Pruefpakete der UDM im Bereich weniger kbit/s
        return Snapshot(time.time(), [
            WanReading(1, down1, up1, ping1, True, True, '203.0.113.24', 'Glasfaser', 'demo'),
            WanReading(2, r.uniform(20e3, 180e3), r.uniform(10e3, 60e3), ping2, True, False, '198.51.100.7', 'Kabel', 'demo'),
            WanReading(3, r.uniform(0, 2e5), r.uniform(0, 1e5), 41 + r.uniform(0, 9), True, False, '192.0.2.81', 'LTE', 'demo'),
        ], gateway='UDM Pro Max (Demo)')

    def _client_rows(self, t: float, burst: float) -> list[dict[str, Any]]:
        r = self.random
        return [
            {'name': 'Gaming-PC', 'ip': '192.168.1.24', 'mac': '', 'wired': True, 'kind': 'pc',
             'down_bps': 60e6 + 480e6 * burst, 'up_bps': 3e6 + 12e6 * burst},
            {'name': 'Wohnzimmer-TV', 'ip': '192.168.1.40', 'mac': 'aa:bb:cc:00:00:40', 'wired': False, 'kind': 'tv',
             'down_bps': 45e6 + 25e6 * abs(math.sin(t / 2.3)) + r.uniform(0, 5e6), 'up_bps': 0.4e6},
            {'name': 'NAS Keller', 'ip': '192.168.1.5', 'mac': '', 'wired': True, 'kind': 'server',
             'down_bps': 4e6, 'up_bps': 20e6 + 90e6 * max(0.0, math.sin(t / 13.0 + 1)) ** 4 + r.uniform(0, 5e6)},
            {'name': 'iPhone Marc', 'ip': '192.168.1.51', 'mac': '', 'wired': False, 'kind': 'phone',
             'down_bps': 3.1e6 + r.uniform(0, 2e6), 'up_bps': 0.9e6},
            {'name': 'PlayStation 5', 'ip': '192.168.1.33', 'mac': '', 'wired': True, 'kind': 'console',
             'down_bps': 1.2e6, 'up_bps': 0.3e6},
            {'name': 'Sonos Küche', 'ip': '192.168.1.62', 'mac': '', 'wired': False, 'kind': 'speaker',
             'down_bps': 0.32e6, 'up_bps': 0.02e6},
        ]

    def clients(self, limit: int = 10) -> list[dict[str, Any]]:
        if self._rows is None:
            t = time.time() - self.start
            self._rows = self._client_rows(t, max(0.0, math.sin(t / 9.0)) ** 6)
        rows = sorted(self._rows, key=lambda c: c['down_bps'] + c['up_bps'], reverse=True)
        return [dict(row) for row in rows[:limit]]

    def dpi_by_app(self) -> dict[str, Any]:
        # Der Fernseher laedt im Demo-Modus ueber unverschluesseltes HTTP nach (z. B. eine alte Mediathek-App)
        t = time.time() - self.start
        return {'data': [{'mac': 'aa:bb:cc:00:00:40', 'by_app': [
            {'app_name': 'HTTP', 'rx_bytes': 4e6 * t, 'tx_bytes': 0.1e6 * t},
            {'app_name': 'HTTPS', 'rx_bytes': 20e6 * t, 'tx_bytes': 1e6 * t}]}]}

    def raw(self) -> dict[str, Any]:
        return {'demo': True}

    def start_speedtest(self) -> None:
        self.speedtest_started = time.time()

    def speedtest_status(self) -> dict[str, Any]:
        running = time.time() - self.speedtest_started < 20
        return {'running': running, 'down_mbps': None if running else 612.4, 'up_mbps': None if running else 455.1,
                'latency_ms': None if running else 9, 'timestamp': None}


_ping_random = random.Random(11)


def demo_ping(_target: str) -> float | None:
    """Ping fuer den Demo-Modus: meist um 9 ms, ab und zu ein Ausreisser, sehr selten ein Verlust."""
    r = _ping_random.random()
    if r < 0.004:
        return None
    return 8.5 + _ping_random.uniform(0, 2.5) + (25 if r > 0.985 else 0)
