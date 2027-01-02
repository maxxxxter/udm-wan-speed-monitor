"""Benachrichtigungen und Schwellwert-Alarme, optional per Webhook (z. B. ntfy, Discord, Home Assistant)."""
from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from urllib import error
from typing import Any
from urllib import request

from unifi_core import Snapshot

from .i18n import _
from .monitor import StateChange

log = logging.getLogger('wanmon')


@dataclass(slots=True)
class Notification:
    key: str          # fuer Abklingzeit, z. B. "low:1"
    title: str
    message: str
    wan: int
    level: str = 'warning'   # info, warning, error
    at: float = field(default_factory=time.time)   # Zeitpunkt des Ereignisses, fuer verspaetetes Nachsenden


class AlertEngine:
    def __init__(self, config: dict[str, Any], names: dict[int, str] | None = None) -> None:
        self.config = config
        self.names = names or {}
        self.since_low: dict[int, float] = {}
        self.since_latency: dict[int, float] = {}
        self.last_sent: dict[str, float] = {}
        self.last_seen: dict[int, float] = {}

    def name(self, wan: int) -> str:
        return self.names.get(wan) or f'WAN {wan}'

    def _cooldown_ok(self, key: str, now: float) -> bool:
        cooldown = float(self.config.get('alert_cooldown_minutes', 30)) * 60
        last = self.last_sent.get(key)
        if last is not None and now - last < cooldown:
            return False
        self.last_sent[key] = now
        return True

    def from_changes(self, changes: list[StateChange]) -> list[Notification]:
        result = []
        for change in changes:
            if change.quiet:
                continue
            name = self.name(change.wan)
            if change.kind == 'offline' and self.config.get('notify_offline', True):
                result.append(Notification(f'offline:{change.wan}', _('{name} ist offline').format(name=name),
                                           _('Die Leitung meldet keine Verbindung mehr.'), change.wan, 'error'))
            elif change.kind == 'recovered' and self.config.get('notify_recovered', True):
                result.append(Notification(f'recovered:{change.wan}', _('{name} ist wieder online').format(name=name),
                                           _('Die Verbindung steht wieder.'), change.wan, 'info'))
            elif change.kind == 'failover' and self.config.get('notify_failover', True):
                old, new = ([*change.detail.split('>'), '', ''])[:2]
                result.append(Notification('failover', _('Umschaltung auf {name}').format(name=name),
                                           _('Der Internetverkehr läuft jetzt über {new} statt {old}.').format(
                                               new=self.name(int(new or change.wan)), old=self.name(int(old or 0))),
                                           change.wan, 'warning'))
            elif change.kind == 'unreachable' and self.config.get('notify_offline', True):
                result.append(Notification('unreachable', _('UDM nicht erreichbar'),
                                           _('Die App bekommt keine Antwort mehr vom Router.'), 0, 'error'))
        return result

    def from_snapshot(self, snapshot: Snapshot) -> list[Notification]:
        now = snapshot.timestamp
        result = []
        low_enabled = self.config.get('alert_low_enabled')
        lat_enabled = self.config.get('alert_latency_enabled')
        gap = max(60.0, 5 * float(self.config.get('poll_seconds', 2.0)))
        for reading in snapshot.readings:
            wan = reading.index
            # Nach einer Messpause zaehlt die Pause nicht mit: Zeitmessung fuer Alarme neu beginnen
            last = self.last_seen.get(wan)
            self.last_seen[wan] = now
            if last is not None and now - last > gap:
                self.since_low.pop(wan, None)
                self.since_latency.pop(wan, None)
            # Nur die aktive Leitung (oder, falls unbekannt, jede online-Leitung) bewerten
            if reading.active is False or reading.online is False:
                self.since_low.pop(wan, None)
                self.since_latency.pop(wan, None)
                continue
            if low_enabled and not reading.rates_known:
                self.since_low.pop(wan, None)   # unbekannt ist nicht „niedrig“
            elif low_enabled:
                threshold = float(self.config.get('alert_low_mbps', 100)) * 1e6
                if reading.down_bps < threshold:
                    start = self.since_low.setdefault(wan, now)
                    if now - start >= float(self.config.get('alert_low_minutes', 5)) * 60 and self._cooldown_ok(f'low:{wan}', now):
                        result.append(Notification(f'low:{wan}', _('{name}: Download niedrig').format(name=self.name(wan)),
                                                   _('Seit {m} Minuten unter {v:g} Mbit/s.').format(
                                                       m=int(self.config.get('alert_low_minutes', 5)),
                                                       v=float(self.config.get('alert_low_mbps', 100))), wan))
                else:
                    self.since_low.pop(wan, None)
            if lat_enabled and reading.latency_ms is not None:
                if reading.latency_ms > float(self.config.get('alert_latency_ms', 80)):
                    start = self.since_latency.setdefault(wan, now)
                    if now - start >= float(self.config.get('alert_latency_minutes', 2)) * 60 and self._cooldown_ok(f'lat:{wan}', now):
                        result.append(Notification(f'lat:{wan}', _('{name}: Ping hoch').format(name=self.name(wan)),
                                                   _('Seit {m} Minuten über {v:g} ms (zuletzt {c:.0f} ms).').format(
                                                       m=int(self.config.get('alert_latency_minutes', 2)),
                                                       v=float(self.config.get('alert_latency_ms', 80)), c=reading.latency_ms), wan))
                else:
                    self.since_latency.pop(wan, None)
        return result


OUTBOX_LIMIT = 50              # so viele Nachrichten haelt die App hoechstens zurueck
OUTBOX_MAX_AGE = 24 * 3600     # aeltere verwirft sie


def _late_note(text: str, at: float, now: float) -> str:
    stamp = time.strftime('%H:%M' if time.localtime(at)[:3] == time.localtime(now)[:3] else '%d.%m. %H:%M', time.localtime(at))
    return text + '\n' + _('Verspätet zugestellt, ursprünglich um {t}.').format(t=stamp)


def post_webhook(url: str, note: Notification, late: bool = False) -> tuple[bool, str, bool]:
    """Sendet sofort (blockierend). Ergebnis: (geklappt, Detail, spaeter nochmal versuchen). Nachsenden lohnt bei
    Netzfehlern, Zeitueberschreitung, 429 und 5xx, nicht bei 4xx (Adresse falsch, Zugang entzogen)."""
    message = _late_note(note.message, note.at, time.time()) if late else note.message
    if 'ntfy' in url:
        headers = {'Title': note.title.encode('utf-8').decode('latin-1', 'replace'),
                   'Priority': 'high' if note.level == 'error' else 'default', 'Tags': 'globe_with_meridians'}
        data = message.encode('utf-8')
    else:
        headers = {'Content-Type': 'application/json'}
        data = json.dumps({'title': note.title, 'message': message, 'wan': note.wan, 'level': note.level,
                           'content': f'**{note.title}**\n{message}', 'source': 'udm-wan-speed-monitor',
                           'time': time.strftime('%Y-%m-%dT%H:%M:%S%z', time.localtime(note.at)), 'delayed': late}).encode('utf-8')
    req = request.Request(url, data=data, headers={'User-Agent': 'udm-wan-speed-monitor', **headers}, method='POST')  # noqa: S310
    try:
        with request.urlopen(req, timeout=8) as response:  # noqa: S310 (Schema vorher auf http/https geprueft)
            response.read(2048)
            status = response.status
    except error.HTTPError as exc:
        return False, f'HTTP {exc.code}', exc.code == 429 or exc.code >= 500
    except (error.URLError, OSError, ValueError) as exc:   # kein Netz, DNS, Zeitueberschreitung
        return False, str(exc)[:120], not isinstance(exc, ValueError)
    return 200 <= status < 300, f'HTTP {status}', status >= 500


class Outbox:
    """Webhook-Nachrichten, die nicht rausgingen, weil das Internet weg war. Genau beim Ausfall der einzigen
    Leitung erreicht die Meldung „offline“ sonst nie ntfy oder Discord. Sie wird nachgesendet, sobald wieder eine
    Nachricht durchkommt oder der Minuten-Takt es erneut versucht, mit Originalzeit und dem Hinweis „verspätet“."""

    def __init__(self, limit: int = OUTBOX_LIMIT, max_age: float = OUTBOX_MAX_AGE, post=None) -> None:
        self.limit = limit
        self.max_age = max_age
        self._post = post or post_webhook
        self._items: list[tuple[str, Notification]] = []
        self._lock = threading.Lock()
        self._sending = threading.Lock()   # nur ein Nachsenden zur Zeit, Reihenfolge bleibt

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def add(self, url: str, note: Notification) -> None:
        with self._lock:
            self._items.append((url, note))
            del self._items[:-self.limit]

    def flush(self, url: str, now: float | None = None) -> int:
        """Nachsenden an ``url`` (die aktuelle Adresse). Nachrichten an eine alte Adresse oder zu alte verfallen.
        Bricht beim ersten Fehlschlag ab, damit die Reihenfolge stimmt. Gibt die Anzahl gesendeter zurueck."""
        if not self._sending.acquire(blocking=False):
            return 0
        sent = 0
        try:
            while True:
                now_ = now or time.time()
                with self._lock:
                    self._items = [(u, n) for u, n in self._items if u == url and now_ - n.at <= self.max_age]
                    if not self._items:
                        return sent
                    target, note = self._items[0]
                ok, detail, retry = self._post(target, note, late=True)
                with self._lock:
                    if ok or not retry:
                        if self._items and self._items[0][1] is note:
                            self._items.pop(0)
                        if not ok:
                            log.warning('Verspäteter Webhook verworfen: %s', detail)
                    else:
                        return sent
                sent += ok
        finally:
            self._sending.release()


OUTBOX = Outbox()


def send_webhook(url: str, note: Notification, done=None, keep: bool | None = None) -> None:
    """Sendet im Hintergrund. ntfy-Adressen bekommen Klartext, alle anderen JSON (Discord-kompatibel).

    ``done(ok, detail)`` wird nach dem Senden aus dem Hintergrund-Thread aufgerufen (fuer den Test-Knopf).
    ``keep``: bei Netzfehler in ``OUTBOX`` aufheben und spaeter nachsenden. Standard: ja, ausser beim Test-Knopf.
    Klappt das Senden, gehen danach auch aufgehobene Nachrichten raus.
    """
    if not url.lower().startswith(('http://', 'https://')):
        if done:
            done(False, 'URL muss mit http:// oder https:// beginnen')
        return
    keep = done is None if keep is None else keep

    def run() -> None:
        try:
            ok, detail, retry = post_webhook(url, note)
            if ok:
                OUTBOX.flush(url)
            else:
                log.warning('Webhook fehlgeschlagen: %s', detail)
                if retry and keep:
                    OUTBOX.add(url, note)
            if done:
                done(ok, detail)
        except Exception as exc:
            log.warning('Webhook fehlgeschlagen: %s', exc)
            if done:
                done(False, str(exc)[:120])

    threading.Thread(target=run, name='webhook', daemon=True).start()


def flush_webhooks(url: str) -> None:
    """Fuer den Minuten-Takt: aufgehobene Nachrichten im Hintergrund erneut versuchen."""
    if url and len(OUTBOX):
        threading.Thread(target=OUTBOX.flush, args=(url,), name='webhook-outbox', daemon=True).start()
