"""Unverschluesselter Verkehr ins Internet, erkannt ueber die Verkehrserkennung (DPI) der UDM.

Die App sieht keine Inhalte, nur welche Anwendung die UDM pro Geraet erkannt hat und wie viele Bytes dabei
geflossen sind. Gewarnt wird, wenn ein Geraet in kurzer Zeit viel ueber Klartext-Protokolle (HTTP, FTP, Telnet,
POP3, IMAP, SMTP ohne TLS) uebertraegt. Signierte Update-Downloads (Windows Update, Steam, Apple) laufen oft ueber
HTTP, sind aber durch ihre Signatur geschuetzt und werden ausgenommen.

Die UDM liefert je Eintrag Kategorie und Anwendungs-Nummer (``cat``/``app``), neuere Versionen teils auch den
Namen. Erkannt wird zuerst ueber den Namen, sonst ueber ``PLAINTEXT_IDS``. Die Nummern sind an einer echten UDM
zu bestaetigen (siehe docs/guides/udm-test.md, Schritt Klartext).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

PLAINTEXT_NAMES = ('http', 'ftp', 'telnet', 'pop3', 'imap', 'smtp', 'tftp', 'rlogin', 'nntp')
# Wenn eines dieser Woerter im Namen steckt, ist es verschluesselt oder signiert und damit kein Fall fuer die Warnung
SAFE_HINTS = ('https', 'tls', 'ssl', 'quic', 'ftps', 'sftp', 'imaps', 'pop3s', 'smtps', 'update', 'steam',
              'windows', 'apple', 'playstation', 'xbox', 'nintendo', 'epic', 'battle.net', 'akamai', 'cdn')
# (Kategorie, Anwendung) -> Name. Vorlaeufig, an echter UDM bestaetigen.
PLAINTEXT_IDS: dict[tuple[int, int], str] = {}


def app_label(entry: dict[str, Any], names: dict[tuple[int, int], str] | None = None) -> str:
    for key in ('app_name', 'name', 'application'):
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    try:
        ident = (int(entry.get('cat', -1)), int(entry.get('app', -1)))
    except (TypeError, ValueError):
        return ''
    return (names or PLAINTEXT_IDS).get(ident, '')


def is_plaintext(label: str) -> bool:
    text = label.lower()
    if not text or any(hint in text for hint in SAFE_HINTS):
        return False
    words = set(re.split(r'[^a-z0-9]+', text))
    return any(name in words for name in PLAINTEXT_NAMES)


def plaintext_usage(payload: Any, names: dict[tuple[int, int], str] | None = None) -> dict[str, dict[str, float]]:
    """MAC -> {Protokoll: Bytes gesamt} aus der Antwort von ``stat/stadpi`` (Zaehler seit Verbindungsbeginn)."""
    items = payload.get('data', []) if isinstance(payload, dict) else payload
    result: dict[str, dict[str, float]] = {}
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not item.get('mac'):
            continue
        for entry in item.get('by_app') or []:
            if not isinstance(entry, dict):
                continue
            label = app_label(entry, names)
            if not is_plaintext(label):
                continue
            amount = float(entry.get('rx_bytes') or 0) + float(entry.get('tx_bytes') or 0)
            if amount > 0:
                key = label.upper() if len(label) <= 6 else label
                per = result.setdefault(str(item['mac']).lower(), {})
                per[key] = per.get(key, 0.0) + amount
    return result


def names_missing(payload: Any, names: dict[tuple[int, int], str] | None = None) -> bool:
    """True, wenn die UDM Verkehr meldet, aber fuer keinen Eintrag einen Namen liefert und die Nummern unbekannt sind.

    Dann kann die Warnung nichts erkennen; die App sagt das einmal, statt still zu bleiben."""
    items = payload.get('data', []) if isinstance(payload, dict) else payload
    seen = False
    for item in items if isinstance(items, list) else []:
        for entry in (item.get('by_app') or []) if isinstance(item, dict) else []:
            if not isinstance(entry, dict):
                continue
            seen = True
            if app_label(entry, names):
                return False
    return seen


@dataclass
class Finding:
    mac: str
    protocol: str
    amount: float      # Bytes im Beobachtungsfenster
    since: float


@dataclass
class PlaintextWatcher:
    """Merkt sich die Zaehler und meldet Geraete, die im Fenster mehr als ``threshold`` Bytes im Klartext hatten."""
    threshold: float = 100e6
    window: float = 600.0
    hold: float = 900.0                    # so lange bleibt das Schloss nach dem letzten Fund stehen
    samples: dict[str, list[tuple[float, float, dict[str, float]]]] = field(default_factory=dict)
    active: dict[str, Finding] = field(default_factory=dict)

    def update(self, usage: dict[str, dict[str, float]], now: float) -> list[Finding]:
        fresh: list[Finding] = []
        for mac, per in usage.items():
            total = sum(per.values())
            history = self.samples.setdefault(mac, [])
            if history and total < history[-1][1]:
                history.clear()            # Zaehler zurueckgesetzt (Geraet neu verbunden)
            history.append((now, total, dict(per)))
            while len(history) > 1 and now - history[0][0] > self.window:
                history.pop(0)
            first_time, first_total, first_per = history[0]
            delta = total - first_total
            if len(history) < 2 or delta < self.threshold:
                continue
            growth = {k: v - first_per.get(k, 0.0) for k, v in per.items()}
            protocol = max(growth, key=growth.get)
            finding = Finding(mac, protocol, delta, first_time)
            if mac not in self.active:
                fresh.append(finding)
            self.active[mac] = finding
            self.active[mac].since = now
        for mac in [m for m, f in self.active.items() if now - f.since > self.hold]:
            del self.active[mac]
        return fresh
