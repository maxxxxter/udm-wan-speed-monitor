"""Demo-Modus: erfundene Werte muessen zueinander passen, so wie es an einer echten UDM waere."""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from wanmonitor import demo
from wanmonitor.extras import nat_kind


class DemoSnapshotTest(unittest.TestCase):
    def _run(self, seconds: int = 180):
        clock = SimpleNamespace(now=1_000_000.0)
        with mock.patch.object(demo, 'time', SimpleNamespace(time=lambda: clock.now)):
            client = demo.DemoClient()
            for second in range(seconds):
                clock.now = 1_000_000.0 + second
                yield second, client.snapshot(), client.clients()

    def test_nur_eine_leitung_aktiv_reserven_fast_leer(self) -> None:
        for second, snapshot, _clients in self._run():
            with self.subTest(second=second):
                self.assertEqual([(r.index, r.online, r.active) for r in snapshot.readings],
                                 [(1, True, True), (2, True, False), (3, True, False)])
                self.assertEqual(snapshot.active_index, 1)
                for reading in snapshot.readings[1:]:   # Reserve: nur Pruefpakete, kein Nutzverkehr
                    self.assertLess(reading.down_bps, 1e6)
                    self.assertLess(reading.up_bps, 1e6)

    def test_geraete_passen_in_die_aktive_leitung(self) -> None:
        for second, snapshot, clients in self._run():
            wan = snapshot.readings[0]
            with self.subTest(second=second):
                self.assertLessEqual(sum(c['down_bps'] for c in clients), wan.down_bps)
                self.assertLessEqual(sum(c['up_bps'] for c in clients), wan.up_bps)
                self.assertLessEqual(wan.down_bps, 1e9)   # Tarif der Demo: 1 Gbit/s

    def test_beispieladressen_zeigen_kein_doppel_nat(self) -> None:
        _second, snapshot, _clients = next(self._run(1))
        self.assertEqual([nat_kind(r.ip) for r in snapshot.readings], ['', '', ''])


if __name__ == '__main__':
    unittest.main()
