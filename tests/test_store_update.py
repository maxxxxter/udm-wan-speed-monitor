"""Halbautomatisches Store-Update: Paketprüfung, Schutzregeln und Ablauf gegen ein nachgebautes Partner Center."""
import importlib.util
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('store_update', ROOT / 'tools' / 'store_update.py')
su = importlib.util.module_from_spec(spec)
sys.modules['store_update'] = su
spec.loader.exec_module(su)

LISTING = json.loads((ROOT / 'docs' / 'store' / 'listing.json').read_text(encoding='utf-8'))
CODES = ['zh-hant', 'nl', 'en', 'fr', 'de-de', 'it', 'ja', 'ko', 'pl', 'pt', 'es']


def msix(version='9.9.9.0', name=su.IDENTITY, publisher=su.PUBLISHER, display=su.DISPLAY_NAME) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('AppxManifest.xml', f'''<Package xmlns="{su.NS['m']}"><Identity Name="{name}" Publisher="{publisher}"
            Version="{version}"/><Properties><PublisherDisplayName>{display}</PublisherDisplayName></Properties></Package>''')
    return buffer.getvalue()


def test_reads_msix_and_ci_zip(tmp_path):
    plain = tmp_path / 'App.msix'
    plain.write_bytes(msix())
    assert su.read_package(plain).version == '9.9.9.0'
    bundle = tmp_path / 'store-paket.zip'
    with zipfile.ZipFile(bundle, 'w') as archive:
        archive.writestr('App.msix', msix())
        archive.writestr('store-bilder/store-01.png', b'x')
    assert su.read_package(bundle) == su.read_package(plain)


@pytest.mark.parametrize('wrong', [{'name': 'Andere.App'}, {'publisher': 'CN=x'}, {'display': 'Radler Labs'}])
def test_rejects_foreign_package(tmp_path, wrong):
    path = tmp_path / 'App.msix'
    path.write_bytes(msix(**wrong))
    with pytest.raises(su.StoreError):
        su.read_package(path)


def test_notes_for_every_store_language():
    notes = su.release_notes(LISTING, CODES)
    assert len(notes) == 11 and notes['de-de'] == LISTING['de']['whats_new']
    with pytest.raises(su.StoreError, match='sv'):
        su.release_notes(LISTING, ['de-de', 'sv'])


@pytest.mark.parametrize(('text', 'resume', 'ok'), [
    ('In Microsoft Store\nStart update', False, True),
    ('Update in draft', False, False),
    ('Update in draft', True, True),
    ('Start update', True, False),
    ('Update in certification', False, False),
    ('Update in certification', True, False),
])
def test_state_guard(text, resume, ok):
    if ok:
        su.check_state(text, resume)
    else:
        with pytest.raises(su.StoreError):
            su.check_state(text, resume)


class FakeStore:
    """Kleines Partner Center: merkt sich Entwurf, Paket und Texte; ein Klick auf „Submit“ würde auffallen."""

    def __init__(self, state='live'):
        self.state, self.package, self.notes, self.submitted = state, 'App-2.0.10.msix v2.0.10.0', dict.fromkeys(CODES, 'alt'), False

    def html(self, url):
        from urllib.parse import parse_qs, urlparse
        parts, root = urlparse(url), f'/en-us/dashboard/products/{su.PRODUCT_ID}'
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        path = parts.path.removeprefix(root)
        if path == '/do':
            if query['a'] == 'start':
                self.state = 'draft'
            elif query['a'] == 'package':
                self.package = query['v']
            elif query['a'] == 'note':
                self.notes[query['c']] = query['v']
            elif query['a'] == 'submit':
                self.submitted = True
            path = '/overview'
        go = f"const go=q=>location.href='{root}/do?'+new URLSearchParams(q);"
        draft = f'{root}/submissions/42'
        if path == '/overview' and self.state == 'certification':
            body = '<div>Update in certification</div>'
        elif path == '/overview' and self.state == 'live':
            body = '''<div>In Microsoft Store</div><div type=button onclick="go({a:'start'})">Start update</div>'''
        elif path == '/overview':
            body = f'''<div>Update in draft</div><div onclick="go({{a:'submit'}})">Submit for certification</div>
                <a href="{draft}/packages">Packages</a> {self.package}'''
        elif path.endswith('/packages'):
            body = f'''<input type=file hidden onchange="n=this.files[0].name;setTimeout(()=>p.textContent=n+' v9.9.9.0, X64',50)">
                <div id=p>{self.package}, X64</div><button onclick="go({{a:'package',v:n+' v9.9.9.0'}})">Save</button>'''
        elif path.endswith('/managelanguages'):
            body = ''.join(f'<a href="{draft}/listings?languageid=1&amp;languagecode={c}">{c}</a> ' for c in CODES)
        else:
            code = query['languagecode']
            body = f'''<label for=w>What's new in this version</label><textarea id=w>{self.notes[code]}</textarea>
                <button onclick="go({{a:'note',c:'{code}',v:w.value}})">Save</button>'''
        # wie im Original: Übersicht trägt /overview in der Adresse
        fix = f"history.replaceState(0,'','{root}/overview');" if '/do' in parts.path else ''
        return f'<!doctype html><meta charset=utf-8><script>let n;{go}{fix}</script><main>{body}</main>'


@pytest.fixture
def browser_page():
    api = pytest.importorskip('playwright.sync_api')
    with api.sync_playwright() as play:
        try:
            browser = play.chromium.launch()
        except api.Error as error:
            pytest.skip(f'kein Browser: {error}')
        page = browser.new_page()
        page.set_default_timeout(5000)
        yield page
        browser.close()


def run(page, store, resume=False, answer='9.9.9.0'):
    page.route('**/*', lambda route: route.fulfill(content_type='text/html', body=store.html(route.request.url)))
    package = su.Package('App-9.9.9.msix', msix(), '9.9.9.0')
    su.prepare(su.PartnerCenter(page, 'https://store.test'), package, LISTING, resume, ask=lambda _: answer)


def test_fills_draft_but_never_submits(browser_page):
    store = FakeStore()
    run(browser_page, store)
    assert store.state == 'draft' and store.package == 'App-9.9.9.msix v9.9.9.0'
    assert store.notes == su.release_notes(LISTING, CODES)
    assert store.submitted is False
    run(browser_page, store, resume=True)   # zweiter Lauf ändert nichts mehr
    assert store.submitted is False


@pytest.mark.parametrize('state', ['draft', 'certification'])
def test_leaves_open_submission_alone(browser_page, state):
    store = FakeStore(state)
    with pytest.raises(su.StoreError):
        run(browser_page, store)
    assert store.package == 'App-2.0.10.msix v2.0.10.0' and set(store.notes.values()) == {'alt'}


@pytest.mark.parametrize('answer', ['', 'ja', 'y', '9.9.9'])
def test_nothing_changes_without_typed_version(browser_page, answer):
    store = FakeStore()
    with pytest.raises(su.StoreError, match='Nicht bestätigt'):
        run(browser_page, store, answer=answer)
    assert store.state == 'live' and set(store.notes.values()) == {'alt'} and not store.submitted


def test_confirm_needs_exact_version():
    package = su.Package('App.msix', b'', '9.9.9.0')
    su.confirm(package, LISTING, False, ask=lambda _: ' 9.9.9.0 ')
    with pytest.raises(su.StoreError):
        su.confirm(package, LISTING, False, ask=lambda _: 'ja')
