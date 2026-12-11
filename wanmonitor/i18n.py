"""Sprache: Deutsch (Quelltexte) oder Englisch. Fehlt eine Uebersetzung, bleibt der deutsche Text stehen."""
from __future__ import annotations

from .i18n_en import EN

_language = 'de'


def set_language(language: str) -> None:
    global _language
    _language = language if language in ('de', 'en') else 'de'


def language() -> str:
    return _language


def _(text: str) -> str:
    if _language == 'en':
        return EN.get(text, text)
    return text


def number(value: float, digits: int = 1) -> str:
    text = f'{value:,.{digits}f}'
    if _language == 'de':
        text = text.replace(',', '\x00').replace('.', ',').replace('\x00', '.')
    return text
