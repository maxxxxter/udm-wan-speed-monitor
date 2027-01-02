"""Abfrage-Thread und Zustandserkennung (Ausfall, Umschaltung, Wiederkehr)."""
from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any
from collections.abc import Callable
from pathlib import Path

from unifi_core import CertificateMismatch, Snapshot, UdmAuthError, UdmClient, UdmError
from unifi_core.client import RuleLookupError
from unifi_core.parser import parse

from .backfill import DAY, HISTORY_SPANS, WEEK, parse_dashboard

BACKFILL_EVERY = {DAY: 3600.0, WEEK: 6 * 3600.0}   # Verlauf des Routers: 24 h stuendlich, 7 Tage alle 6 Stunden

log = logging.getLogger('wanmon')
# eine Sperre fuer die Marke der Speedtest-Bremse ueber alle Monitore (es gibt eine Marke je Datenordner,
# und die Einzelinstanz-Sperre sorgt fuer einen Prozess je Datenordner)
_MARKER_LOCK = threading.Lock()


def auth_delay(failures: int, message: str = '') -> float:
    """Pause vor dem naechsten Anmeldeversuch: 1, 2, 5, 15, dann 30 Minuten. Bei „zu viele Versuche“ mindestens 5."""
    delay = Monitor.AUTH_BACKOFF[min(failures, len(Monitor.AUTH_BACKOFF) - 1)]
    if 'Zu viele' in message:
        delay = max(delay, 300.0)
    return delay


def speedtest_time(value: Any) -> float:
    """Zeitpunkt des letzten UDM-Speedtests in Sekunden seit 1970 (UniFi liefert Sekunden oder Millisekunden)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number / 1000 if number > 1e11 else number


def finish_speedtest(status: dict[str, Any], started_at: float, timed_out: bool) -> dict[str, Any]:
    """Abschluss eines Speedtests: ein abgebrochener (Frist vorbei, UDM misst noch) oder ein altes Ergebnis von
    einem frueheren Test zaehlt nicht als neues Ergebnis. Ohne Zeitangabe der UDM gilt das Ergebnis als neu."""
    result = dict(status, running=False)
    ran = speedtest_time(status.get('timestamp'))
    if timed_out or (ran and ran < started_at - 60):
        result.update(down_mbps=None, up_mbps=None, latency_ms=None)
    return result


def recent_speedtest(client: Any, min_age: float, now: float | None = None) -> bool:
    """Lief an der UDM in den letzten ``min_age`` Sekunden schon ein Speedtest, egal wer ihn gestartet hat?
    Kann die UDM das nicht sagen, gilt: nein (lieber einmal zu viel testen als nie)."""
    try:
        status = client.speedtest_status()
    except (UdmError, OSError, ValueError, AttributeError):
        return False
    if status.get('running'):
        return True
    last = speedtest_time(status.get('timestamp'))
    return bool(last) and (now or time.time()) - last < min_age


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
    # Abgelehnte Anmeldung: immer laengere Pausen statt jede Minute. UniFi OS sperrt ein Konto nach einigen
    # Fehlversuchen, ein falsches Passwort wuerde es sonst dauerhaft gesperrt halten.
    AUTH_BACKOFF = (60.0, 120.0, 300.0, 900.0, 1800.0)

    def __init__(self, client_factory: Callable[[], UdmClient], interval: float = 2.0, realtime: bool = False,
                 router: int = 0) -> None:
        self.client_factory = client_factory
        self.interval = interval
        self.realtime = realtime
        self.router = router
        self.want_clients = False
        self.want_plaintext = False
        self.want_backfill = False    # Luecken aus dem Verlauf des Routers fuellen (beim Start, stuendlich, nach Pausen)
        self.clients_limit = 6
        self.brake_rule = ''          # Name der UniFi-Regel fuer die Speedtest-Bremse, leer = aus
        self.brake_since = 0.0
        self.stream_seen = 0.0
        self._stream_thread: threading.Thread | None = None
        self._stream_obj = None   # laufender Event-Stream, damit stop() ihn sofort schliessen kann
        self.auth_retry_at = 0.0  # naechster Anmeldeversuch nach abgelehnter Anmeldung (0 = keiner geplant)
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
        self.active_rule_id = ''   # Kennung genau dieser Regel: geloest wird nur sie, nie eine gleichnamige andere
        self.brake_identity: dict[str, str] = {}   # Router und Site, auf denen die Regel liegt
        # Marke auf der Platte: wird VOR dem Einschalten geschrieben und erst nach dem bestaetigten Loesen geloescht.
        # So loest auch ein Neustart nach einem Absturz mitten im Einschalten die Regel wieder. None = ohne Marke.
        self.brake_marker: Path | None = None
        # Kennung genau dieser Aktivierung, steht auch in der Marke: geloescht wird nur die eigene Marke, nie die
        # eines neueren Tests (z. B. wenn ein verspaetetes Loesen nach dem Neuverbinden noch zurueckkommt)
        self.brake_token = ''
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
        auth_failures = 0
        speedtest_until = speedtest_next = speedtest_at = 0.0
        clients_next = 0.0
        plaintext_next = time.time() + 20
        backfill_next = {span: time.time() + 5 for span in HISTORY_SPANS}   # erst verbinden, dann nachladen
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
                    if command == 'speedtest' or command.startswith('speedtest:'):
                        min_age = float(command.split(':', 1)[1] or 0) if ':' in command else 0.0
                        if min_age > 0 and recent_speedtest(client, min_age):
                            # geplanter Test, aber ein anderes Geraet hat gerade getestet (oder testet noch)
                            self.results.put(('speedtest', {'running': False, 'skipped': True}))
                            continue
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
                        speedtest_at = time.time()
                        speedtest_until = speedtest_at + 120
                        speedtest_next = speedtest_at + 15
                        self.results.put(('speedtest', {'running': True}))
                if stop.is_set():
                    break
                snapshot = client.snapshot()
                if errors >= 3:   # laengere Stoerung vorbei: fehlende Zeit gleich beim Router nachfragen
                    backfill_next = dict.fromkeys(backfill_next, 0.0)
                errors = 0
                auth_failures = 0
                self.auth_retry_at = 0.0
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
                if self.want_backfill and not speedtest_until and hasattr(client, 'dashboard_history'):
                    self._backfill(client, backfill_next, stop)
                if speedtest_until and time.time() >= speedtest_next:
                    speedtest_next = time.time() + 5
                    status = client.speedtest_status()
                    if not status['running'] or time.time() > speedtest_until:
                        status = finish_speedtest(status, speedtest_at, timed_out=bool(status['running']))
                        speedtest_until = 0.0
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
                delay = auth_delay(auth_failures, str(exc))
                auth_failures += 1
                client.logged_in = False
                self.auth_retry_at = time.time() + delay
                self.results.put(('auth', str(exc)))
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
            # Laengere Takte (Stromsparmodus, Fehlerpause) duerfen weder die Bremse ueber ihre Frist halten noch
            # das Ende eines Speedtests verpassen
            if self.brake_since:
                delay = min(delay, max(1.0, self.brake_since + self.BRAKE_LIMIT - time.time()))
            if speedtest_until:
                delay = min(delay, max(1.0, min(speedtest_next, speedtest_until) - time.time()))
            stop.wait(max(0.0, delay - (time.monotonic() - started)))

    def _backfill(self, client, due: dict[int, float], stop: threading.Event) -> None:
        """Verlauf des Routers holen und ausgewertet weitergeben. Fehler sind hier nie schlimm: dann eben spaeter."""
        for span in HISTORY_SPANS:
            if stop.is_set() or time.time() < due[span]:
                continue
            due[span] = time.time() + BACKFILL_EVERY[span]
            try:
                history = parse_dashboard(client.dashboard_history(span), span)
            except CertificateMismatch:
                raise
            except (UdmError, OSError, ValueError) as exc:
                log.info('Verlauf des Routers (%s s) nicht lesbar: %s', span, exc)
                due[span] = time.time() + 6 * 3600.0
                continue
            if not history.empty and not stop.is_set():
                self.results.put(('backfill', history))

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
        """Eigentum zaehlt: Wir loesen nur die Regel, die wir selbst eingeschaltet haben (oder vielleicht haben),
        und nur ueber ihre Kennung auf genau dem Router und der Site, auf denen wir sie eingeschaltet haben.
        Das Eigentum endet erst mit einem bestaetigten Loesen; bis dahin liegt die Marke auf der Platte."""
        retry = time.time() - self.BRAKE_LIMIT + 30   # die Notbremse versucht es dann in 30 s erneut
        if enabled:
            self._switch_on(client, retry)
        else:
            self._switch_off(client, retry)
        if not self.brake_owned:
            self.active_rule = ''
            self.active_rule_id = ''
            self.brake_identity = {}
            self.brake_token = ''
        self.results.put(('brake', self.active_rule if self.brake_owned else ''))

    def _switch_on(self, client, retry: float) -> None:
        self.brake_since = time.time()   # vor dem Aufruf: ein gleichzeitiges Beenden muss wissen, dass sie gleich aktiv ist
        fresh = not self.brake_owned   # Eigentum aus einem frueheren, nicht bestaetigten Loesen bleibt immer
        if fresh:
            name = self.brake_rule or 'Speedtest-Bremse'
            try:
                rule = client.find_traffic_rule(name)
            except RuleLookupError as exc:   # nichts geschrieben
                self._brake_failed(exc, retry)
                return
            if rule.get('enabled'):
                # schon an und nicht von uns: Wunsch des Nutzers, nie abschalten
                self.brake_since = 0.0
                return
            identity = {'host': str(getattr(client, 'host', '')), 'site': str(getattr(client, 'site', '')),
                        'rule_id': str(rule['_id']), 'rule': name, 'token': uuid.uuid4().hex}
            try:
                self._write_marker(identity)
            except OSError as exc:   # ohne Marke kein Einschalten: nach einem Absturz liesse sie sich nicht mehr loesen
                self._brake_failed(exc, retry)
                return
            self.brake_owned = True
            self.active_rule, self.active_rule_id, self.brake_identity = name, identity['rule_id'], identity
            self.brake_token = identity['token']
        try:
            switched = client.set_traffic_rule_by_id(self.active_rule_id, True)
        except RuleLookupError as exc:
            # dieser Aufruf hat nichts geschrieben. Nur frisch erworbenes Eigentum faellt zurueck; stammt es aus
            # einem frueheren Einschalten, das noch nicht bestaetigt geloest ist, kann die Regel weiter aktiv sein.
            if fresh:
                self.brake_owned = False
                self._remove_marker()
            self._brake_failed(exc, retry)
        except Exception as exc:
            # Zustand auf dem Router unklar: auch ein gescheitertes Einschalten kann gegriffen haben, Marke bleibt
            self._brake_failed(exc, retry)
        else:
            if fresh and not switched:
                # zwischen Lesen und Schalten hat jemand anderes die Regel eingeschaltet: nicht unsere, nie abschalten
                self.brake_owned = False
                self._remove_marker()
                self.brake_since = 0.0
                return
            self.brake_since = time.time()

    def _switch_off(self, client, retry: float) -> None:
        if not self.brake_owned:
            self.brake_since = 0.0
            return
        here = {'host': str(getattr(client, 'host', '')), 'site': str(getattr(client, 'site', ''))}
        if not self.active_rule_id or any(self.brake_identity.get(k, '') != v for k, v in here.items()):
            # Router oder Site gewechselt (oder alter Zustand ohne Kennung): eine fremde gleichnamige Regel nie
            # anfassen. Der Nutzer bekommt den Hinweis, die Regel selbst zu pruefen.
            where = self.brake_identity.get('host') or '?'
            self.results.put(('brake_error', f'Regel "{self.active_rule}" auf {where} bitte in UniFi selbst prüfen '
                                             '(Router oder Site wurde gewechselt).'))
            self.brake_owned = False
            self.brake_released = True
            self.brake_since = 0.0
            self._remove_marker()
            return
        try:
            client.set_traffic_rule_by_id(self.active_rule_id, False)
        except RuleLookupError as exc:
            if 'gibt es auf diesem Router nicht' in str(exc):   # Regel geloescht: nichts mehr zu loesen
                self.brake_owned = False
                self.brake_released = True
                self.brake_since = 0.0
                self._remove_marker()
            else:
                self._brake_failed(exc, retry)
        except Exception as exc:
            self._brake_failed(exc, retry)
        else:
            self.brake_owned = False
            self.brake_released = True
            self.brake_since = 0.0
            self._remove_marker()

    def _brake_failed(self, exc: Exception, retry: float) -> None:
        log.warning('Speedtest-Bremse: %s', exc)
        self.brake_since = retry if self.brake_owned else 0.0
        self.results.put(('brake_error', str(exc)))

    def _write_marker(self, identity: dict[str, str]) -> None:
        if self.brake_marker is None:
            return
        with _MARKER_LOCK:   # gemeinsam mit _remove_marker aller Monitore: Pruefen+Loeschen ist sonst nicht atomar
            self._write_marker_locked(identity)

    def _write_marker_locked(self, identity: dict[str, str]) -> None:
        assert self.brake_marker is not None
        tmp = self.brake_marker.with_name(f'{self.brake_marker.name}.{os.getpid()}.{threading.get_ident()}.tmp')
        try:
            with open(tmp, 'w', encoding='utf-8') as handle:
                json.dump(dict(identity, since=time.time()), handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.brake_marker)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)

    def _remove_marker(self) -> None:
        if self.brake_marker is None:
            return
        with _MARKER_LOCK:
            self._remove_marker_locked()

    def _remove_marker_locked(self) -> None:
        if self.brake_marker is not None:
            if self.brake_token:
                try:
                    data = json.loads(self.brake_marker.read_text(encoding='utf-8'))
                    theirs = str(data.get('token', '')) if isinstance(data, dict) else '?'
                except FileNotFoundError:
                    return
                except (OSError, ValueError) as exc:
                    log.warning('Marke der Speedtest-Bremse unlesbar, bleibt liegen: %s', exc)
                    return
                if theirs != self.brake_token:
                    return   # Marke eines neueren Tests: gehoert nicht uns
            try:
                self.brake_marker.unlink(missing_ok=True)
            except OSError as exc:
                log.warning('Marke der Speedtest-Bremse nicht entfernt: %s', exc)

    def adopt_marker(self) -> bool:
        """Beim Start: eine Marke vom letzten Lauf uebernehmen (die Regel gehoert uns noch). True, wenn eine da war."""
        if self.brake_marker is None or not self.brake_marker.exists():
            return False
        try:
            data = json.loads(self.brake_marker.read_text(encoding='utf-8'))
            identity = {k: str(data.get(k, '')) for k in ('host', 'site', 'rule_id', 'rule', 'token')}
        except (OSError, ValueError, AttributeError) as exc:
            log.warning('Marke der Speedtest-Bremse unlesbar: %s', exc)
            identity = {'host': '', 'site': '', 'rule_id': '', 'rule': '', 'token': ''}
        self.brake_owned = True
        self.brake_identity = identity
        self.active_rule = identity['rule'] or 'Speedtest-Bremse'
        self.active_rule_id = identity['rule_id']
        self.brake_token = identity['token']   # leer bei alten oder unlesbaren Marken: dann gilt sie als unsere
        return True
