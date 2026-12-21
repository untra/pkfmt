import base64
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from jsonschema import validate

SITE = Path('_site')
BASE = '/pkfmt/'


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
        if values.get('id') == 'switch':
            assert values['href'] == expected, (page,expected)


def read(path):
    return json.loads(Path(path).read_text())


english = {p.relative_to('en') for p in Path('en').rglob('*.md')}
assert english == {p.relative_to('es') for p in Path('es').rglob('*.md')}
for name in english:
    for lang, prefix, other in [('en','','es/'),('es','es/','')]:
        page = SITE / prefix / name.with_suffix('.html')
        text = page.read_text()
        expected = BASE + other + str(name).removesuffix('index.md')
        assert f'<html lang="{lang}">' in text and 'hreflang="es"' in text
        Links().feed(text)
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
print(f'{len(english)*2} pages checked')

index = read('registry/index.json')
for path in [*index['formats'].values(), *(row['path'] for row in index['profiles'].values()), 'index.json']:
    source = Path('registry') / path
    assert source.read_bytes() == (SITE / source).read_bytes(), source
