"""Leitungsqualitaet: eigener Ping ins Internet fuer Paketverlust, Jitter und den Bufferbloat-Test.

Die UDM meldet nur einen Durchschnitts-Ping. Fuer Ruckler in Spielen und Videocalls zaehlen aber
verlorene Pakete und schwankende Laufzeiten. Deshalb pingt die App selbst, ohne Adminrechte:
ueber das Windows-Programm ``ping`` (ICMP) oder, falls das nicht geht, per TCP-Verbindungsaufbau.
"""
from __future__ import annotations

import logging
import os
import ipaddress
import re
import socket
import statistics
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
import itertools

log = logging.getLogger('wanmon')

TARGETS = ('1.1.1.1', '8.8.8.8', '9.9.9.9')
# Laufzeit in der Ausgabe von ping, unabhaengig von der Sprache von Windows: das Wort davor heisst je nach Sprache
# time, Zeit, temps, tiempo, durata, czas, tijd, tempo, 時間, 时间, 시간 oder время. Verlaesslich ist nur die Einheit
# direkt hinter der Zahl (ms, russisch мс). Bytes und TTL stehen ohne Einheit da. Beispiele:
#   Antwort von 1.1.1.1: Bytes=32 Zeit=12ms TTL=57      Réponse de 1.1.1.1 : octets=32 temps=12 ms TTL=57
#   64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=12.3 ms
_RTT = re.compile(r'[=<]\s*(\d+(?:[.,]\d+)?)\s*(?:ms|мс)(?![^\W\d_])', re.IGNORECASE)
_REPLY = re.compile(r'\bTTL[=:]', re.IGNORECASE)   # Zeile einer echten Antwort, in allen Sprachen gleich


class UnreadablePing(subprocess.SubprocessError):
    """ping meldet eine Antwort (TTL), aber keine lesbare Laufzeit: unbekanntes Ausgabeformat. Der Pinger
    wechselt dann auf den TCP-Ersatz, statt jede Antwort als Verlust zu zaehlen."""


def parse_rtt(text: str) -> float | None:
    """Laufzeit in ms aus der Ausgabe von ping, None bei Verlust. ``UnreadablePing``, wenn eine Antwort da ist,
    die Laufzeit sich aber nicht lesen laesst."""
    for line in text.splitlines():
        match = _RTT.search(line)
        if match:   # erste Zeile mit Laufzeit ist die Antwort (IPv6-Antworten haben kein TTL)
            return float(match.group(1).replace(',', '.'))
        if _REPLY.search(line):
            raise UnreadablePing(f'Laufzeit nicht lesbar: {line.strip()[:120]}')
    return None


@dataclass(slots=True)
class Quality:
    samples: int
    loss_pct: float
    rtt_ms: float | None
    jitter_ms: float | None
    rtt_max_ms: float | None
    local_loss_pct: float = 0.0   # Aussetzer im Heimnetz (auch das Gateway antwortete nicht), nicht in loss_pct


def summarize(rtts: list[float | None]) -> Quality:
    """``None`` steht fuer ein verlorenes Paket. Jitter = mittlere Differenz aufeinanderfolgender Laufzeiten (RFC 3550, vereinfacht)."""
    if not rtts:
        return Quality(0, 0.0, None, None, None)
    received = [r for r in rtts if r is not None]
    loss = 100.0 * (len(rtts) - len(received)) / len(rtts)
    if not received:
        return Quality(len(rtts), loss, None, None, None)
    diffs = [abs(b - a) for a, b in itertools.pairwise(received)]
    return Quality(len(rtts), loss, statistics.fmean(received), statistics.fmean(diffs) if diffs else 0.0, max(received))


def bufferbloat_grade(idle_ms: float | None, loaded_ms: float | None) -> tuple[str, float | None]:
    """Note aus dem Anstieg der Laufzeit unter Last (Grenzen wie bei gaengigen Bufferbloat-Tests)."""
    if idle_ms is None or loaded_ms is None:
        return '?', None
    increase = max(0.0, loaded_ms - idle_ms)
    for limit, grade in ((5, 'A+'), (30, 'A'), (60, 'B'), (200, 'C'), (400, 'D')):
        if increase < limit:
            return grade, increase
    return 'F', increase


def _no_window() -> dict:
    if sys.platform == 'win32':
        return {'creationflags': 0x08000000}  # CREATE_NO_WINDOW
    return {}


_LABEL = re.compile(r'[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?')
_ZONE = re.compile(r'[0-9A-Za-z_.-]{1,64}')


def valid_target(target: str) -> bool:
    """Nur IP-Adressen (auch IPv6 mit Zone, z. B. fe80::1%12) und Hostnamen (auch mit Unterstrich und
    Umlauten). Kein fuehrendes '-', sonst haelt ping das Ziel fuer eine Option; das Ziel kann aus einer
    importierten Einstellungsdatei stammen."""
    if not isinstance(target, str) or not target or len(target) > 253 or not target.isprintable() or any(c.isspace() for c in target):
        return False
    try:
        ipaddress.ip_address(target)
    except ValueError:
        pass
    else:
        return '%' not in target or bool(_ZONE.fullmatch(target.split('%', 1)[1]))
    try:
        ascii_name = target.encode('idna').decode('ascii')
    except UnicodeError:
        return False
    labels = ascii_name[:-1].split('.') if ascii_name.endswith('.') else ascii_name.split('.')
    return all(_LABEL.fullmatch(label) for label in labels)


def system_tool(name: str) -> str:
    """Absoluter Pfad eines Windows-Systemprogramms (ping.exe, cmd.exe), damit eine gleichnamige Datei im
    App- oder Arbeitsordner nie statt des echten Programms startet. Ausserhalb von Windows: Name ueber PATH."""
    if sys.platform == 'win32':
        root = os.environ.get('SYSTEMROOT') or os.environ.get('WINDIR') or r'C:\Windows'
        return os.path.join(root, 'System32', name + '.exe')
    return name


def decode_console(data: bytes) -> str:
    """Ausgabe von Konsolenprogrammen lesen. Windows-ping schreibt in der OEM-Codepage (Deutsch: CP850), nicht in
    CP1252; unlesbare Bytes werden ersetzt statt den Mess-Thread mit einem UnicodeDecodeError zu beenden."""
    if sys.platform == 'win32':
        try:
            return data.decode('oem', errors='replace')
        except LookupError:
            pass
    return data.decode('utf-8', errors='replace')


def icmp_ping(target: str, timeout: float = 1.0) -> float | None:
    """Ein ICMP-Ping ueber das System-``ping``. Liefert Millisekunden oder None bei Verlust."""
    if not valid_target(target):
        return None
    if sys.platform == 'win32':
        cmd = [system_tool('ping'), '-n', '1', '-w', str(int(timeout * 1000)), target]
    else:
        cmd = ['ping', '-n', '-c', '1', '-W', str(max(1, int(timeout))), target]
    result = subprocess.run(cmd, capture_output=True, timeout=timeout + 2, check=False, **_no_window())
    # Rueckgabewert 0 allein reicht nicht: Windows meldet auch bei „Zielhost nicht erreichbar“ 0
    return parse_rtt(decode_console(result.stdout or b'')) if result.returncode == 0 else None


def tcp_ping(target: str, timeout: float = 1.0, port: int = 443) -> float | None:
    """Ersatz ohne ICMP: Dauer des TCP-Verbindungsaufbaus."""
    started = time.perf_counter()
    try:
        with socket.create_connection((target, port), timeout=timeout):
            return (time.perf_counter() - started) * 1000
    except OSError:
        return None


class Pinger:
    """Pingt im Hintergrund einmal pro Sekunde und haelt die letzten ``window`` Ergebnisse.

    Mit ``gateway`` (Adresse der UDM im Heimnetz) wird jeder verlorene Ping gegengeprueft: Antwortet auch das
    Gateway nicht, lag der Aussetzer im Heimnetz (WLAN des PCs, Kabel, Switch) und nicht an der Internetleitung.
    Solche Aussetzer zaehlen nicht als Leitungsverlust, sondern getrennt als ``local_loss_pct``. Das Gateway
    wird nur nach einem Verlust gepingt, im Normalbetrieb also kein zusaetzlicher Ping.
    """

    def __init__(self, target: str = TARGETS[0], interval: float = 1.0, window: int = 60, gateway: str = '') -> None:
        self.target = target
        self.gateway = gateway if gateway and gateway != target and valid_target(gateway) else ''
        self.interval = interval
        # (Zeit, RTT oder None, Aussetzer im Heimnetz)
        self.samples: deque[tuple[float, float | None, bool]] = deque(maxlen=3600)
        self.window = window
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._probe = icmp_ping
        self._lock = threading.Lock()

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name='pinger', daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread = None

    def _run(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                rtt = self._probe(self.target)
            except (OSError, subprocess.SubprocessError) as exc:
                log.info('ICMP-Ping nicht moeglich (%s), nutze TCP', exc)
                self._probe = tcp_ping
                rtt = self._probe(self.target)
            local = rtt is None and self._gateway_lost()
            with self._lock:
                self.samples.append((time.time(), rtt, local))
            self._stop.wait(max(0.0, self.interval - (time.monotonic() - started)))

    def _gateway_lost(self) -> bool:
        """Nach einem Verlust: antwortet auch das Gateway nicht? Dann lag es am Heimnetz. Ohne Gateway: nein."""
        if not self.gateway or self._stop.is_set():
            return False
        try:
            return self._probe(self.gateway) is None
        except (OSError, subprocess.SubprocessError):
            return False

    def since(self, timestamp: float) -> list[float | None]:
        """Laufzeiten ab ``timestamp``; Aussetzer im Heimnetz fehlen, sie sagen nichts ueber die Leitung."""
        with self._lock:
            return [rtt for ts, rtt, local in self.samples if ts >= timestamp and not local]

    def recent(self) -> list[tuple[float, float | None]]:
        """Kopie der gehaltenen Messungen (Zeit, RTT) ohne Aussetzer im Heimnetz, sicher gegen den Ping-Thread."""
        with self._lock:
            return [(ts, rtt) for ts, rtt, local in self.samples if not local]

    def quality(self, seconds: float | None = None) -> Quality:
        """Qualitaet der letzten ``seconds`` Sekunden (Zeitfenster, nicht Anzahl: ein Ping kann laenger dauern)."""
        since = time.time() - (seconds or self.window)
        with self._lock:
            window = [(rtt, local) for ts, rtt, local in self.samples if ts >= since]
        result = summarize([rtt for rtt, local in window if not local])
        local = sum(1 for _rtt, flag in window if flag)
        if window and local:
            result.local_loss_pct = 100.0 * local / len(window)
        return result
