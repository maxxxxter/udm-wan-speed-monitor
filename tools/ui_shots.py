"""Fenster der App im Demo-Modus aufnehmen, als Sichtpruefung vor einem Release (Workflow „Ansicht“).

    python tools/ui_shots.py <zielordner> [sprache]

Nur Beispieldaten in einem Wegwerf-Ordner, keine Verbindung zu einem Router. Aufgenommen wird der Bildschirmbereich des
jeweiligen Fensters, deshalb nicht auf einem Arbeitsplatz laufen lassen, an dem gerade jemand arbeitet.
"""
from __future__ import annotations

import sys
import time
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import ImageGrab  # noqa: E402


def settle(root: tk.Tk, seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.02)


def shoot(root: tk.Tk, window: tk.Misc, target: Path) -> None:
    window.deiconify()
    window.attributes('-topmost', True)
    window.lift()
    settle(root, 0.6)
    x, y = window.winfo_rootx(), window.winfo_rooty()
    ImageGrab.grab((x, y, x + window.winfo_width(), y + window.winfo_height())).save(target)
    print(target.name, window.winfo_width(), window.winfo_height())


def main(target: Path, language: str) -> None:
    from wanmonitor.__main__ import start_demo_sandbox
    start_demo_sandbox()
    from wanmonitor.app import App
    from wanmonitor.config import DEFAULTS
    from wanmonitor.ui.settings import PAGES
    from wanmonitor.winapi import enable_dpi_awareness, load_bundled_fonts
    enable_dpi_awareness()
    load_bundled_fonts()
    DEFAULTS['language'] = language   # die Demo nimmt immer die Standardwerte
    target.mkdir(parents=True, exist_ok=True)
    root = tk.Tk()
    app = App(root, demo=True)
    root.geometry('980x360+10+10')   # passt auf den 1024er Bildschirm der GitHub-Runner
    settle(root, 8)
    shoot(root, root, target / f'{language}-hauptfenster.png')
    for card, kind in zip(app.window.cards.values(), ('cgnat', 'double'), strict=False):
        card._show_nat(kind)   # Abzeichen zeigen, ohne auf die naechste Abfrage zu warten
    shoot(root, root, target / f'{language}-nat.png')
    app.open_settings()
    window = app.settings_window
    for size, pages in (('920x640', [key for key, _label in PAGES]), ('640x460', ['modules', 'history', 'plans', 'alerts', 'quality', 'system'])):
        window.geometry(f'{size}+20+20')
        for page in pages:
            window.show_page(page)
            shoot(root, window, target / f'{language}-{page}-{size}.png')
    window.destroy()
    app.open_stats()
    settle(root, 2)
    shoot(root, app.stats_window, target / f'{language}-statistik.png')
    app.exiting = True
    app.stop_monitoring()
    app.tray.stop()
    root.destroy()


if __name__ == '__main__':
    main(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else 'de')
