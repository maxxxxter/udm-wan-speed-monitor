"""Bilder für README, Store und radler-labs.de im Demo-Modus aufnehmen (Workflow „Ansicht“, Eingabe werbung).

    python tools/marketing_shots.py <zielordner>

Nur Beispieldaten in einem Wegwerf-Ordner, keine Verbindung zu einem Router. Wie tools/ui_shots.py wird der
Bildschirmbereich der Fenster aufgenommen, also nicht auf einem Arbeitsplatz laufen lassen, an dem jemand arbeitet.
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))

from ui_shots import settle, shoot  # noqa: E402

# Name der Datei, Theme, Layout, Großverbraucher an
WINDOWS = [
    ('unifi-voll', 'UniFi', 'standard', True),
    ('unifi-standard', 'UniFi', 'standard', False),
    ('unifi-schlicht', 'UniFi', 'numbers', False),
    ('radler-labs', 'Radler Labs', 'standard', True),
    ('silberpfeil', 'Silberpfeil', 'standard', True),
    ('hell', 'Hell', 'standard', True),
    ('hacker', 'Hacker', 'standard', True),
]


def main(target: Path) -> None:
    import tkinter as tk

    from wanmonitor.__main__ import start_demo_sandbox
    start_demo_sandbox()
    from wanmonitor.app import App
    from wanmonitor.config import DEFAULTS
    from wanmonitor.winapi import enable_dpi_awareness, load_bundled_fonts
    enable_dpi_awareness()
    load_bundled_fonts()
    DEFAULTS['language'] = 'de'
    target.mkdir(parents=True, exist_ok=True)
    root = tk.Tk()
    app = App(root, demo=True)
    width = 1180 if root.winfo_screenwidth() >= 1240 else 980
    settle(root, 240)   # Verlauf füllen, damit die Graphen nicht leer sind
    for name, theme_name, layout, top in WINDOWS:
        theme = copy.deepcopy(app.themes.get(theme_name))
        theme.layout = layout
        app.apply_theme(theme)
        if bool(app.config['top_clients']) != top:
            app.toggle_top_clients()
        height = {'numbers': 172, 'standard': 676 if top else 440}[layout]
        root.geometry(f'{width}x{height}+10+10')
        settle(root, 3)
        if top and app.clients:
            app._on_clients(app.clients)   # Liste nach dem Neuaufbau sofort zeigen, nicht erst bei der nächsten Abfrage
            settle(root, 1)
        shoot(root, root, target / f'{name}.png')
    # Volle Ansicht mit aufgeklappter Liste für die Übersicht im README
    app.apply_theme(app.themes.get('UniFi'))
    app.config['top_expanded'] = True
    app.toggle_top_clients()
    app.toggle_top_clients()
    root.geometry(f'{width}x{676 + 3 * 38}+10+10')
    settle(root, 3)
    if app.clients:
        app._on_clients(app.clients)
        settle(root, 1)
    shoot(root, root, target / 'unifi-voll-liste.png')
    app.toggle_mini()
    settle(root, 3)
    shoot(root, app.mini, target / 'mini.png')
    app.toggle_mini()
    app.config['mini_width'], app.config['mini_height'] = 560, 196   # groß für die README-Übersicht
    app.toggle_mini()
    settle(root, 8)   # das große Fenster braucht länger, bis Schrift und Graph fertig skaliert sind
    shoot(root, app.mini, target / 'mini-gross.png')
    app.exiting = True
    app.stop_monitoring()
    app.tray.stop()
    root.destroy()


if __name__ == '__main__':
    main(Path(sys.argv[1]))
