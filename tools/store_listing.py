"""Store-Eintrag ausfüllen: Partner Center › Store-Einträge › „Exportieren“ liefert eine CSV-Vorlage mit einer
Zeile je Feld und einer Spalte je Sprache. Dieses Skript trägt die Texte aus docs/store/listing.json ein.

    python tools/store_listing.py <export.csv> <ausgefuellt.csv>
    python tools/store_listing.py <export.csv> <zielordner> <bilderordner>

Mit einer CSV als Ziel werden nur die Texte eingetragen (Bilder bleiben, wie sie sind). Mit einem Ordner als Ziel
entsteht dort ``listing.csv`` samt Kopie der Store-Bilder (store-01…png aus <bilderordner>, z. B. dist/store-bilder),
und die Zeilen DesktopScreenshot1… verweisen in jeder Sprache auf diese Bilder (Pfad mit Ordnername, wie Microsoft
es verlangt; weitere Bildzeilen bleiben unverändert – ein schon hochgeladenes Bild entfernt man nur im Partner Center). Den Ordner lädt man im Partner Center
über „Ordner importieren“ hoch. Unbekannte Zeilen und Sprachen ohne Text bleiben unverändert; was eingetragen wurde,
steht am Ende in der Ausgabe.
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXED = {'devstudio': 'Marc Radler', 'copyrightandtrademark': '© Marc Radler · Radler Labs · GPL-3.0',
         'copyrightandtrademarkinfo': '© Marc Radler · Radler Labs · GPL-3.0'}
# Sprachcode der Texte -> passende Spalten der Vorlage (Präfix, klein)
COLUMN_PREFIX = {'zh': ('zh-tw', 'zh-hant', 'zh-hk'), 'pt': ('pt-pt', 'pt-br', 'pt')}


def value_for(field: str, texts: dict) -> str | None:
    key = re.sub(r'[^a-z0-9]', '', field.lower())
    if key in FIXED:
        return FIXED[key]
    simple = {'title': 'title', 'description': 'description', 'shortdescription': 'short', 'releasenotes': 'whats_new',
              'whatsnew': 'whats_new'}
    if key in simple:
        return texts[simple[key]]
    match = re.fullmatch(r'(feature|features|searchterm|searchterms|keyword|keywords)(\d+)', key)
    if match:
        items = texts['features' if match.group(1).startswith('feature') else 'keywords']
        index = int(match.group(2)) - 1
        return items[index] if 0 <= index < len(items) else ''
    return None


def language_of(column: str, codes: list[str]) -> str | None:
    col = column.strip().lower()
    for code in codes:
        if any(col == p or col.startswith(p + '-') for p in COLUMN_PREFIX.get(code, (code,))):
            return code
    return None


MAX_SCREENSHOTS = 10   # Partner Center: bis zu 10 Desktop-Screenshots je Sprache


def screenshot_for(field: str, screenshots: list[str] | None) -> str | None:
    """Dateiname fuer DesktopScreenshotN; None, wenn die Zeile kein Desktop-Screenshot ist oder keine Bilder da sind."""
    if not screenshots:
        return None
    match = re.fullmatch(r'desktopscreenshot(\d+)', re.sub(r'[^a-z0-9]', '', field.lower()))
    if not match:
        return None
    index = int(match.group(1)) - 1
    return screenshots[index] if 0 <= index < len(screenshots) else None   # weitere Zeilen unverändert


def fill(rows: list[list[str]], listing: dict,
         screenshots: list[str] | None = None) -> tuple[list[list[str]], list[str]]:
    header = rows[0]
    codes = [c for c in listing if not c.startswith('_')]
    columns = {i: language_of(name, codes) for i, name in enumerate(header)}
    filled = []
    for row in rows[1:]:
        for i, code in columns.items():
            if code is None or i >= len(row):
                continue
            value = value_for(row[0], listing[code])
            if value is None:
                value = screenshot_for(row[0], screenshots)
            if value is not None:
                row[i] = value
                filled.append(f'{row[0]} [{header[i]}]')
    return rows, filled


def copy_screenshots(images: Path, folder: Path) -> list[str]:
    names = sorted(p.name for p in images.glob('store-*.png'))[:MAX_SCREENSHOTS]
    if not names:
        raise SystemExit(f'Keine Store-Bilder (store-*.png) in {images}')
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        shutil.copyfile(images / name, folder / name)
    # Microsoft verlangt den Pfad samt Name des importierten Ordners (z. B. store-import/store-01-unifi.png)
    return [f'{folder.name}/{name}' for name in names]


def main(source: Path, target: Path, images: Path | None = None) -> None:
    listing = json.loads((ROOT / 'docs' / 'store' / 'listing.json').read_text(encoding='utf-8'))
    with open(source, newline='', encoding='utf-8-sig') as handle:
        rows = list(csv.reader(handle))
    screenshots = None
    if target.suffix.lower() != '.csv':
        if images is None:
            raise SystemExit('Für einen Zielordner bitte den Bilderordner angeben (z. B. dist/store-bilder).')
        screenshots = copy_screenshots(images, target)
        target = target / 'listing.csv'
    rows, filled = fill(rows, listing, screenshots)
    with open(target, 'w', newline='', encoding='utf-8-sig') as handle:
        csv.writer(handle).writerows(rows)
    print(f'{len(filled)} Felder eingetragen:')
    for line in filled:
        print('  ' + line)


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
