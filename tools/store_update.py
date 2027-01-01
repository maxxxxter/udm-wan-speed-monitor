"""Store-Update halbautomatisch vorbereiten, ohne Entra und ohne Firmenkonto.

    python -m pip install playwright
    python tools/store_update.py <store-paket.zip | paket.msix>
    python tools/store_update.py --weiter <…>      (einen schon offenen Entwurf weiter ausfüllen)

Öffnet das Partner Center in Microsoft Edge mit eigenem Profil (getrennt vom normalen Browser), legt ein Update an,
lädt das MSIX hoch und trägt die Neuigkeiten aus docs/store/listing.json in jeder Sprache ein.

Zwei Bestätigungen durch einen Menschen: Bevor das Skript irgendetwas ändert, zeigt es den Plan und verlangt die
Versionsnummer als Eingabe. „Submit for certification“ klickt immer der Mensch selbst im Browser; das Skript sendet nie
ab und liest kein Kennwort.

Die Anmeldung bleibt im Profilordner liegen. Wer diesen Ordner hat, kommt ins Partner Center: nicht kopieren, nicht
synchronisieren, zum Abmelden löschen. Baut Microsoft die Seiten um, bricht das Skript mit einer Meldung ab.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRODUCT_ID = '9NK6ZGQM899R'
IDENTITY = 'RadlerLabs.UDMWANSpeedMonitor'
PUBLISHER = 'CN=D39AA920-2C85-49D9-92B7-887BA180A82A'
DISPLAY_NAME = 'Marc Radler'
SITE = 'https://partner.microsoft.com'
NS = {'m': 'http://schemas.microsoft.com/appx/manifest/foundation/windows10'}
LOGIN_MS = 10 * 60_000
UPLOAD_MS = 10 * 60_000
PAGE_MS = 60_000


class StoreError(RuntimeError):
    """Abbruch mit verständlicher Meldung; der Entwurf bleibt, wie er ist."""


@dataclass(frozen=True)
class Package:
    name: str
    data: bytes
    version: str


def read_package(source: Path) -> Package:
    """MSIX direkt oder aus dem CI-Artefakt „store-paket“ lesen und Identität prüfen."""
    name, data = source.name, source.read_bytes()
    if source.suffix.lower() == '.zip':
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            found = [n for n in archive.namelist() if n.lower().endswith('.msix')]
            if len(found) != 1:
                raise StoreError(f'Im ZIP wird genau ein MSIX erwartet, gefunden: {len(found)}.')
            name, data = Path(found[0]).name, archive.read(found[0])
    with zipfile.ZipFile(io.BytesIO(data)) as msix:
        manifest = ET.fromstring(msix.read('AppxManifest.xml'))  # noqa: S314 – eigenes Build-Ergebnis
    identity = manifest.find('m:Identity', NS)
    display = manifest.findtext('m:Properties/m:PublisherDisplayName', '', NS)
    actual = (identity.get('Name'), identity.get('Publisher'), display) if identity is not None else None
    if actual != (IDENTITY, PUBLISHER, DISPLAY_NAME):
        raise StoreError(f'Das Paket gehört nicht zu diesem Store-Produkt: {actual}')
    return Package(name, data, identity.get('Version', ''))


def version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split('.'))


def language_key(code: str) -> str:
    """Sprachcode des Partner Centers (de-de, zh-hant) → Schlüssel in listing.json (de, zh)."""
    return code.strip().lower().split('-')[0]


def release_notes(listing: dict, codes: list[str]) -> dict[str, str]:
    missing = [c for c in codes if not listing.get(language_key(c), {}).get('whats_new', '').strip()]
    if missing:
        raise StoreError('In docs/store/listing.json fehlen Neuigkeiten für: ' + ', '.join(missing))
    return {c: listing[language_key(c)]['whats_new'].strip() for c in codes}


def check_state(text: str, resume: bool) -> None:
    """Status der Übersicht prüfen: nie in eine laufende Zertifizierung oder einen fremden Entwurf schreiben."""
    low = text.lower()
    if 'in certification' in low:
        raise StoreError('Es läuft schon eine Zertifizierung. Bitte abwarten.')
    draft = 'in draft' in low
    if draft and not resume:
        raise StoreError('Es gibt schon einen offenen Entwurf. Erst ansehen, dann mit --weiter fortsetzen.')
    if resume and not draft:
        raise StoreError('Kein offener Entwurf gefunden. Bitte ohne --weiter starten.')


class PartnerCenter:
    def __init__(self, page, site: str = SITE):
        self.page = page
        self.base = f'{site}/en-us/dashboard/products/{PRODUCT_ID}'

    def overview(self, timeout: int = PAGE_MS) -> str:
        self.page.goto(f'{self.base}/overview')
        # Die Statuszeile erscheint erst nach dem Laden; während der Anmeldung steht hier die Microsoft-Seite.
        ready = self.page.get_by_text(re.compile(r'^\s*(Start update|Submit for certification|Update in certification)\s*$')).first
        ready.wait_for(timeout=timeout)
        return self.page.locator('main').inner_text()

    def submission(self) -> str:
        link = self.page.locator('a[href*="/submissions/"][href*="/packages"]').first
        link.wait_for(timeout=PAGE_MS)
        match = re.search(r'/submissions/(\d+)/packages', link.get_attribute('href') or '')
        if not match:
            raise StoreError('Nummer des Entwurfs nicht gefunden.')
        return f'{self.base}/submissions/{match.group(1)}'

    def start_update(self) -> None:
        self.page.get_by_text('Start update', exact=True).first.click()

    def save(self) -> None:
        """Speichern führt zurück zur Übersicht; bleibt die Seite stehen, hat Microsoft etwas beanstandet."""
        self.page.get_by_role('button', name='Save', exact=True).first.click()
        self.page.wait_for_url(re.compile(r'/overview'), timeout=PAGE_MS)

    def upload(self, draft: str, package: Package) -> None:
        self.page.goto(f'{draft}/packages')
        self.page.locator('input[type=file]').first.wait_for(state='attached', timeout=PAGE_MS)
        shown = re.findall(r'\bv(\d+\.\d+\.\d+\.\d+)', self.page.locator('main').inner_text())
        if package.version in shown:
            print(f'  {package.version} ist schon im Entwurf.')
            return
        if any(version_tuple(v) > version_tuple(package.version) for v in shown):
            raise StoreError(f'Im Entwurf steht schon eine neuere Version als {package.version}.')
        self.page.locator('input[type=file]').first.set_input_files(
            {'name': package.name, 'mimeType': 'application/octet-stream', 'buffer': package.data})
        # Die Version steht erst da, wenn Microsoft das Paket angenommen hat. Ältere Pakete entfernt „Save“.
        self.page.get_by_text(re.compile(r'\bv' + re.escape(package.version))).first.wait_for(timeout=UPLOAD_MS)
        self.save()

    def languages(self, draft: str) -> dict[str, str]:
        self.page.goto(f'{draft}/managelanguages?producttype=app')
        links = self.page.locator('a[href*="languagecode="]')
        links.first.wait_for(timeout=PAGE_MS)
        found = {}
        for href in links.evaluate_all('els => els.map(e => e.href)'):
            match = re.search(r'languagecode=([\w-]+)', href)
            if match:
                found[match.group(1)] = href
        return found

    def write_note(self, url: str, text: str) -> bool:
        """Neuigkeiten einer Sprache setzen. False, wenn genau dieser Text schon dasteht."""
        self.page.goto(url)
        box = self.page.get_by_label("What's new in this version").first
        box.wait_for(timeout=PAGE_MS)
        if box.input_value().strip() == text:
            return False
        box.fill(text)
        self.save()
        return True


def confirm(package: Package, listing: dict, resume: bool, ask=input) -> None:
    """Plan zeigen; weiter geht es nur mit der genau eingetippten Version (Enter oder „ja“ reicht nicht)."""
    print(f'\nGeplant: {"vorhandenen Entwurf ausfüllen" if resume else "neuen Entwurf anlegen"}\n'
          f'  Paket:       {package.name}\n  Version:     {package.version}\n'
          f'  Neuigkeiten: {listing["de"]["whats_new"]}\n  Abschicken:  nein, das machst du danach selbst\n')
    if ask(f'Zum Bestätigen {package.version} eintippen, alles andere bricht ab: ').strip() != package.version:
        raise StoreError('Nicht bestätigt. Es wurde nichts geändert.')


def prepare(center: PartnerCenter, package: Package, listing: dict, resume: bool, ask=input) -> None:
    print('Partner Center öffnen. Falls nötig, bitte im Edge-Fenster selbst anmelden …')
    check_state(center.overview(LOGIN_MS), resume)
    confirm(package, listing, resume, ask)
    check_state(center.overview(), resume)   # während der Rückfrage kann jemand anderes etwas angelegt haben
    if not resume:
        center.start_update()
    draft = center.submission()
    print(f'Entwurf offen. Paket {package.version} hochladen …')
    center.upload(draft, package)
    urls = center.languages(draft)
    notes = release_notes(listing, list(urls))
    changed = 0
    for code, url in urls.items():
        written = center.write_note(url, notes[code])
        changed += written
        print(f'  {code}: ' + ('eingetragen' if written else 'unverändert'))
    if not changed and not resume:
        print('ACHTUNG: Die Neuigkeiten sind dieselben wie beim letzten Update. listing.json aktualisieren?')
    if package.name not in center.overview():
        raise StoreError('Das neue Paket fehlt in der Übersicht. Bitte den Entwurf von Hand prüfen.')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Store-Update vorbereiten (abgeschickt wird von Hand)')
    parser.add_argument('paket', type=Path, help='store-paket.zip aus GitHub Actions oder das MSIX')
    parser.add_argument('--weiter', action='store_true', help='vorhandenen Entwurf weiter ausfüllen')
    args = parser.parse_args(argv)
    try:
        package = read_package(args.paket)
        print(f'{package.name}: Version {package.version}, Herausgeber {DISPLAY_NAME}')
        listing = json.loads((ROOT / 'docs' / 'store' / 'listing.json').read_text(encoding='utf-8'))
        try:
            from playwright.sync_api import Error as BrowserError
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise StoreError('Playwright fehlt: python -m pip install playwright') from None
        profile = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'RadlerLabs' / 'store-browser'
        profile.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as play:
            context = play.chromium.launch_persistent_context(str(profile), channel='msedge', headless=False, no_viewport=True)
            page = context.pages[0] if context.pages else context.new_page()
            try:
                prepare(PartnerCenter(page), package, listing, args.weiter)
                print('\nFertig. Bitte den Entwurf ansehen und selbst auf „Submit for certification“ klicken.')
            except (StoreError, BrowserError) as error:
                print(f'\nABBRUCH: {error}\nEs wurde nichts abgeschickt. Ein Entwurf kann offen sein (weiter mit --weiter).',
                      file=sys.stderr)
                return 1
            finally:
                input('Enter schließt das Edge-Fenster. ')
                context.close()
    except (StoreError, OSError, KeyError, ET.ParseError, zipfile.BadZipFile) as error:
        print(f'ABBRUCH: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
