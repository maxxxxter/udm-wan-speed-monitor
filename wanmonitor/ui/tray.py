"""Infobereich-Symbol mit Menue, Benachrichtigungen und wahlweise Live-Werten im Symbol."""
from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

from PIL import Image, ImageDraw, ImageFont

from .. import APP_NAME
from ..i18n import _
from .. import paths
from .widgets import format_short

if TYPE_CHECKING:
    from ..app import App

log = logging.getLogger('wanmon')


def _font(size: int):
    for name in ('segoeuib.ttf', 'arialbd.ttf', 'DejaVuSans-Bold.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


class Tray:
    def __init__(self, app: 'App') -> None:
        self.app = app
        self.icon = None
        self.available = False
        try:
            import pystray
            self.pystray = pystray
            self.available = True
        except Exception as exc:  # kein Desktop/Infobereich verfuegbar
            log.info('Infobereich nicht verfuegbar: %s', exc)

    def _logo(self) -> Image.Image:
        path = paths.icon_path()
        if path:
            try:
                return Image.open(path).convert('RGBA').resize((64, 64))
            except OSError:
                pass
        image = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.ellipse((4, 4, 60, 60), fill=self.app.theme.color('down'))
        return image

    def values_image(self, down: float | None, up: float | None) -> Image.Image:
        """Zwei Zeilen Live-Werte, pixelgenau fuer 32 px, mit Theme-Farben."""
        image = Image.new('RGBA', (32, 32), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        font = _font(13)
        draw.text((16, 8), format_short(down), font=font, fill=self.app.theme.color('down'), anchor='mm')
        draw.text((16, 24), format_short(up), font=font, fill=self.app.theme.color('up'), anchor='mm')
        return image

    def start(self) -> None:
        if not self.available or self.icon is not None:
            return
        p = self.pystray
        app = self.app
        later = lambda fn: (lambda *_: app.root.after(0, fn))  # noqa: E731  pystray ruft aus eigenem Thread
        menu = p.Menu(
            p.MenuItem(_('Fenster anzeigen'), later(app.restore), default=True),
            p.MenuItem(_('Mini-Fenster'), later(app.toggle_mini)),
            p.MenuItem(_('Desktop-Widget'), later(app.toggle_desktop_widget)),
            p.MenuItem(_('Statistik und Ausfälle …'), later(app.open_stats)),
            p.MenuItem(_('Speedtest starten'), later(app.start_speedtest)),
            p.MenuItem(_('Einstellungen …'), later(app.open_settings)),
            p.Menu.SEPARATOR,
            p.MenuItem(_('Beenden'), later(app.quit)),
        )
        self.icon = p.Icon('udm-wan-speed-monitor', self._logo(), APP_NAME, menu)
        threading.Thread(target=self._run, name='tray', daemon=True).start()

    def _run(self) -> None:
        try:
            self.icon.run()
        except Exception as exc:
            log.warning('Infobereich-Symbol beendet: %s', exc)

    def update(self, down: float | None, up: float | None, tooltip: str) -> None:
        if self.icon is None:
            return
        try:
            if self.app.config.get('tray_values', True) and down is not None:
                self.icon.icon = self.values_image(down, up)
            self.icon.title = tooltip[:120]
        except Exception:
            pass

    def notify(self, title: str, message: str) -> bool:
        """Windows-Benachrichtigung ueber das Tray-Symbol (erscheint als Toast in Windows 10/11)."""
        if self.icon is None:
            return False
        try:
            self.icon.notify(message, title)
            return True
        except Exception as exc:
            log.info('Benachrichtigung nicht moeglich: %s', exc)
            return False

    def stop(self) -> None:
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:
                pass
            self.icon = None
