"""Kleine Helfer ohne Oberflaeche: Ampel, DNS-Check, IP- und Geraete-Waechter, Failover-Luecke, Tageszeit-Profil."""
from __future__ import annotations

import ipaddress
import os
import socket
import statistics
import struct
import time
from collections import defaultdict
from datetime import datetime

from .i18n import _
from .quality import Quality

# --- Ampel: reicht die Leitung gerade fuer Videocall und Gaming? ----------------------------------
# Grenzwerte angelehnt an die Empfehlungen von Zoom/Teams (Ping < 150 ms, Jitter < 30 ms, Verlust < 1 %)
# und an uebliche Werte fuer schnelle Online-Spiele (Ping < 60 ms, Jitter < 15 ms, Verlust < 0,5 %).
CALL_LIMITS = (150.0, 30.0, 1.0)
GAME_LIMITS = (60.0, 15.0, 0.5)


def suitable(q: Quality, limits: tuple[float, float, float]) -> bool | None:
    if q.samples < 10 or q.rtt_ms is None:
        return None
    rtt, jitter, loss = limits
    return q.rtt_ms < rtt and (q.jitter_ms or 0.0) < jitter and q.loss_pct < loss


def call_light(q: Quality) -> tuple[str, str]:
    """Text und Stufe (ok, warning, error, muted) fuer die Ampel."""
    call, game = suitable(q, CALL_LIMITS), suitable(q, GAME_LIMITS)
    if call is None:
        return '', 'muted'
    mark = lambda ok: '✓' if ok else '✗'  # noqa: E731
    text = _('Videocall {c} · Gaming {g}').format(c=mark(call), g=mark(game))
    return text, 'ok' if call and game else 'warning' if call else 'error'


# --- DNS-Check ------------------------------------------------------------------------------------
DNS_SERVERS = (('Cloudflare', '1.1.1.1'), ('Google', '8.8.8.8'), ('Quad9', '9.9.9.9'))
DNS_NAMES = ('wikipedia.org', 'github.com', 'example.com', 'heise.de', 'tagesschau.de')


def dns_query(server: str, name: str, timeout: float = 2.0) -> float | None:
    """Eine A-Abfrage per UDP, Antwortzeit in ms oder None. Ohne Fremdpakete."""
    ident = int.from_bytes(os.urandom(2), 'big')
    packet = struct.pack('>HHHHHH', ident, 0x0100, 1, 0, 0, 0)
    for label in name.split('.'):
        packet += bytes([len(label)]) + label.encode('ascii')
    packet += b'\x00' + struct.pack('>HH', 1, 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        start = time.perf_counter()
        try:
            sock.sendto(packet, (server, 53))
            while True:
                data, _addr = sock.recvfrom(1500)
                if len(data) >= 4 and struct.unpack('>H', data[:2])[0] == ident:
                    if data[3] & 0x0F:          # Fehlercode in der Antwort
                        return None
                    return (time.perf_counter() - start) * 1000.0
        except OSError:
            return None


def router_dns_ip(host: str) -> str:
    """IPv4-Adresse des Routers aus der Adresse in den Einstellungen ("https://192.168.1.1:443" -> "192.168.1.1").
    Leer bei einem Namen, einer IPv6-Adresse (die DNS-Abfrage nutzt nur IPv4) oder einer ungueltigen Adresse."""
    import ipaddress
    from urllib.parse import urlsplit
    text = host.strip()
    try:
        name = urlsplit(text if '://' in text else f'https://{text}').hostname or ''
        return name if ipaddress.ip_address(name).version == 4 else ''
    except ValueError:
        return ''


def dns_check(servers: list[tuple[str, str]], names=DNS_NAMES, rounds: int = 2) -> list[tuple[str, str, float | None, int]]:
    """Median-Antwortzeit je Server, sortiert (schnellster zuerst). Liefert (Name, IP, ms, Fehler)."""
    result = []
    for label, server in servers:
        times, failed = [], 0
        for _round in range(rounds):
            for name in names:
                ms = dns_query(server, name)
                if ms is None:
                    failed += 1
                else:
                    times.append(ms)
        result.append((label, server, statistics.median(times) if times else None, failed))
    result.sort(key=lambda r: (r[2] is None, r[2] or 0.0))
    return result


# --- Art der WAN-Adresse: echte oeffentliche IP, CGNAT oder Router hinter einem Router ---------------
_CGNAT = ipaddress.ip_network('100.64.0.0/10')
# Nur die Heimnetz-Bereiche: ``is_private`` meint auch Beispieladressen (203.0.113.x im Demo-Modus)
_PRIVATE = tuple(ipaddress.ip_network(net) for net in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


def nat_kind(ip: str) -> str:
    """``cgnat`` (Adresse aus 100.64.0.0/10, der Anbieter teilt eine IPv4 mit anderen), ``double`` (private Adresse:
    vor der UDM haengt noch ein Router) oder ``''`` (oeffentlich, leer oder nicht lesbar)."""
    try:
        address = ipaddress.ip_address((ip or '').strip().split('/')[0])
    except ValueError:
        return ''
    if address.version != 4:
        return ''
    if address in _CGNAT:
        return 'cgnat'
    if any(address in net for net in _PRIVATE):
        return 'double'
    return ''


# --- Oeffentliche IP und neue Geraete --------------------------------------------------------------
class IpWatcher:
    def __init__(self) -> None:
        self.ips: dict[int, str] = {}

    def update(self, readings) -> list[tuple[int, str, str]]:
        """Liefert (WAN, alt, neu) fuer jede WAN-IP, die sich geaendert hat."""
        changes = []
        for reading in readings:
            ip = getattr(reading, 'ip', '') or ''
            if not ip:
                continue
            old = self.ips.get(reading.index)
            if old and old != ip:
                changes.append((reading.index, old, ip))
            self.ips[reading.index] = ip
        return changes


class DeviceWatcher:
    """Merkt sich bekannte Geraete (MAC). Beim ersten Lauf wird nur gelernt, nicht gemeldet."""

    def __init__(self, known: list[str] | None = None) -> None:
        self.known = {m.lower() for m in (known or []) if m}
        self.learning = not self.known

    def update(self, clients: list[dict]) -> list[dict]:
        fresh = []
        for client in clients:
            mac = (client.get('mac') or '').lower()
            if not mac or mac in self.known:
                continue
            self.known.add(mac)
            if not self.learning:
                fresh.append(client)
        self.learning = False
        return fresh


# --- Failover: wie lange war das Internet weg? -----------------------------------------------------
def sum_by_name(clients, amount) -> dict[str, float]:
    """Werte je angezeigtem Geraetenamen addieren. Zwei Geraete mit gleichem Namen (z. B. zweimal "iPhone")
    duerfen sich nicht gegenseitig ueberschreiben, sonst fehlt der Verbrauch des einen."""
    totals: dict[str, float] = defaultdict(float)
    for client in clients:
        totals[str(client.get('name') or client.get('mac') or '?')] += amount(client)
    return dict(totals)


def failover_gap(samples: list[tuple[float, float | None]], at: float, before: float = 180.0, after: float = 60.0) -> float | None:
    """Laengste Folge verlorener Pings rund um die Umschaltung, in Sekunden. None ohne Messwerte."""
    window = [(ts, rtt) for ts, rtt in samples if at - before <= ts <= at + after]
    if len(window) < 5:
        return None
    longest, start, last_ok = 0.0, None, None
    for ts, rtt in window:
        if rtt is None:
            if start is None:
                start = last_ok if last_ok is not None else ts
        else:
            if start is not None:
                longest = max(longest, ts - start)
                start = None
            last_ok = ts
    if start is not None:
        longest = max(longest, window[-1][0] - start)
    return longest


# --- Tageszeit-Profil (Heatmap) --------------------------------------------------------------------
def weekly_profile(rows: list[tuple[float, float | None]]) -> list[list[float | None]]:
    """7 x 24 Mittelwerte (Montag zuerst) aus (Zeitstempel, Wert)."""
    buckets: dict[tuple[int, int], list[float]] = defaultdict(list)
    for ts, value in rows:
        if value is None:
            continue
        moment = datetime.fromtimestamp(ts)
        buckets[(moment.weekday(), moment.hour)].append(value)
    return [[(sum(buckets[(d, h)]) / len(buckets[(d, h)])) if buckets.get((d, h)) else None for h in range(24)] for d in range(7)]


def worst_hours(profile: list[list[float | None]], count: int = 3) -> list[tuple[int, int, float]]:
    cells = [(d, h, v) for d, row in enumerate(profile) for h, v in enumerate(row) if v is not None]
    cells.sort(key=lambda c: c[2], reverse=True)
    return cells[:count]


AUTO_SPEEDTEST_PATIENCE = 2 * 3600   # so lange wartet ein geplanter Test auf eine freie Hauptleitung


def gateway_address(host: str) -> str:
    """Adresse der UDM aus der Router-Adresse (``https://192.168.1.1:443`` -> ``192.168.1.1``) fuer den
    Vergleichs-Ping. Leer, wenn keine Adresse eingetragen ist."""
    from urllib.parse import urlsplit
    text = (host or '').strip()
    if not text:
        return ''
    try:
        return urlsplit(text if '://' in text else 'https://' + text).hostname or ''
    except ValueError:
        return ''


def auto_speedtest_block(snapshot, busy: bool) -> str | None:
    """Warum ein geplanter Speedtest jetzt nicht starten soll: ``backup`` (die Ersatzleitung traegt den Verkehr),
    ``busy`` (fremder Verkehr) oder ``unknown`` (noch keine Werte). None = starten."""
    if snapshot is None or not snapshot.readings:
        return 'unknown'
    primary = min(r.index for r in snapshot.readings)
    if (snapshot.active_index or primary) != primary:
        return 'backup'
    return 'busy' if busy else None


def quality_minute_ok(samples: int, interval: float) -> bool:
    """Genug Pings fuer die Minutenwerte (Verlauf, Verlust-Alarm)? Mindestens die Haelfte dessen, was beim
    aktuellen Takt in 60 s moeglich ist, aber nie unter 6. Im Stromsparmodus (ein Ping alle 5 s) sind das 6 statt 30."""
    expected = 60.0 / max(0.5, float(interval or 1.0))
    return samples >= max(6, int(expected * 0.5))


def loss_alert_due(q: Quality, interval: float, threshold_pct: float) -> bool:
    """Paketverlust-Alarm faellig? Braucht genug Pings und mindestens zwei verlorene, damit bei wenigen Pings
    (Stromsparmodus) nicht ein einzelner verlorener schon 8 % ausmacht."""
    if not quality_minute_ok(q.samples, interval) or q.loss_pct < threshold_pct:
        return False
    return round(q.loss_pct * q.samples / 100) >= 2

