"""Abfrage-Thread und Zustandserkennung (Ausfall, Umschaltung, Wiederkehr)."""
from __future__ import annotations

import logging
import queue
import threading
import time
from dataclasses import dataclass
from typing import Callable

from unifi_core import CertificateMismatch, Snapshot, UdmAuthError, UdmClient, UdmError

log = logging.getLogger('wanmon')


@dataclass(slots=True)
class StateChange:
    wan: int
    kind: str          # offline, recovered, failover, unreachable, reachable
    timestamp: float
    detail: str = ''


class StateTracker:
    """Vergleicht aufeinanderfolgende Momentaufnahmen und meldet Zustandswechsel.

    Ein WAN gilt erst nach ``confirm`` aufeinanderfolgenden Offline-Meldungen als ausgefallen,
    damit einzelne Aussetzer keinen Fehlalarm ausloesen.
    """

    def __init__(self, confirm: int = 2) -> None:
        self.confirm = confirm
        self.online: dict[int, bool] = {}
        self.pending: dict[int, int] = {}
        self.active: int | None = None
        self.reachable = True
        self.errors = 0

    def update(self, snapshot: Snapshot) -> list[StateChange]:
        changes: list[StateChange] = []
        now = snapshot.timestamp
        if not self.reachable:
            self.reachable = True
            changes.append(StateChange(0, 'reachable', now))
        self.errors = 0
        for reading in snapshot.readings:
            if reading.online is None:
                continue
            previous = self.online.get(reading.index)
            if reading.online:
                self.pending[reading.index] = 0
                if previous is False:
                    changes.append(StateChange(reading.index, 'recovered', now))
                self.online[reading.index] = True
            else:
                count = self.pending.get(reading.index, 0) + 1
                self.pending[reading.index] = count
                if previous is None and count >= 1 and reading.index not in self.online:
                    self.online[reading.index] = False  # beim Start schon offline: merken, nicht melden
                    continue
                if previous and count >= self.confirm:
                    self.online[reading.index] = False
                    changes.append(StateChange(reading.index, 'offline', now))
        active = snapshot.active_index
        if active is not None:
            if self.active is not None and active != self.active:
                changes.append(StateChange(active, 'failover', now, f'{self.active}>{active}'))
            self.active = active
        return changes

    def failed(self, timestamp: float, limit: int = 3) -> list[StateChange]:
        self.errors += 1
        if self.reachable and self.errors >= limit:
            self.reachable = False
            return [StateChange(0, 'unreachable', timestamp)]
        return []


class Monitor:
    """Fragt die UDM in einem Hintergrund-Thread ab und legt Ergebnisse in eine Queue.

    Die Oberflaeche holt sie im Tk-Thread ab (``drain``), damit Tk nie aus fremden Threads angefasst wird.
    """

    def __init__(self, client_factory: Callable[[], UdmClient], interval: float = 2.0) -> None:
        self.client_factory = client_factory
        self.interval = interval
        self.results: queue.Queue = queue.Queue()
        self.commands: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.client: UdmClient | None = None

    def start(self) -> None:
        self.stop()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._stop,), name='udm-poll', daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        client = self.client
        if client is not None:
            threading.Thread(target=client.logout, daemon=True).start()
        self.client = None

    def request(self, command: str) -> None:
        """Auftraege fuer den Abfrage-Thread, z. B. ``speedtest``."""
        self.commands.put(command)

    def _run(self, stop: threading.Event) -> None:
        client = self.client_factory()
        self.client = client
        errors = 0
        speedtest_until = speedtest_next = 0.0
        while not stop.is_set():
            started = time.monotonic()
            try:
                while not self.commands.empty():
                    command = self.commands.get_nowait()
                    if command == 'speedtest':
                        client.start_speedtest()
                        speedtest_until = time.time() + 120
                        speedtest_next = time.time() + 15
                        self.results.put(('speedtest', {'running': True}))
                snapshot = client.snapshot()
                errors = 0
                if not stop.is_set():
                    self.results.put(('snapshot', snapshot))
                if speedtest_until and time.time() >= speedtest_next:
                    speedtest_next = time.time() + 5
                    status = client.speedtest_status()
                    if not status['running'] or time.time() > speedtest_until:
                        speedtest_until = 0.0
                        status['running'] = False
                    self.results.put(('speedtest', status))
                delay = self.interval
            except CertificateMismatch as exc:
                self.results.put(('certificate', exc))
                return
            except UdmAuthError as exc:
                self.results.put(('auth', str(exc)))
                delay = 60.0
            except (UdmError, OSError, ValueError) as exc:
                errors += 1
                client.logged_in = False
                self.results.put(('error', (errors, str(exc))))
                delay = min(30.0, self.interval * (1 + errors))
            except Exception as exc:  # nie den Thread sterben lassen
                errors += 1
                log.exception('Unerwarteter Fehler bei der Abfrage')
                self.results.put(('error', (errors, str(exc))))
                delay = min(30.0, self.interval * (1 + errors))
            stop.wait(max(0.0, delay - (time.monotonic() - started)))
