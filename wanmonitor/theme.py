"""Theme-Engine: Farb-Token, Presets, Validierung, Import/Export als ``.udmtheme`` (JSON).

Jede Farbe der Oberflaeche kommt aus einem Theme. Importierte Dateien werden streng geprueft:
nur bekannte Schluessel, nur Hex-Farben, Zahlen in festen Grenzen. Alles andere wird verworfen.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

SCHEMA = 1
HEX = re.compile(r'^#[0-9a-fA-F]{6}$')
EXTENSION = '.udmtheme'

COLOR_TOKENS: list[tuple[str, str, str]] = [
    # (Schluessel, deutsche Bezeichnung, englische Bezeichnung)
    ('background', 'Hintergrund', 'Background'),
    ('title_bar', 'Titelleiste', 'Title bar'),
    ('card', 'Karten', 'Cards'),
    ('graph_bg', 'Graph-Fläche', 'Graph area'),
    ('grid', 'Raster', 'Grid'),
    ('border', 'Rahmen', 'Border'),
    ('text', 'Text', 'Text'),
    ('muted', 'Nebentext', 'Secondary text'),
    ('down', 'Download', 'Download'),
    ('up', 'Upload', 'Upload'),
    ('ping', 'Ping', 'Ping'),
    ('plan', 'Tarif-Linie', 'Plan line'),
    ('ok', 'Online', 'Online'),
    ('warning', 'Warnung', 'Warning'),
    ('error', 'Fehler', 'Error'),
    ('accent', 'Akzent', 'Accent'),
]
GRAPH_STYLES = ('area', 'line', 'bars')
FINISHES = ('flat', 'metal')
LAYOUTS = ('standard', 'compact', 'row', 'numbers')
FONTS = ('Segoe UI', 'Segoe UI Variable Display', 'Bahnschrift', 'Consolas', 'Cascadia Mono', 'Martian Mono', 'Arial', 'Verdana')


@dataclass
class Theme:
    name: str = 'UniFi'
    author: str = 'Marc Radler'
    dark: bool = True
    colors: dict[str, str] = field(default_factory=dict)
    font: str = 'Segoe UI'
    number_scale: float = 1.0
    graph_style: str = 'area'
    finish: str = 'flat'           # flat oder metal (Glanzkante, Lichtreflex auf Linien)
    line_width: float = 2.0
    grid_lines: int = 4
    show_axis: bool = True
    show_plan_line: bool = True
    show_ping: bool = True
    show_device_icons: bool = True   # Geraetesymbole in der Grossverbraucher-Liste
    show_heat_marks: bool = True     # Flamme und Blitz bei viel Verkehr
    rain: bool = False               # fallende Zeichen im Graph-Hintergrund (Theme Hacker)
    layout: str = 'standard'
    radius: int = 10
    opacity: float = 1.0
    builtin: bool = False

    def color(self, key: str) -> str:
        return self.colors.get(key) or PRESETS[DEFAULT_THEME]['colors'][key]

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop('builtin')
        return {'schema': SCHEMA, **data}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)


def _palette(background, title_bar, card, graph_bg, grid, border, text, muted, down, up, ping, plan,
             ok='#34d399', warning='#fbbf24', error='#f87171', accent=None) -> dict[str, str]:
    return {'background': background, 'title_bar': title_bar, 'card': card, 'graph_bg': graph_bg, 'grid': grid,
            'border': border, 'text': text, 'muted': muted, 'down': down, 'up': up, 'ping': ping, 'plan': plan,
            'ok': ok, 'warning': warning, 'error': error, 'accent': accent or down}


DEFAULT_THEME = 'UniFi'

PRESETS: dict[str, dict[str, Any]] = {
    'UniFi': {'dark': True, 'colors': _palette('#0b0f17', '#111826', '#151c28', '#0f1520', '#1f2a3a', '#243145',
                                                    '#e8eef7', '#7b8aa3', '#4797ff', '#7ad3ff', '#f5a524', '#c084fc'),
                   'radius': 12},
    'Silberpfeil': {'dark': True, 'colors': _palette('#14161a', '#24272d', '#1d2026', '#17191e', '#2c3038', '#6e7681',
                                                     '#f4f6f8', '#9aa3ae', '#e6eaef', '#8fb3d9', '#d4b26a', '#c3cad3',
                                                     ok='#8fd6b4', warning='#e2b85c', error='#ef7a72', accent='#cfd6de'),
                    'font': 'Bahnschrift', 'graph_style': 'line', 'line_width': 2.2, 'radius': 14, 'finish': 'metal',
                    'number_scale': 1.05},
    'Neon': {'dark': True, 'colors': _palette('#05070c', '#0b1118', '#0f1724', '#09111a', '#142537', '#1f2937',
                                              '#eff8ff', '#6d7f98', '#39ff14', '#00e5ff', '#ffd60a', '#ff4fd8')},
    'Graphit': {'dark': True, 'colors': _palette('#1b1b1d', '#141416', '#262629', '#202023', '#333338', '#3a3a3f',
                                                 '#f1f1f1', '#8c8c92', '#f2f2f2', '#9a9aa0', '#e4002b', '#e4002b',
                                                 accent='#e4002b'), 'graph_style': 'line', 'radius': 4},
    'Hell': {'dark': False, 'colors': _palette('#eef1f5', '#ffffff', '#ffffff', '#f6f8fb', '#dde3eb', '#d5dce6',
                                               '#10161f', '#5b6878', '#0a7d32', '#0067c5', '#b45309', '#9333ea',
                                               ok='#059669', warning='#b45309', error='#dc2626')},
    'Hoher Kontrast': {'dark': True, 'colors': _palette('#000000', '#000000', '#000000', '#000000', '#3a3a3a', '#ffffff',
                                                        '#ffffff', '#d0d0d0', '#ffff00', '#00ffff', '#ff8800', '#ffffff',
                                                        ok='#00ff00', warning='#ffff00', error='#ff3030'),
                       'graph_style': 'line', 'line_width': 3.0, 'radius': 0},
    'Terminal': {'dark': True, 'colors': _palette('#020a04', '#031007', '#061409', '#03100a', '#0d2a16', '#14401f',
                                                  '#b9ffc9', '#4f8a5e', '#33ff66', '#a6ff00', '#ffe066', '#33ff66'),
                 'font': 'Consolas', 'graph_style': 'bars', 'radius': 0},
    'Hacker': {'dark': True, 'colors': _palette('#000000', '#020702', '#030a04', '#010501', '#0a2a10', '#0f3d17',
                                                '#c8ffd4', '#3fa055', '#00ff41', '#7dffa0', '#e8ff3a', '#00ff41',
                                                ok='#00ff41', warning='#e8ff3a', error='#ff3b3b', accent='#00ff41'),
               'font': 'Consolas', 'graph_style': 'line', 'line_width': 2.0, 'radius': 2, 'rain': True},
    # Wie radler-labs.de: Tinte auf dunklem Blau, Haarlinien, eckig, Martian Mono (wird mitgeliefert)
    'Radler Labs': {'dark': True, 'colors': _palette('#080f18', '#0e1623', '#0e1623', '#080f18', '#232e3f', '#3a4c63',
                                                     '#eef2f7', '#8a9aae', '#3c88fd', '#65adff', '#c8d2de', '#3a4c63',
                                                     ok='#65adff', warning='#e5b552', error='#f2766b', accent='#3c88fd'),
                                           # online blau wie der Live-Punkt der Seite
                    'font': 'Martian Mono', 'graph_style': 'area', 'line_width': 2.0, 'radius': 0, 'author': 'Radler Labs'},
}


def builtin(name: str) -> Theme:
    preset = PRESETS[name]
    theme = Theme(name=name, author='Marc Radler', builtin=True)
    for key, value in preset.items():
        setattr(theme, key, dict(value) if isinstance(value, dict) else value)
    return theme


def _clamp(value: Any, low: float, high: float, default: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return max(low, min(high, float(value)))


def from_dict(data: Any, fallback: str = 'UniFi') -> Theme:
    """Erstellt ein Theme aus beliebigen Daten. Ungueltiges wird durch Werte des Fallback-Presets ersetzt."""
    if not isinstance(data, dict):
        raise ValueError('Theme muss ein JSON-Objekt sein.')
    base = builtin(fallback if fallback in PRESETS else DEFAULT_THEME)
    theme = Theme(name=base.name, author='', dark=base.dark, colors=dict(base.colors), font=base.font,
                  graph_style=base.graph_style, radius=base.radius, line_width=base.line_width)
    name = data.get('name')
    if isinstance(name, str) and name.strip():
        theme.name = re.sub(r'[\\/:*?"<>|]', '', name.strip())[:40] or 'Eigenes Theme'
    if isinstance(data.get('author'), str):
        theme.author = data['author'].strip()[:40]
    if isinstance(data.get('dark'), bool):
        theme.dark = data['dark']
    colors = data.get('colors')
    if isinstance(colors, dict):
        for key, _, _ in COLOR_TOKENS:
            value = colors.get(key)
            if isinstance(value, str) and HEX.fullmatch(value):
                theme.colors[key] = value.lower()
    if data.get('font') in FONTS:
        theme.font = data['font']
    theme.number_scale = _clamp(data.get('number_scale'), 0.6, 1.8, 1.0)
    if data.get('graph_style') in GRAPH_STYLES:
        theme.graph_style = data['graph_style']
    theme.finish = data['finish'] if data.get('finish') in FINISHES else 'flat'
    theme.line_width = _clamp(data.get('line_width'), 1.0, 6.0, theme.line_width)
    theme.grid_lines = int(_clamp(data.get('grid_lines'), 0, 10, 4))
    for flag in ('show_axis', 'show_plan_line', 'show_ping', 'show_device_icons', 'show_heat_marks', 'rain'):
        if isinstance(data.get(flag), bool):
            setattr(theme, flag, data[flag])
    if data.get('layout') in LAYOUTS:
        theme.layout = data['layout']
    theme.radius = int(_clamp(data.get('radius'), 0, 24, theme.radius))
    theme.opacity = _clamp(data.get('opacity'), 0.5, 1.0, 1.0)
    return theme


def from_json(text: str) -> Theme:
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ValueError('Kein gueltiges Theme-JSON.') from exc
    return from_dict(data)


# --- Farbrechnung -------------------------------------------------------------------------------

def rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def blend(fg: str, bg: str, alpha: float) -> str:
    """Mischt zwei Farben; Tk kennt keine Transparenz, Flaechen werden so vorab gemischt."""
    a, b = rgb(fg), rgb(bg)
    return '#{:02x}{:02x}{:02x}'.format(*tuple(round(x * alpha + y * (1 - alpha)) for x, y in zip(a, b, strict=True)))


def luminance(color: str) -> float:
    def channel(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(v) for v in rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def contrast_warnings(theme: Theme) -> list[str]:
    """Liefert Hinweise, wenn Texte oder Kurven auf ihrem Untergrund schlecht lesbar sind (WCAG)."""
    checks = [('text', 'card', 4.5), ('text', 'background', 4.5), ('muted', 'card', 3.0),
              ('down', 'graph_bg', 3.0), ('up', 'graph_bg', 3.0)]
    labels = {key: de for key, de, _ in COLOR_TOKENS}
    warnings = []
    for fg, bg, minimum in checks:
        ratio = contrast(theme.color(fg), theme.color(bg))
        if ratio < minimum:
            warnings.append(f'{labels[fg]} auf {labels[bg]}: Kontrast {ratio:.1f}:1, empfohlen mindestens {minimum:g}:1')
    return warnings


# --- Ablage -------------------------------------------------------------------------------------

class ThemeLibrary:
    """Eingebaute Presets plus eigene Themes im Datenordner (``themes/*.udmtheme``)."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.user: dict[str, Theme] = {}
        self.reload()

    def reload(self) -> None:
        self.user.clear()
        renamed: list[Theme] = []
        for file in sorted(self.folder.glob('*' + EXTENSION)):
            try:
                theme = from_json(file.read_text(encoding='utf-8-sig'))
            except (OSError, ValueError):
                continue
            if theme.name in PRESETS:
                # Eigenes Theme mit dem Namen eines (neuen) Presets: als "(eigen)" fuehren, aber eine schon
                # gespeicherte "(eigen)"-Fassung nicht mit dem alten Stand ueberschreiben
                theme.name += ' (eigen)'
                renamed.append(theme)
                continue
            self.user[theme.name] = theme
        for theme in renamed:
            self.user.setdefault(theme.name, theme)

    def names(self) -> list[str]:
        return list(PRESETS) + sorted(self.user)

    def get(self, name: str) -> Theme:
        if name in self.user:
            return self.user[name]
        return builtin(name if name in PRESETS else DEFAULT_THEME)

    def _file(self, name: str) -> Path:
        safe = re.sub(r'[^\w\- ]', '_', name).strip() or 'theme'
        return self.folder / (safe + EXTENSION)

    def save(self, theme: Theme) -> Theme:
        if theme.name in PRESETS:
            theme.name += ' (eigen)'
        theme.builtin = False
        # zwei Namen duerfen nicht in dieselbe Datei fallen ("A/B" und "A_B"), sonst ueberschreibt eins das andere
        # Der eigene Name darf seine Datei behalten (Bearbeiten); ein Ausweichname muss ganz frei sein.
        base, n = theme.name, 2
        while any(other != base and self._file(other) == self._file(theme.name) for other in self.user):
            theme.name = f'{base} ({n})'
            n += 1
            while theme.name in self.user or self._file(theme.name).exists():
                theme.name = f'{base} ({n})'
                n += 1
        self._file(theme.name).write_text(theme.to_json(), encoding='utf-8')
        self.user[theme.name] = theme
        return theme

    def delete(self, name: str) -> None:
        if name in self.user:
            try:
                self._file(name).unlink()
            except OSError:
                pass
            del self.user[name]

    def import_file(self, source: Path) -> Theme:
        return self.save(from_json(source.read_text(encoding='utf-8-sig')))

    @staticmethod
    def export_file(theme: Theme, target: Path) -> None:
        target.write_text(theme.to_json(), encoding='utf-8')
