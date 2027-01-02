"""Sprachen. Quelltexte sind Deutsch; jede weitere Sprache ist eine JSON-Datei in ``wanmonitor/locales``.

Eine Sprachdatei bildet den deutschen Text auf die Uebersetzung ab und hat einen Eintrag ``_meta`` mit dem Namen der
Sprache und den Zahlzeichen. Fehlt eine Uebersetzung, erscheint der englische Text, sonst der deutsche. Eigene
Sprachdateien im Datenordner unter ``locales/`` werden ebenfalls geladen, so kann jeder eine Sprache beisteuern.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)

PACKAGE_DIR = Path(__file__).resolve().parent / 'locales'
GERMAN = {'name': 'Deutsch', 'decimal': ',', 'group': '.'}

_catalogs: dict[str, dict[str, str]] = {}
_meta: dict[str, dict[str, str]] = {'de': GERMAN}
_language = 'de'


def _folders() -> list[Path]:
    from .paths import data_dir   # derselbe Datenordner wie alles andere, auch im portablen Betrieb
    folders = [PACKAGE_DIR]
    try:
        folders.append(data_dir() / 'locales')
    except OSError as exc:
        log.warning('Datenordner nicht verfuegbar: %s', exc)
    return folders


def load(folders: list[Path] | None = None) -> None:
    """Liest alle Sprachdateien. Ungueltige Dateien und Eintraege werden uebersprungen."""
    for folder in folders or _folders():
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob('*.json')):
            code = path.stem.lower()
            if code == 'de' or not code.replace('-', '').isalpha() or len(code) > 5:
                continue
            try:
                raw = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError) as exc:
                log.warning('Sprachdatei %s nicht lesbar: %s', path, exc)
                continue
            if not isinstance(raw, dict):
                continue
            meta = raw.get('_meta') if isinstance(raw.get('_meta'), dict) else {}
            entries = {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, str) and not k.startswith('_')}
            _catalogs.setdefault(code, {}).update(entries)
            _meta[code] = {'name': str(meta.get('name') or code), 'decimal': str(meta.get('decimal') or '.')[:1],
                           'group': str(meta.get('group') if meta.get('group') is not None else ',')[:1]}


def languages() -> dict[str, str]:
    """Code -> Name, Deutsch und Englisch zuerst."""
    if not _catalogs:
        load()
    order = sorted(_meta, key=lambda c: (c not in ('de', 'en'), c != 'de', _meta[c]['name']))
    return {code: _meta[code]['name'] for code in order}


def set_language(language: str) -> None:
    global _language
    if not _catalogs:
        load()
    _language = language if language in _meta else 'de'


def language() -> str:
    return _language


def catalog(code: str) -> dict[str, str]:
    if not _catalogs:
        load()
    return _catalogs.get(code, {})


def _(text: str) -> str:
    if _language == 'de':
        return text
    found = _catalogs.get(_language, {}).get(text)
    if found is None and _language != 'en':
        found = _catalogs.get('en', {}).get(text)
    return text if found is None else found


# Fehlertexte aus unifi_core: der Kern bleibt ohne Oberflaeche und meldet auf Deutsch. Die App uebersetzt die
# bekannten Vorlagen beim Anzeigen; Platzhalter (Adresse, Pfad, Code) werden aus dem Text herausgelesen.
ERROR_TEMPLATES = (
    "Umleitung nach {target} abgelehnt.",
    "Keine Router-Adresse eingetragen.",
    "Antwort des Routers ist zu gross.",
    "API-Schlüssel abgelehnt. Bitte in UniFi unter Einstellungen › Control Plane › Integrationen prüfen.",
    "Anmeldung abgelehnt. Benutzername und Passwort pruefen (lokales Konto ohne 2FA).",
    "Zu viele Anmeldeversuche. UniFi OS sperrt kurzzeitig, bitte einige Minuten warten.",
    "Das Konto verlangt eine Zwei-Faktor-Anmeldung (2FA). Bitte ein lokales Konto ohne 2FA oder einen API-Schlüssel verwenden.",
    "HTTP {code} bei {path}",
    "Das Zertifikat von {host} ist nicht vertrauenswürdig. Für das selbst signierte "
    "UniFi-Zertifikat bitte die TLS-Prüfung „Zertifikat merken“ wählen.",
    "{host} spricht dort kein HTTPS. Vermutlich falscher Port: UniFi OS nutzt https:// auf Port 443 (UniFi Network Server: 8443).",
    "TLS-Verbindung zu {host} fehlgeschlagen ({detail}).",
    "{host} lehnt die Verbindung ab. Adresse und Port prüfen: UniFi OS nutzt Port 443, UniFi Network Server 8443.",
    "{host} nicht erreichbar ({detail})",
    "{host} antwortet nicht ({detail})",
    "Antwort von {path} war kein JSON",
    "Keine WAN-Werte in der Antwort der UDM gefunden.",
    "Keine Site über die Integration-API gefunden.",
    "Kein Gateway über die Integration-API gefunden.",
    'Regel "{name}" nicht gefunden. Bitte in UniFi unter Traffic-Regeln anlegen.',
    "Regel {rule} gibt es auf diesem Router nicht (mehr).",
    "Verlauf des Routers braucht die klassischen Endpunkte.",
    "Der API-Schlüssel darf den Verlauf des Routers nicht lesen.",
    "Speedtest braucht ein lokales Konto, der API-Schlüssel darf ihn nicht starten.",
    "Integration-API liefert keine Uplink-Werte.",
)
_error_patterns: list[tuple[str, re.Pattern[str]]] = []


def error_text(message: object) -> str:
    """Fehlermeldung des Kerns in der eingestellten Sprache. Unbekannte Texte bleiben, wie sie sind."""
    text = str(message)
    if _language == 'de':
        return text
    if not _error_patterns:
        for template in ERROR_TEMPLATES:
            parts = re.split(r'\{(\w+)\}', template)
            pattern = ''.join(re.escape(part) if i % 2 == 0 else f'(?P<{part}>.+?)' for i, part in enumerate(parts))
            _error_patterns.append((template, re.compile(pattern, re.DOTALL)))
    for template, pattern in _error_patterns:
        match = pattern.fullmatch(text)
        if match:
            return _(template).format(**match.groupdict())
    return text


def number(value: float, digits: int = 1) -> str:
    meta = _meta.get(_language, GERMAN)
    text = f'{value:,.{digits}f}'
    return text.replace(',', '\x00').replace('.', meta['decimal']).replace('\x00', meta['group'])
