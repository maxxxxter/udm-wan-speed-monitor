"""Abfrage-Thread und Zustandserkennung (Ausfall, Umschaltung, Wiederkehr)."""
from __future__ import annotations

import logging
import queue
import threading
import time
from dataclasses import dataclass
from collections.abc import Callable

from unifi_core import CertificateMismatch, Snapshot, UdmAuthError, UdmClient, UdmError
from unifi_core.client import RuleLookupError
from unifi_core.parser import parse

log = logging.getLogger('wanmon')


@dataclass(slots=True)
class StateChange:
    wan: int
    kind: str          # offline, recovered, failover, unreachable, reachable
    timestamp: float
    detail: str = ''
    quiet: bool = False   # nur fuer den Verlauf, keine Benachrichtigung (z. B. schon beim Start offline)


class ClientList(list):
    """Geraeteliste mit der angefragten Hoechstzahl: nur eine vollstaendige Liste taugt zum Erkennen neuer Geraete."""

    def __init__(self, items, limit: int) -> None:
        super().__init__(items)
        self.limit = limit

    @property
    def complete(self) -> bool:
        return len(self) < self.limit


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
                    # beim Start schon offline: als Ausfall festhalten, aber nicht melden
                    self.online[reading.index] = False
                    changes.append(StateChange(reading.index, 'offline', now, 'beim Start', quiet=True))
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

    CLIENTS_EVERY = 5.0
    BRAKE_LIMIT = 180.0
    STREAM_FALLBACK = 15.0  # solange der Stream laeuft, nur noch alle 15 s voll abfragen (fuer Ping und Status)

    def __init__(self, client_factory: Callable[[], UdmClient], interval: float = 2.0, realtime: bool = False,
                 router: int = 0) -> None:
        self.client_factory = client_factory
        self.interval = interval
        self.realtime = realtime
        self.router = router
        self.want_clients = False
        self.want_plaintext = False
        self.clients_limit = 6
        self.brake_rule = ''          # Name der UniFi-Regel fuer die Speedtest-Bremse, leer = aus
        self.brake_since = 0.0
        self.stream_seen = 0.0
        self._stream_thread: threading.Thread | None = None
        self._stream_obj = None   # laufender Event-Stream, damit stop() ihn sofort schliessen kann
        self.results: queue.Queue = queue.Queue()
        self.commands: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        # schuetzt das Schalten der Bremse: Beenden wartet, bis ein laufendes Einschalten fertig ist, und loest dann
        self._brake_lock = threading.RLock()
        self._brake_busy = False
        self.brake_owned = False   # die Bremse-Regel wurde von uns eingeschaltet und ist noch nicht sicher geloest
        self.brake_released = False   # in diesem Lauf wurde die Regel nachweislich geloest
        self.active_rule = ''      # Name der Regel, die uns gehoert; gilt bis zum bestaetigten Loesen, auch wenn
                                   # der Nutzer die Einstellung inzwischen umbenannt oder abgeschaltet hat
        self._thread: threading.Thread | None = None
        self.client: UdmClient | None = None

    def start(self) -> None:
        self.stop()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._stop,), name='udm-poll', daemon=True)
        self._thread.start()

    def stop(self, wait: float = 0.0) -> None:
        """Abfrage beenden. Eine aktive Speedtest-Bremse wird geloest; ``wait`` > 0 wartet darauf hoechstens so
        viele Sekunden (beim Beenden der App, damit keine drosselnde Regel auf dem Router stehen bleibt)."""
        self._stop.set()
        stream = self._stream_obj
        if stream is not None:   # blockiertes Lesen sofort beenden, sonst haelt der Stream die Verbindung bis zum Timeout
            stream.close()
        client = self.client
        if client is not None:
            def finish() -> None:
                try:
                    with self._brake_lock:
                        if self.brake_owned:
                            self._brake(client, False)
                finally:
                    client.logout()
            # nur warten, wenn die Bremse unsere ist oder gerade geschaltet wird; ein reines Abmelden haelt nicht auf
            must_wait = wait > 0 and bool(self.brake_owned or self._brake_busy)
            worker = threading.Thread(target=finish, daemon=True)
            worker.start()
            if must_wait:
                worker.join(wait)
        self.client = None

    def request(self, command: str) -> None:
        """Auftraege fuer den Abfrage-Thread, z. B. ``speedtest``."""
        self.commands.put(command)

    def _run(self, stop: threading.Event) -> None:
        client = self.client_factory()
        self.client = client
        errors = 0
        speedtest_until = speedtest_next = 0.0
        clients_next = 0.0
        plaintext_next = time.time() + 20
        while not stop.is_set():
            started = time.monotonic()
            streaming = time.time() - self.stream_seen < 10
            # Notbremse unabhaengig davon, ob die Abfrage gerade klappt (die Regel darf nie haengen bleiben)
            if self.brake_since and time.time() - self.brake_since > self.BRAKE_LIMIT:
                self._brake(client, False)
            # Frist des Speedtests unabhaengig davon pruefen, ob die Abfragen gerade klappen
            if speedtest_until and time.time() > speedtest_until:
                speedtest_until = 0.0
                if self.brake_owned:
                    self._brake(client, False)
                self.results.put(('speedtest', {'running': False}))
            try:
                while not self.commands.empty():
                    command = self.commands.get_nowait()
                    if command == 'brake_off':
                        # die letzte Sitzung endete mit unserer Regel aktiv: sie gehoert uns, jetzt loesen
                        self.brake_owned = True
                        self._brake(client, False)
                        continue
                    if command == 'speedtest':
                        if self.brake_rule:
                            with self._brake_lock:
                                self._brake_busy = True
                                try:
                                    if stop.is_set():
                                        break
                                    self._brake(client, True)
                                finally:
                                    self._brake_busy = False
                        if stop.is_set():   # waehrenddessen beendet: nicht mehr testen, Bremse wieder loesen
                            with self._brake_lock:
                                if self.brake_owned:
                                    self._brake(client, False)
                            break
                        try:
                            client.start_speedtest()
                        except (UdmError, OSError, ValueError) as exc:
                            # Start abgelehnt: Bremse sofort loesen und der App melden, damit sie neu starten darf
                            if self.brake_owned:
                                self._brake(client, False)
                            self.results.put(('speedtest', {'running': False, 'error': str(exc)}))
                            continue
                        speedtest_until = time.time() + 120
                        speedtest_next = time.time() + 15
                        self.results.put(('speedtest', {'running': True}))
                if stop.is_set():
                    break
                snapshot = client.snapshot()
                errors = 0
                if not stop.is_set():
                    self.results.put(('snapshot', snapshot))
                if self.realtime and self._stream_thread is None and hasattr(client, 'cookies') and not getattr(client, 'integration_only', False):
                    self._stream_thread = threading.Thread(target=self._stream, args=(client, stop), name='udm-stream', daemon=True)
                    self._stream_thread.start()
                if (self.want_clients or speedtest_until) and time.time() >= clients_next and hasattr(client, 'clients'):
                    clients_next = time.time() + self.CLIENTS_EVERY
                    limit = self.clients_limit
                    self.results.put(('clients', ClientList(client.clients(limit), limit)))
                if self.want_plaintext and time.time() >= plaintext_next and hasattr(client, 'dpi_by_app'):
                    plaintext_next = time.time() + 60
                    self.results.put(('plaintext', client.dpi_by_app()))
                if speedtest_until and time.time() >= speedtest_next:
                    speedtest_next = time.time() + 5
                    status = client.speedtest_status()
                    if not status['running'] or time.time() > speedtest_until:
                        speedtest_until = 0.0
                        status['running'] = False
                        if self.brake_owned:
                            self._brake(client, False)
                    self.results.put(('speedtest', status))
                delay = self.STREAM_FALLBACK if streaming and not speedtest_until else self.interval
                if self.want_clients:
                    delay = min(delay, self.CLIENTS_EVERY)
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

    def _stream(self, client: UdmClient, stop: threading.Event) -> None:
        """Echtzeit-Werte aus dem Event-Stream. Gibt nach mehreren Fehlschlaegen auf, die Abfrage laeuft ja weiter."""
        from unifi_core.stream import EventStream, StreamClosed
        failures = 0
        while not stop.is_set() and failures < 5:
            stream = EventStream(client)
            self._stream_obj = stream
            if stop.is_set():
                break
            try:
                for gateway in stream.gateways():
                    if stop.is_set():
                        stream.close()
                        return
                    snapshot = parse({'data': [gateway]}, getattr(client, 'last_health', None), now=time.time())
                    if snapshot is not None and snapshot.readings:
                        snapshot.gateway = snapshot.gateway or 'UDM'
                        self.stream_seen = time.time()
                        failures = 0
                        self.results.put(('snapshot', snapshot))
            except CertificateMismatch as exc:
                self.results.put(('certificate', exc))
                return
            except (StreamClosed, UdmError, OSError) as exc:
                failures += 1
                log.info('Event-Stream unterbrochen (%s), Versuch %d', exc, failures)
            except Exception:
                failures += 1
                log.exception('Unerwarteter Fehler im Event-Stream')
            stop.wait(min(60, 5 * failures))
        self._stream_obj = None
        if failures >= 5:
            log.info('Event-Stream nicht verfuegbar, bleibe bei der regelmaessigen Abfrage')

    def _brake(self, client, enabled: bool) -> None:
        """Speedtest-Bremse schalten. Fehler werden gemeldet, halten den Speedtest aber nicht auf."""
        with self._brake_lock:
            self._switch_brake(client, enabled)

    def _switch_brake(self, client, enabled: bool) -> None:
        """Eigentum zaehlt: Wir loesen nur eine Regel, die wir selbst eingeschaltet haben (oder vielleicht haben).
        Das Eigentum endet erst mit einem erfolgreichen Loesen; die App speichert es, damit ein Neustart nachloest."""
        retry = time.time() - self.BRAKE_LIMIT + 30   # die Notbremse versucht es dann in 30 s erneut
        if enabled:
            self.brake_since = time.time()   # vor dem Aufruf: ein gleichzeitiges Beenden muss wissen, dass sie gleich aktiv ist
            if not self.brake_owned:
                self.active_rule = self.brake_rule or 'Speedtest-Bremse'
            rule = self.active_rule
        else:
            rule = self.active_rule or self.brake_rule or 'Speedtest-Bremse'
        try:
            changed = client.set_traffic_rule(rule, enabled)
        except RuleLookupError as exc:
            # nichts geschrieben: an der Regel hat sich durch diesen Aufruf nichts geaendert
            log.warning('Speedtest-Bremse: %s', exc)
            self.brake_since = retry if self.brake_owned else 0.0
            self.results.put(('brake_error', str(exc)))
        except Exception as exc:
            # Zustand auf dem Router unklar: auch ein gescheitertes Einschalten kann gegriffen haben
            log.warning('Speedtest-Bremse: %s', exc)
            if enabled:
                self.brake_owned = True
            self.brake_since = retry if self.brake_owned else 0.0
            self.results.put(('brake_error', str(exc)))
        else:
            if enabled:
                # schon an und nicht von uns: Wunsch des Nutzers, nie abschalten. Schon an und von uns
                # (Loesen war gescheitert): bleibt unsere und wird weiter geloest.
                self.brake_owned = self.brake_owned or bool(changed)
                self.brake_since = time.time() if self.brake_owned else 0.0
            else:
                self.brake_owned = False
                self.brake_released = True
                self.brake_since = 0.0
        if not self.brake_owned:
            self.active_rule = ''
        # Name der eigenen Regel (leer = keine): die App merkt ihn sich fuer ein Nachloesen nach dem Neustart
        self.results.put(('brake', self.active_rule if self.brake_owned else ''))
