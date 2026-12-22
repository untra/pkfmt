import base64
import hashlib
import json
import os
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import yaml
from jsonschema import validate

SITE = Path(os.getenv("PKFMT_SITE", "_site"))
CONFIG = yaml.safe_load(Path('_config.yml').read_text())
BASE = CONFIG['baseurl'] + '/'
DEFAULT = CONFIG['default_lang']
PREFIXES = {lang: '' if lang == DEFAULT else lang + '/' for lang in CONFIG['languages']}


class Links(HTMLParser):
    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        for key in ('href', 'src'):
            link = values.get(key, '')
            if not link or urlparse(link).netloc:
                continue
            path = urlparse(urljoin(BASE + str(page.relative_to(SITE)), link)).path
            assert path.startswith(BASE), path
            dest = SITE / path.removeprefix(BASE)
            assert dest.is_file() or (dest/'index.html').is_file(), (page, link)
        if 'lang-switch' in values.get('class', '').split():
            assert values['href'] == expected[values['hreflang']], (page, values)
            switches.append(values['hreflang'])
        if tag == 'link' and values.get('rel') == 'alternate':
            alternates[values['hreflang']] = values['href']
        if tag == 'link' and values.get('rel') == 'canonical':
            canonicals.append(values['href'])


def read(path):
    return json.loads(Path(path).read_text())


def translation_keys(data, path=()):
    if isinstance(data, dict):
        for key, value in data.items():
            if key != 'reference_url':
                yield from translation_keys(value, (*path, key))
    elif isinstance(data, list):
        for index, value in enumerate(data):
            yield from translation_keys(value, (*path, index))
    else:
        assert isinstance(data, str) and data.strip(), (path, data)
        yield path


translations = {lang: yaml.safe_load(Path(f'_data/i18n/{lang}.yml').read_text()) for lang in PREFIXES}
required = set(translation_keys(translations[DEFAULT]))
pages = list(Path('pages').rglob('index.md'))
for lang, prefix in PREFIXES.items():
    t = translations[lang]
    assert set(translation_keys(t)) == required, (lang, required ^ set(translation_keys(t)))
    for source in pages:
        meta = yaml.safe_load(source.read_text().split('---', 2)[1])
        path = meta['permalink'].lstrip('/')
        page = SITE / prefix / path / 'index.html'
        text = page.read_text()
        expected = {code: BASE + folder + path for code, folder in PREFIXES.items()}
        assert f'<html lang="{lang}">' in text and '%baseurl%' not in text, page
        if 'format' in meta:
            expected_title = t['formats'][meta['format']]['title']
        elif 'transfer' in meta:
            tr_name = read(f'registry/transfers/{meta["transfer"]}.json')['name']
            expected_title = tr_name.get(lang, tr_name[DEFAULT])
        else:
            expected_title = t['pages'][meta['page_id']]['title']
        assert '<h1>' + escape(expected_title, quote=False) + '</h1>' in text, page
        switches, alternates, canonicals = [], {}, []
        Links().feed(text)
        assert switches == list(PREFIXES), page
        urls = {code: CONFIG['url'] + url for code, url in expected.items()}
        assert canonicals == [urls[lang]], (page, canonicals)
        assert alternates == dict(urls, **{'x-default': urls[DEFAULT]}), (page, alternates)

for fixture in read('fixtures/decisions.json'):
    table,kind,key,action = fixture
    assert any(r[:3]==[kind,key,action] for r in read('downloads/'+table+'.json')), fixture
doc = read('fixtures/archive.json')
validate(doc,read('schemas/archive.json'))
digest = hashlib.sha256(base64.b64decode(doc['source']['base64'],validate=True)).hexdigest()
assert digest == doc['source']['sha256']
for event in doc['history']:
    assert digest == event['input_sha256']
    digest = event['output_sha256']
print(f'{len(pages)*len(PREFIXES)} pages checked')

index = read('registry/index.json')
for path in [
    *index['formats'].values(),
    *index['format_mappings'].values(),
    *index['transfers'].values(),
    *(row['path'] for row in index['profiles'].values()),
    'index.json',
]:
    source = Path('registry') / path
    assert source.read_bytes() == (SITE / source).read_bytes(), source

for prefix in PREFIXES.values():
    fmts_html = (SITE / prefix / 'formats/index.html').read_text()
    assert 'id="transfer-matrix"' in fmts_html and 'id="matrix-custom-format"' in fmts_html, (prefix, 'missing transfer matrix')
    for mid in index['transfers']:
        assert (SITE / prefix / 'transfers' / mid / 'index.html').is_file(), (prefix, mid)

for removed in ('pc', 'pcbox', 'pkpc', 'pk2-party-v1'):
    assert not (SITE / 'formats' / removed).exists(), removed

for prefix in PREFIXES.values():
    home = SITE / prefix / 'index.html'
    text = home.read_text()
    cards = text.split('<div class="cards">', 1)[1].split('</div>', 1)[0]
    for fmt in ('pk1', 'pk2', 'pk3', 'pk4', 'pk5'):
        assert f'/formats/{fmt}/' in cards, (home, fmt)
    for custom in ('newbox', 'pk3e'):
        assert f'/formats/{custom}/' not in cards, (home, f'{custom} should not be in homepage cards')

for removed_profile in ('example-leaf', 'example-river'):
    assert removed_profile not in index['profiles'], removed_profile

for prefix in PREFIXES.values():
    romhacks = SITE / prefix / 'romhacks/index.html'
    text = romhacks.read_text()
    assert '/formats//' not in text, romhacks
    assert '/formats/newbox/' in text, romhacks
    assert 'example-leaf' not in text and 'example-river' not in text, romhacks

for lang, prefix in PREFIXES.items():
    for custom in ('newbox', 'pk3e'):
        page = SITE / prefix / 'formats' / custom / 'index.html'
        text = page.read_text()
        for key in ('lossy_yes', 'lossy_no'):
            assert '>' + translations[lang][key] + '</td>' in text, (page, key)
        storage = read(f'registry/formats/{custom}.json')['storage']
        assert escape(storage.get(lang, storage[DEFAULT]), quote=False) in text, page

assert (SITE / 'assets' / 'css-pokemon-gameboy.css').is_file(), 'missing vendored css-pokemon-gameboy.css'
for prefix in PREFIXES.values():
    credits = SITE / prefix / 'credits/index.html'
    text = credits.read_text()
    assert 'css-pokemon-gameboy.css' in text, credits
    assert 'luttje' in text and 'CodeMan38' in text, credits


class ReferenceLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.targets = set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if 'id' in values:
            assert values['id'] not in self.ids, values['id']
            self.ids.add(values['id'])
        href = values.get('href', '')
        if href.startswith('#') and len(href) > 1:
            self.targets.add(href[1:])


for fmt, views in read('_data/generated.json')['references'].items():
    for prefix in PREFIXES.values():
        page = SITE / prefix / 'formats' / fmt / 'index.html'
        html = page.read_text()
        links = ReferenceLinks()
        links.feed(html)
        assert links.targets <= links.ids, (page, links.targets - links.ids)
        for view in views:
            assert view['name'] in links.ids
            for extension in ('ksy', 'bin'):
                path = Path('registry/kaitai') / (view['name'] + '.' + extension)
                assert BASE + str(path) in html and path.read_bytes() == (SITE/path).read_bytes()
        for field in views[0]['fields']:
            assert 'field-' + field['id'] in links.ids and 'b' + str(field['offset']) in links.ids
