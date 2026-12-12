"""Einstiegspunkt: ``python -m wanmonitor`` bzw. ``app.py`` oder die EXE."""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import sys

from . import APP_NAME, __version__, paths


def setup_logging() -> None:
    try:
        handler: logging.Handler = logging.handlers.RotatingFileHandler(paths.log_path(), maxBytes=512_000, backupCount=1,
                                                                        encoding='utf-8')
    except OSError as exc:   # Protokoll nicht schreibbar (z. B. gesperrt): App trotzdem starten
        handler = logging.StreamHandler()
        print(f'Protokolldatei nicht verfuegbar: {exc}', file=sys.stderr)
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    logger = logging.getLogger('wanmon')
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog='udm-wan-speed-monitor', description=APP_NAME)
    parser.add_argument('--minimized', action='store_true', help='minimiert im Infobereich starten')
    parser.add_argument('--demo', action='store_true', help='Beispieldaten ohne Router anzeigen')
    parser.add_argument('--version', action='version', version=__version__)
    args = parser.parse_args(argv)
    setup_logging()
    logging.getLogger('wanmon').info('Start %s %s', APP_NAME, __version__)

    from .winapi import enable_dpi_awareness, load_bundled_fonts
    enable_dpi_awareness()
    load_bundled_fonts()
    import tkinter as tk
    from .app import App
    root = tk.Tk()
    App(root, demo=args.demo, start_minimized=args.minimized)
    root.mainloop()


if __name__ == '__main__':
    main(sys.argv[1:])
