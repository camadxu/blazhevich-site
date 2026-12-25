"""Release contract for the bilingual archive."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

site = Path(__file__).resolve().parents[1] / 'site'
mail = 'tbn@blazhevich.blazhevich.tech'
for root in (site, site / 'en'):
    home = (root / 'index.html').read_text(encoding='utf-8')
    assert 'mailto:' + mail in home
    for name in ('contact.html', 'terms.html'):
        assert f'href="{name}"' in home and mail in (root / name).read_text(encoding='utf-8')
    payload = re.search(r'application/ld\+json">(.*?)</script>', home)
    assert payload
    graph = json.loads(payload[1])['@graph']
    assert any(n.get('email') == mail and n['@type'] == 'ContactPoint' for n in graph)
    for name in ('index', 'works', 'listen', 'schools', 'about', 'contact', 'terms', 'support', 'services'):
        file = root / (name + '.md')
        assert file.is_file(), file
        text = file.read_text(encoding='utf-8')
        assert text.startswith('# ') and '/library/' not in text and mail in text
        assert '<script' not in text and 'data:image/' not in text
index = (site / 'llms.txt').read_text(encoding='utf-8')
assert mail in index and '/en/index.md' in index and '/library/' not in index
for link in re.findall(r'\]\((https?://[^)]+)\)', index):
    assert (site / urlsplit(link).path.lstrip('/')).is_file(), link
assert 'BlazhevichВладислав' not in (site / 'index.md').read_text(encoding='utf-8')
rules = (site.parent / '.deploy' / 'htaccess').read_text(encoding='utf-8')
assert 'Header merge Vary Accept' in rules
# Хостинг сохраняет обратные слеши перед кавычками в заголовке Link.
assert 'Header add Link "</llms.txt>; rel=describedby"' in map(str.strip, rules.splitlines())
assert 'AddType text/markdown .md' in rules
accept = re.search(r'RewriteCond %\{HTTP:Accept\} (\S+) \[NC\]', rules)
assert accept
for value, expected in [('text/markdown', True), ('text/markdown, */*;q=0.1', True),
                        ('text/html', False), ('*/*', False), ('text/markdown;q=0', False)]:
    assert bool(re.search(accept[1], value, re.I)) == expected, value
