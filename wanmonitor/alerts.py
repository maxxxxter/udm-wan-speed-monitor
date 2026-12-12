"""Benachrichtigungen und Schwellwert-Alarme, optional per Webhook (z. B. ntfy, Discord, Home Assistant)."""
from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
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
            if low_enabled:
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


def send_webhook(url: str, note: Notification, done=None) -> None:
    """Sendet im Hintergrund. ntfy-Adressen bekommen Klartext, alle anderen JSON (Discord-kompatibel).

    ``done(ok, detail)`` wird nach dem Senden aus dem Hintergrund-Thread aufgerufen (fuer den Test-Knopf).
    """
    if not url.lower().startswith(('http://', 'https://')):
        if done:
            done(False, 'URL muss mit http:// oder https:// beginnen')
        return

    def run() -> None:
        try:
            if 'ntfy' in url:
                headers = {'Title': note.title.encode('utf-8').decode('latin-1', 'replace'),
                           'Priority': 'high' if note.level == 'error' else 'default', 'Tags': 'globe_with_meridians'}
                data = note.message.encode('utf-8')
            else:
                headers = {'Content-Type': 'application/json'}
                data = json.dumps({'title': note.title, 'message': note.message, 'wan': note.wan, 'level': note.level,
                                   'content': f'**{note.title}**\n{note.message}', 'source': 'udm-wan-speed-monitor'}).encode('utf-8')
            req = request.Request(url, data=data, headers={'User-Agent': 'udm-wan-speed-monitor', **headers}, method='POST')  # noqa: S310
            with request.urlopen(req, timeout=8) as response:  # noqa: S310 (Schema oben auf http/https geprueft)
                response.read(2048)
                status = response.status
            if done:
                done(200 <= status < 300, f'HTTP {status}')
        except Exception as exc:
            log.warning('Webhook fehlgeschlagen: %s', exc)
            if done:
                done(False, str(exc)[:120])

    threading.Thread(target=run, name='webhook', daemon=True).start()
