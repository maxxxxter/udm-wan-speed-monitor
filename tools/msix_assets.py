"""Kachel- und Store-Bilder fuer das MSIX-Paket aus dem App-Symbol erzeugen.

    python tools/msix_assets.py <zielordner>
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
# Name: (Breite, Hoehe, Anteil des Symbols an der kleineren Seite)
SIZES = {
    'StoreLogo.png': (50, 50, 1.0),
    'Square44x44Logo.png': (44, 44, 1.0),
    'Square44x44Logo.targetsize-44_altform-unplated.png': (44, 44, 1.0),
    'Square150x150Logo.png': (150, 150, 0.66),
    'Wide310x150Logo.png': (310, 150, 0.66),
}


def main(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    with Image.open(ROOT / 'udm-wan-speed-monitor-v2.ico') as ico:
        ico.size = max(ico.info.get('sizes') or {ico.size})
        icon = ico.convert('RGBA')
    for name, (width, height, share) in SIZES.items():
        side = round(min(width, height) * share)
        canvas = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        canvas.alpha_composite(icon.resize((side, side), Image.LANCZOS), ((width - side) // 2, (height - side) // 2))
        canvas.save(target / name, optimize=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
