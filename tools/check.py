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
            assert dest.is_file() or (dest / 'index.html').is_file(), (page, link)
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


generated = read('_data/generated.json')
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
        if 'catalog_id' in meta:
            expected_title = meta['catalog_id']
        elif 'format' in meta:
            fmt_id = meta['format']
            expected_title = t['formats'].get(fmt_id, {}).get('title') or generated['layouts'][fmt_id]['name']
        elif 'save' in meta:
            expected_title = generated['saves'][meta['save']]['name']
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
    table, kind, key, action = fixture
    assert any(r[:3] == [kind, key, action] for r in read('downloads/' + table + '.json')), fixture
doc = read('fixtures/archive.json')
validate(doc, read('schemas/archive.json'))
digest = hashlib.sha256(base64.b64decode(doc['source']['base64'], validate=True)).hexdigest()
assert digest == doc['source']['sha256']
for event in doc['history']:
    assert digest == event['input_sha256']
    digest = event['output_sha256']
print(f'{len(pages) * len(PREFIXES)} pages checked')

index = read('registry/index.json')
cartridges = yaml.safe_load(Path('_data/cartridges.yml').read_text())
shells = {'gb': 'gbc', 'gbc': 'gbc', 'gba': 'gba', 'ds': 'nds'}
artwork = {shells[kind] + '.png' for kind in cartridges.values()}
for asset in artwork | {'LICENSE', 'cartridge-art.svg'}:
    path = Path('assets/icons/cartridges') / asset
    assert path.read_bytes() == (SITE / path).read_bytes(), path
for lang, prefix in PREFIXES.items():
    root = SITE / prefix
    for removed in ('contribute', 'preservation'):
        assert removed not in translations[lang]['nav']
        assert not (root / removed / 'index.html').exists()
    developer = (root / 'developers/index.html').read_text()
    assert 'id="contributing"' in developer and 'id="preservation"' in developer
    assert 'developers/#preservation' in (root / 'index.html').read_text()
    assert 'class="outcome-guide"' in (root / 'compare/index.html').read_text()
    assert 'LitRitt' in (root / 'credits/index.html').read_text()
    db_html = (root / 'databases/index.html').read_text()
    assert 'id="dex-select"' in db_html and 'id="alt-tables"' in db_html, (lang, 'missing dex/table UI')
    for page in (root / 'index.html', root / 'formats/index.html'):
        html = page.read_text()
        assert '<progress' not in html and 'card-bar' not in html, page
        for card in html.split('<div class="cards">')[1:]:
            for link in card.split('</div>', 1)[0].split('<a ')[1:]:
                fmt = link.split('/formats/')[1].split('/')[0]
                console = cartridges.get(fmt) or generated['layouts'][fmt].get('console')
                if console:
                    assert f'class="cartridge cartridge-{console}"' in link, (page, fmt)
                    assert f'<span>{console.upper()}</span>' in link, (page, fmt)
for path in [
    *index['formats'].values(),
    *(row['manifest'] for row in index['saves'].values()),
    *(row['ksy'] for row in index['saves'].values()),
    *(row['generated'] for row in index['saves'].values()),
    *index['format_mappings'].values(),
    *index['dex'].values(),
    *index['tables'].values(),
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
        tr_page = SITE / prefix / 'transfers' / mid / 'index.html'
        assert tr_page.is_file(), (prefix, mid)
        tr_html = tr_page.read_text()
        assert 'class="transfer-card-page' in tr_html, (tr_page, 'expected distinct transfer card page')
        assert '<div class="transfer-cards">' not in tr_html, (tr_page, 'should not render all-transfers index')

for removed in ('pc', 'pcbox', 'pk2-party-v1'):
    assert not (SITE / 'formats' / removed).exists(), removed

for prefix in PREFIXES.values():
    home = SITE / prefix / 'index.html'
    text = home.read_text()
    cards = text.split('<div class="cards">', 1)[1].split('</div>', 1)[0]
    for fmt in ('pk1', 'pk2', 'pk3', 'pk4', 'pk5'):
        assert f'/formats/{fmt}/' in cards, (home, fmt)
    for non_official in ('newbox', 'pk3e', 'pkjl', 'pkpc'):
        assert f'/formats/{non_official}/' not in cards, (home, f'{non_official} should not be in homepage cards')
    fmts_page = (SITE / prefix / 'formats/index.html').read_text()
    for expected_fmt in ('pkpc', 'gbc-trade', 'gba-trade', 'ds-gts'):
        assert f'/formats/{expected_fmt}/' in fmts_page, (prefix, f'{expected_fmt} missing from /formats/')

for removed_profile in ('example-leaf', 'example-river'):
    assert removed_profile not in index['profiles'], removed_profile

for prefix in PREFIXES.values():
    romhacks = SITE / prefix / 'romhacks/index.html'
    text = romhacks.read_text()
    assert '/formats//' not in text, romhacks
    assert '/formats/newbox/' in text and '/formats/pkjl/' in text, romhacks
    assert 'example-leaf' not in text and 'example-river' not in text, romhacks

for lang, prefix in PREFIXES.items():
    for custom in ('newbox', 'pk3e', 'pkjl'):
        page = SITE / prefix / 'formats' / custom / 'index.html'
        text = page.read_text()
        for key in ('lossy_yes', 'lossy_no'):
            assert '>' + translations[lang][key] + '</td>' in text, (page, key)
        fmt_doc = generated['layouts'][custom]
        storage = fmt_doc['storage']
        assert escape(storage.get(lang, storage[DEFAULT]), quote=False) in text, page
        if fmt_doc.get('regions'):
            assert escape(fmt_doc['regions'][0]['label'], quote=False) in text, page
        assert 'class="changelog-box' not in text, (page, 'unofficial format should not have changelog')
    pk3_page = SITE / prefix / 'formats/pk3/index.html'
    pk3_html = pk3_page.read_text()
    assert 'gen3_xor_shuffle' in pk3_html and 'sum16_mod_65536' in pk3_html, (pk3_page, 'missing pk3 processors')
    pkpc_doc = generated['layouts']['pkpc']
    pkpc_page = SITE / prefix / 'formats/pkpc/index.html'
    pkpc_html = pkpc_page.read_text()
    assert escape(translations[lang]['category_capture'], quote=False) in pkpc_html, (pkpc_page, 'missing capture badge')
    assert escape(pkpc_doc['storage'].get(lang, pkpc_doc['storage'][DEFAULT]), quote=False) in pkpc_html, pkpc_page
    assert escape(pkpc_doc['regions'][0]['label'], quote=False) in pkpc_html, pkpc_page
    assert 'class="changelog-box' not in pkpc_html, (pkpc_page, 'pkpc should not have changelog')
    assert '<article lang="' in pkpc_html, (pkpc_page, 'missing pkpc docs article')
    for trade_id in ('gbc-trade', 'gba-trade', 'ds-gts'):
        tr_fmt_html = (SITE / prefix / 'formats' / trade_id / 'index.html').read_text()
        assert escape(translations[lang]['category_trade'], quote=False) in tr_fmt_html, (trade_id, 'missing trade badge')
    fm_doc = generated['format_mappings']['newbox--pk4']
    newbox_html = (SITE / prefix / 'formats/newbox/index.html').read_text()
    assert escape(fm_doc['fields'][0]['notes'], quote=False) in newbox_html, (lang, 'newbox--pk4 notes')

assert (SITE / 'assets' / 'css-pokemon-gameboy.css').is_file(), 'missing vendored css-pokemon-gameboy.css'
assert (SITE / 'assets' / 'convert.js').is_file(), 'missing assets/convert.js'
convert_bundle = read('downloads/convert-bundle.json')
assert set(convert_bundle['mappings']) == set(generated['format_mappings']), 'convert-bundle mappings drift'
assert set(convert_bundle['dexes']) == set(generated['dex_mappings']), 'convert-bundle dexes drift'
assert set(convert_bundle['tables']) == set(generated['table_mappings']), 'convert-bundle tables drift'
assert set(convert_bundle['profiles']) == set(generated['profiles']), 'convert-bundle profiles drift'
for mid, m in convert_bundle['mappings'].items():
    assert m['from'] in convert_bundle['formats'], (mid, m['from'])
    assert m['to'] in convert_bundle['formats'], (mid, m['to'])
for prefix in PREFIXES.values():
    conv_html = (SITE / prefix / 'convert/index.html').read_text()
    assert 'id="convert-app"' in conv_html and 'assets/convert.js' in conv_html, (prefix, 'missing /convert/ UI')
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


for fmt, views in generated['references'].items():
    for prefix in PREFIXES.values():
        page = SITE / prefix / 'formats' / fmt / 'index.html'
        html = page.read_text()
        links = ReferenceLinks()
        links.feed(html)
        assert links.targets <= links.ids, (page, links.targets - links.ids)
        for view in views:
            assert view['name'] in links.ids
            ksy_src = Path('registry') / view['ksy_path']
            assert BASE + str(ksy_src) in html and ksy_src.read_bytes() == (SITE / ksy_src).read_bytes()
            bin_src = Path('registry/kaitai') / (view['name'] + '.bin')
            assert BASE + str(bin_src) in html and bin_src.read_bytes() == (SITE / bin_src).read_bytes()
        for field in views[0]['fields']:
            assert 'field-' + field['html_id'] in links.ids and 'b' + str(field['offset']) in links.ids
