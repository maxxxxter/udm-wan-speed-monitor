"""Ergebnis-Karte zum Teilen: ein PNG vom letzten Speedtest im Look des aktuellen Themes."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .. import APP_NAME, __version__
from ..i18n import _

WIDTH, HEIGHT = 1200, 630
FONT_FILES = {
    'regular': ('segoeui.ttf', 'bahnschrift.ttf', 'arial.ttf', 'DejaVuSans.ttf'),
    'bold': ('segoeuib.ttf', 'bahnschrift.ttf', 'arialbd.ttf', 'DejaVuSans-Bold.ttf'),
}
FONT_DIRS = (Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts', Path('/usr/share/fonts/truetype/dejavu'),
             Path('/usr/share/fonts/TTF'), Path('/usr/share/fonts'))


def _font(weight: str, size: int) -> ImageFont.ImageFont:
    for name in FONT_FILES[weight]:
        for folder in FONT_DIRS:
            path = folder / name
            if path.exists():
                return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size)


def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip('#')
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def render(test: dict, theme, wan_name: str, plan_down: float = 0.0) -> Image.Image:
    c = theme.color
    img = Image.new('RGB', (WIDTH, HEIGHT), _rgb(c('background')))
    draw = ImageDraw.Draw(img)
    # Karte mit Rand und, beim Metall-Finish, einem hellen Glanzstreifen
    draw.rounded_rectangle((40, 40, WIDTH - 40, HEIGHT - 40), radius=28, fill=_rgb(c('card')), outline=_rgb(c('border')), width=2)
    if getattr(theme, 'finish', 'flat') == 'metal':
        draw.line((70, 42, WIDTH - 70, 42), fill=_rgb(c('text')), width=1)
    draw.text((84, 78), _('Speedtest'), font=_font('bold', 34), fill=_rgb(c('text')))
    when = datetime.fromtimestamp(test['time']).strftime('%d.%m.%Y %H:%M')
    draw.text((84, 124), f'{wan_name} · {when}', font=_font('regular', 24), fill=_rgb(c('muted')))
    down = max(float(test['down']), float(test.get('line_down') or 0))
    up = max(float(test.get('up') or 0), float(test.get('line_up') or 0))
    big, unit = _font('bold', 116), _font('regular', 34)
    for x, arrow, value, color in ((84, '↓', down, c('down')), (640, '↑', up, c('up'))):
        draw.text((x, 196), f'{arrow} {value:.0f}', font=big, fill=_rgb(color))
        width = draw.textlength(f'{arrow} {value:.0f}', font=big)
        draw.text((x + width + 14, 262), 'Mbit/s', font=unit, fill=_rgb(c('muted')))
    facts = []
    if test.get('latency') is not None:
        facts.append(_('Ping {p} ms').format(p=f"{float(test['latency']):.0f}"))
    if test.get('grade'):
        facts.append(_('Bufferbloat {g}').format(g=test['grade']))
    if plan_down:
        facts.append(_('{p} % vom Tarif').format(p=f'{down / plan_down * 100:.0f}'))
    draw.text((84, 380), '   ·   '.join(facts), font=_font('regular', 32), fill=_rgb(c('text')))
    if test.get('line_down'):
        draw.text((84, 430), _('Ganze Leitung gemessen, Verkehr anderer Geräte eingerechnet'), font=_font('regular', 22),
                  fill=_rgb(c('muted')))
    # Fusszeile mit Akzentbalken
    draw.rounded_rectangle((84, 500, 84 + 120, 506), radius=3, fill=_rgb(c('accent')))
    draw.text((84, 520), f'{APP_NAME} {__version__}', font=_font('regular', 22), fill=_rgb(c('muted')))
    return img


def save(test: dict, theme, wan_name: str, target: Path, plan_down: float = 0.0) -> Path:
    render(test, theme, wan_name, plan_down).save(target, 'PNG', optimize=True)
    return target
