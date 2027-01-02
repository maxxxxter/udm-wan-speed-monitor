"""Verzeichnis der Module: welche Zusatzfunktionen es gibt, wie sie heissen und was sie voraussetzen.

Nur Beschreibung, ohne Tk und ohne eigene Einstellungen: Jede Funktion wird ueber ihren vorhandenen Schluessel in
``config.DEFAULTS`` geschaltet. Neue Module (z. B. mit eigenem Prozess) bekommen hier einen Eintrag und erscheinen damit
auf der Seite „Module“. Texte sind Schluessel der Uebersetzung; ``tests/test_i18n.py`` prueft sie in allen Sprachen.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Feature:
    key: str            # Schalter in config.DEFAULTS
    label: str
    page: str           # Einstellungsseite mit den Feinheiten
    hint: str = ''
    needs: str = ''     # Schalter einer anderen Funktion, ohne die diese nichts tut
    setup: str = ''     # Textfeld, das vor dem ersten Einsatz ausgefuellt sein muss
    setup_hint: str = ''


@dataclass(frozen=True)
class Module:
    key: str
    title: str
    text: str
    features: tuple[Feature, ...]


MODULES: tuple[Module, ...] = (
    Module('line', 'Leitung Plus', 'Qualität, Verlauf und Berichte für deine Internetleitung.', (
        Feature('quality_enabled', 'Qualität messen', 'quality'),
        Feature('call_light', 'Ampel „Videocall / Gaming“ anzeigen (optional)', 'quality', needs='quality_enabled',
                hint='Zeigt in der Karte, ob Ping, Jitter und Verlust gerade für Zoom, Teams oder Online-Spiele reichen.'),
        Feature('failover_measure', 'Dauer einer Umschaltung messen (optional)', 'alerts', needs='quality_enabled',
                hint='Wertet den Ping rund um die Umschaltung aus und meldet, wie lange das Internet weg war.'),
        Feature('history_enabled', 'Verlauf speichern', 'history'),
        Feature('router_backfill', 'Lücken aus dem Verlauf des Routers füllen', 'history', needs='history_enabled',
                hint='War der PC aus, holt die App die fehlende Zeit von der UDM: 24 Stunden in 5-Minuten-, 7 Tage in Stundenwerten.'),
        Feature('weekly_report', 'Wochenbericht', 'alerts', needs='history_enabled',
                hint='Einmal pro Woche als Benachrichtigung und HTML-Datei im Datenordner.'),
    )),
    Module('home', 'Heimnetz', 'Zeigt, welche Geräte in deinem Netz auffallen.', (
        Feature('top_clients', 'Liste der Geräte mit dem meisten Verkehr anzeigen', 'display'),
        Feature('plaintext_warn', 'Offenes Schloss zeigen, wenn ein Gerät viel unverschlüsselt überträgt', 'display'),
        Feature('notify_new_devices', 'Neues, unbekanntes Gerät im Netz (optional)', 'alerts',
                hint='Beim ersten Mal lernt die App alle vorhandenen Geräte. Danach meldet sie jedes neue.'),
    )),
    Module('export', 'Weitergabe', 'Für Home Assistant, Grafana und Co. Beides ist aus, bis du es einschaltest.', (
        Feature('prometheus_enabled', 'Werte unter /metrics bereitstellen', 'export'),
        Feature('mqtt_enabled', 'An MQTT-Broker senden', 'export', setup='mqtt_host',
                setup_hint='Trage noch die Adresse des Brokers ein.',
                hint='Home Assistant legt die Sensoren automatisch an (MQTT-Discovery).'),
    )),
)

FEATURES: dict[str, Feature] = {f.key: f for m in MODULES for f in m.features}


def linked_changes(key: str, on: bool, state: dict[str, bool]) -> dict[str, bool]:
    """Was beim Umschalten von ``key`` mitgeschaltet wird, damit nichts eingeschaltet ist, das nichts tut.

    Einschalten holt die Voraussetzung dazu, Ausschalten nimmt alles mit, was darauf aufbaut.
    """
    if on:
        need = FEATURES[key].needs
        return {need: True} if need and not state.get(need) else {}
    return {f.key: False for f in FEATURES.values() if f.needs == key and state.get(f.key)}


def texts() -> set[str]:
    """Alle uebersetzbaren Texte des Verzeichnisses."""
    found = {text for m in MODULES for text in (m.title, m.text)}
    found |= {text for f in FEATURES.values() for text in (f.label, f.hint, f.setup_hint) if text}
    return found
