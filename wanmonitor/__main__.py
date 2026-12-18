"""Einstiegspunkt: ``python -m wanmonitor`` bzw. ``app.py`` oder die EXE."""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import sys

from . import APP_NAME, __version__, paths


def setup_logging() -> None:
    if os.environ.get('WANMON_DEMO'):   # Demo: kein Protokoll auf der Platte
        logging.getLogger('wanmon').addHandler(logging.NullHandler())
        return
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


def start_demo_sandbox() -> None:
    """Demo-Modus: eigener, leerer Datenordner, der beim Beenden verschwindet. So sieht die Demo nie echte
    Einstellungen, Verlauf, Themes oder Protokolle und schreibt auch keine."""
    import atexit
    import shutil
    import tempfile
    folder = tempfile.mkdtemp(prefix='udm-wan-demo-')
    os.environ['WANMON_DATA_DIR'] = folder
    os.environ['WANMON_DEMO'] = '1'
    atexit.register(lambda: shutil.rmtree(folder, ignore_errors=True))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog='udm-wan-speed-monitor', description=APP_NAME)
    parser.add_argument('--minimized', action='store_true', help='minimiert im Infobereich starten')
    parser.add_argument('--demo', action='store_true', help='Beispieldaten ohne Router anzeigen')
    parser.add_argument('--version', action='version', version=__version__)
    args = parser.parse_args(argv)
    if args.demo:
        start_demo_sandbox()
    from .winapi import enable_dpi_awareness, load_bundled_fonts, show_already_running, single_instance
    if not single_instance(paths.data_dir()):
        show_already_running(APP_NAME)
        return
    setup_logging()
    logging.getLogger('wanmon').info('Start %s %s%s', APP_NAME, __version__, ' (Demo)' if args.demo else '')

    enable_dpi_awareness()
    load_bundled_fonts()
    import tkinter as tk
    from .app import App
    root = tk.Tk()
    App(root, demo=args.demo, start_minimized=args.minimized)
    root.mainloop()


if __name__ == '__main__':
    main(sys.argv[1:])
