"""Store-Bilder (1920 × 1080) aus den Screenshots in assets/ erzeugen: App mittig auf dem dunklen Blau von
radler-labs.de, mit weichem Schatten, ohne Text (gilt so für alle Sprachen).

    python tools/store_screenshots.py <zielordner>
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
SIZE = (1920, 1080)
# assets/store/: Aufnahmen im Demo-Modus (2.0.11, tools/marketing_shots.py, nur Beispieldaten);
# dazu die Heatmap aus assets/ (Demo-Daten, ohne Versionsangabe)
SHOTS = ['store/unifi.png', 'store/widget.png', 'store/radler-labs.png', 'screenshot-2.0-heatmap.png',
         'store/theme-editor.png', 'store/silberpfeil.png', 'store/hell.png']


def background() -> Image.Image:
    image = Image.new('RGB', SIZE, (8, 15, 24))
    glow = Image.new('L', SIZE, 0)
    ImageDraw.Draw(glow).ellipse((360, -420, 1560, 620), fill=60)
    tint = Image.new('RGB', SIZE, (60, 136, 253))
    return Image.composite(tint, image, glow.filter(ImageFilter.GaussianBlur(220)))


def compose(shot: Image.Image) -> Image.Image:
    canvas = background()
    scale = min(1760 / shot.width, 920 / shot.height, 1.5)
    shot = shot.convert('RGB').resize((round(shot.width * scale), round(shot.height * scale)), Image.LANCZOS)
    x, y = (SIZE[0] - shot.width) // 2, (SIZE[1] - shot.height) // 2
    shadow = Image.new('L', SIZE, 0)
    ImageDraw.Draw(shadow).rectangle((x + 8, y + 24, x + shot.width + 8, y + shot.height + 24), fill=150)
    canvas = Image.composite(Image.new('RGB', SIZE, (0, 0, 0)), canvas, shadow.filter(ImageFilter.GaussianBlur(28)))
    canvas.paste(shot, (x, y))
    return canvas


def main(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for number, name in enumerate(SHOTS, 1):
        with Image.open(ROOT / 'assets' / name) as shot:
            compose(shot).save(target / f'store-{number:02d}-{Path(name).stem.replace("screenshot-2.0-", "")}.png', optimize=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
