"""Demo-Modus (``--demo``): erzeugt realistische Werte ohne Router, zum Ausprobieren und fuer Screenshots."""
from __future__ import annotations

import math
import random
import time
from typing import Any

from unifi_core import Snapshot, WanReading


class DemoClient:
    """Verhaelt sich wie ``UdmClient``; WAN 1 Glasfaser, WAN 2 Kabel, WAN 3 LTE-Backup."""

    def __init__(self, *_: Any, **__: Any) -> None:
        self.logged_in = True
        self.start = time.time()
        self.random = random.Random(7)
        self.speedtest_started = 0.0

    def login(self) -> None:
        pass

    def logout(self) -> None:
        pass

    def snapshot(self) -> Snapshot:
        t = time.time() - self.start
        r = self.random
        burst = max(0.0, math.sin(t / 9.0)) ** 6
        down1 = 180e6 + 520e6 * burst + 90e6 * abs(math.sin(t / 2.3)) + r.uniform(0, 40e6)
        up1 = 30e6 + 120e6 * max(0.0, math.sin(t / 13.0 + 1)) ** 4 + r.uniform(0, 8e6)
        down2 = 25e6 + 30e6 * abs(math.sin(t / 5.1)) + r.uniform(0, 6e6)
        up2 = 4e6 + 5e6 * abs(math.sin(t / 7.7)) + r.uniform(0, 1e6)
        ping1 = 8.5 + 4 * burst + r.uniform(0, 1.5)
        ping2 = 17 + r.uniform(0, 5)
        return Snapshot(time.time(), [
            WanReading(1, down1, up1, ping1, True, True, '203.0.113.24', 'Glasfaser', 'demo'),
            WanReading(2, down2, up2, ping2, True, False, '198.51.100.7', 'Kabel', 'demo'),
            WanReading(3, r.uniform(0, 2e5), r.uniform(0, 1e5), 41 + r.uniform(0, 9), True, False, '192.0.2.81', 'LTE', 'demo'),
        ], gateway='UDM Pro Max (Demo)')

    def raw(self) -> dict[str, Any]:
        return {'demo': True}

    def start_speedtest(self) -> None:
        self.speedtest_started = time.time()

    def speedtest_status(self) -> dict[str, Any]:
        running = time.time() - self.speedtest_started < 20
        return {'running': running, 'down_mbps': None if running else 912.4, 'up_mbps': None if running else 486.1,
                'latency_ms': None if running else 9, 'timestamp': None}
