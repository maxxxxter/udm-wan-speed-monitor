"""README-Übersicht, README-Banner und Vorschaubild für geteilte Links aus den Werbebildern bauen.

    python tools/readme_images.py <ordner mit den Bildern aus tools/marketing_shots.py>

Schreibt assets/readme-modes.png, assets/readme-banner.png und assets/social-preview.png. Farben und Schrift wie
radler-labs.de (dunkles Blau, Haarlinien, Martian Mono).
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / 'wanmonitor' / 'fonts'
BG, GRID, LINE, PANEL = (8, 15, 24), (22, 32, 46), (58, 76, 99), (14, 22, 35)
TEXT, MUTED, ACCENT = (238, 242, 247), (138, 154, 174), (60, 136, 253)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / ('MartianMono-Bold.ttf' if bold else 'MartianMono-Regular.ttf')), size)


def canvas(width: int, height: int, step: int = 48) -> Image.Image:
    image = Image.new('RGB', (width, height), BG)
    draw = ImageDraw.Draw(image)
    for x in range(0, width, step):
        draw.line((x, 0, x, height), fill=GRID)
    for y in range(0, height, step):
        draw.line((0, y, width, y), fill=GRID)
    return image


def fit(shot: Image.Image, width: int) -> Image.Image:
    return shot.resize((width, round(shot.height * width / shot.width)), Image.LANCZOS)


def prompt(draw: ImageDraw.ImageDraw, xy: tuple[int, int], parts: list[tuple[str, tuple]], size: int) -> int:
    x, y = xy
    face = font(size)
    for text, color in parts:
        draw.text((x, y), text, font=face, fill=color)
        x += round(draw.textlength(text, font=face))
    return x


def panel(image: Image.Image, box: tuple[int, int, int], title: str, number: str, body: Image.Image,
          pad: int = 0) -> int:
    """Rahmen mit Kopfzeile „--layout …“ und Nummer, darunter das Bild. Gibt die Unterkante zurück."""
    x, y, width = box
    draw = ImageDraw.Draw(image)
    head = 50
    height = head + body.height + 2 * pad + 4
    draw.rectangle((x, y, x + width, y + height), fill=PANEL, outline=LINE, width=2)
    draw.line((x, y + head, x + width, y + head), fill=LINE, width=2)
    draw.text((x + 20, y + 12), title, font=font(22), fill=TEXT)
    draw.text((x + width - 20, y + 12), number, font=font(22), fill=MUTED, anchor='ra')
    image.paste(body, (x + (width - body.width) // 2, y + head + pad + 2))
    return y + height


def chips(draw: ImageDraw.ImageDraw, xy: tuple[int, int], labels: list[str], size: int) -> None:
    x, y = xy
    face = font(size)
    for number, label in enumerate(labels):
        width = round(draw.textlength(label, font=face)) + 2 * size
        box = (x, y, x + width, y + round(size * 2))
        draw.rectangle(box, fill=(16, 34, 64) if number == 0 else BG, outline=ACCENT if number == 0 else LINE, width=2)
        draw.text((x + size, y + size), label, font=face, fill=TEXT, anchor='lm')
        x += width + round(size * 0.7)


def modes(shots: Path) -> Image.Image:
    image = canvas(1920, 1400)
    draw = ImageDraw.Draw(image)
    prompt(draw, (72, 58), [('$ ', ACCENT), ('udm-wan-speed-monitor --layout mini|simple|standard|full', TEXT)], 24)
    left, right, width = 72, 982, 866
    # Ein großes Mini-Fenster (mini-gross.png) legt man bei Bedarf von Hand dazu, sonst das normale doppelt so groß
    big = shots / 'mini-gross.png'
    with Image.open(big if big.exists() else shots / 'mini.png') as source:
        mini = source.convert('RGB') if big.exists() else source.convert('RGB').resize(
            (source.width * 2, source.height * 2), Image.LANCZOS)
    body = Image.new('RGB', (width - 4, mini.height + 80), PANEL)
    body.paste(mini, ((body.width - mini.width) // 2, 40))
    bottom = panel(image, (left, 118, width), '--layout mini', '01', body)
    with Image.open(shots / 'unifi-schlicht.png') as shot:
        bottom = panel(image, (left, bottom + 42, width), '--layout simple', '02', fit(shot.convert('RGB'), width - 4))
    with Image.open(shots / 'unifi-standard.png') as shot:
        left_bottom = panel(image, (left, bottom + 42, width), '--layout standard', '03', fit(shot.convert('RGB'), width - 4))
    with Image.open(shots / 'unifi-voll-liste.png') as shot:
        right_bottom = panel(image, (right, 118, width), '--layout full', '04', fit(shot.convert('RGB'), width - 4))
    return image.crop((0, 0, 1920, max(left_bottom, right_bottom) + 72))


def window(shot: Image.Image, width: int) -> Image.Image:
    """App-Bild in einem schlichten Fensterrahmen mit Titelzeile wie auf radler-labs.de."""
    body = fit(shot.convert('RGB'), width - 4)
    frame = Image.new('RGB', (width, body.height + 48), PANEL)
    draw = ImageDraw.Draw(frame)
    draw.rectangle((0, 0, width - 1, frame.height - 1), outline=LINE, width=2)
    for number in range(3):
        draw.rectangle((16 + number * 22, 18, 28 + number * 22, 30), outline=MUTED, width=2)
    draw.text((96, 24), 'udm-wan-speed-monitor', font=font(18), fill=MUTED, anchor='lm')
    frame.paste(body, (2, 46))
    return frame


def banner(shots: Path) -> Image.Image:
    image = canvas(1920, 540)
    draw = ImageDraw.Draw(image)
    end = prompt(draw, (96, 84), [('~/radler-labs', ACCENT), (' $ ./udm-wan-speed-monitor --live', MUTED)], 26)
    draw.rectangle((end + 8, 86, end + 22, 112), fill=ACCENT)
    draw.multiline_text((96, 134), 'UDM WAN\nSpeed Monitor 2.0', font=font(72, bold=True), fill=TEXT, spacing=8)
    draw.text((96, 318), 'UniFi Dream Machine · WAN 1…n · ↓ ↑ ping · live', font=font(26), fill=TEXT)
    chips(draw, (96, 392), ['Windows', 'GPL-3.0', '11 languages', 'no cloud'], 22)
    with Image.open(shots / 'unifi-standard.png') as shot:
        frame = window(shot, 900)
    frame = frame.rotate(1.5, resample=Image.BICUBIC, expand=True, fillcolor=BG)
    image.paste(frame, (1100, 96))
    return image


def social(shots: Path) -> Image.Image:
    image = canvas(1280, 640)
    draw = ImageDraw.Draw(image)
    end = prompt(draw, (72, 72), [('~/radler-labs', ACCENT), (' $ ./udm-wan-speed-monitor', MUTED)], 20)
    draw.rectangle((end + 6, 73, end + 16, 95), fill=ACCENT)
    draw.multiline_text((72, 124), 'UDM WAN\nSpeed Monitor', font=font(58, bold=True), fill=TEXT, spacing=4)
    draw.multiline_text((72, 284), 'Download, Upload und Ping jeder Leitung deiner\nUniFi Dream Machine. Live, mit Ausfällen'
                        ' und\nehrlichen Speedtests.', font=font(19), fill=TEXT, spacing=10)
    chips(draw, (72, 410), ['Windows', 'GPL-3.0', '11 Sprachen', 'ohne Cloud'], 17)
    parts = [('Radler Labs', TEXT), (' · radler-labs.de · github.com/maxxxxter/udm-wan-speed-monitor', MUTED)]
    prompt(draw, (72, 564), parts, 16)
    with Image.open(shots / 'unifi-voll.png') as shot:
        app = fit(shot.convert('RGB'), 760)
    draw.rectangle((758, 118, 758 + app.width + 4, 118 + app.height + 4), outline=LINE, width=2)
    image.paste(app, (760, 120))
    return image


def main(shots: Path) -> None:
    modes(shots).save(ROOT / 'assets' / 'readme-modes.png', optimize=True)
    banner(shots).save(ROOT / 'assets' / 'readme-banner.png', optimize=True)
    social(shots).save(ROOT / 'assets' / 'social-preview.png', optimize=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
