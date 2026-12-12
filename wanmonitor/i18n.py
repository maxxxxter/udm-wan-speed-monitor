"""Sprachen. Quelltexte sind Deutsch; jede weitere Sprache ist eine JSON-Datei in ``wanmonitor/locales``.

Eine Sprachdatei bildet den deutschen Text auf die Uebersetzung ab und hat einen Eintrag ``_meta`` mit dem Namen der
Sprache und den Zahlzeichen. Fehlt eine Uebersetzung, erscheint der englische Text, sonst der deutsche. Eigene
Sprachdateien im Datenordner unter ``locales/`` werden ebenfalls geladen, so kann jeder eine Sprache beisteuern.
"""
from __future__ import annotations

import json
import logging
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


def number(value: float, digits: int = 1) -> str:
    meta = _meta.get(_language, GERMAN)
    text = f'{value:,.{digits}f}'
    return text.replace(',', '\x00').replace('.', meta['decimal']).replace('\x00', meta['group'])
