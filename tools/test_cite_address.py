"""Регрессия постоянного адреса в блоке «Источник · Права · Как цитировать».

Запускать после сборки: `python build.py ...` (черновая или публичная — обе подходят).
Берётся копия site/, в блоке цитирования одного файла подменяется адрес, и tools/check_site.py
обязан упасть с ошибкой про адрес файла. Подмены: имя файла, домен, http вместо https, каталог.
Причина теста: прежняя проверка искала в блоке только имя файла, поэтому чужой домен, http
и неверный каталог с тем же именем проходили молча (найдено 13.12.2026).
"""
import json, pathlib, re, shutil, subprocess, sys, tempfile
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
PAGE = 'works.html'
if not (SITE / PAGE).is_file():
    raise SystemExit('нет site/works.html — сначала соберите сайт: python build.py')

works = json.loads((ROOT / 'data' / 'works.json').read_text(encoding='utf-8'))
files = [w for w in works if w.get('notes_url')]
target, other = files[0], files[1]
page_text = (SITE / PAGE).read_text(encoding='utf-8')
block = re.search(r'<div class="cite" id="cite-%s">(.*?)</div>' % re.escape(target['id']), page_text, re.S)
assert block, f'в собранной странице нет блока цитирования {target["id"]}'
span = re.search(r'<span class="cite-url">([^<]+)</span>', block.group(1))
assert span, f'в блоке цитирования {target["id"]} нет адреса файла'
original_url = span.group(1)
parts = urlsplit(original_url)
path = parts.path.lstrip('/')
if path.startswith('../'):
    path = path[3:]
assert path == target['notes_url'], f'собранный адрес {original_url!r} не совпадает с notes_url {target["notes_url"]!r}'
canon = re.search(r'<link rel="canonical" href="([^"]+)"', page_text)
origin = ''
if canon:
    _u = urlsplit(canon.group(1))
    origin = f'{_u.scheme}://{_u.netloc}'
host = origin.split('://', 1)[-1] if origin else 'blazhevich.tech'

cases = [('имя файла', '/' + other['notes_url']),
         ('http вместо https', f'http://{host}/{path}'),
         ('неверный каталог', f'{origin or "https://" + host}/nope/{path.rsplit("/", 1)[-1]}')]
if origin:   # без canonical домен неизвестен — чужой домен проверить не с чем
    cases.append(('чужой домен', f'https://example.com/{path}'))

run = lambda site: subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'tools' / 'check_site.py'), str(site)],
                                  capture_output=True, text=True, encoding='utf-8')
with tempfile.TemporaryDirectory() as tmp:
    copy = pathlib.Path(tmp) / 'site'
    shutil.copytree(SITE, copy)
    baseline = run(copy)
    assert baseline.returncode == 0, 'исходная сборка не проходит check_site: ' + (baseline.stdout or baseline.stderr)[-400:]
    for label, new in cases:
        target_page = copy / PAGE
        text = target_page.read_text(encoding='utf-8')
        # Подменяем только внутри блока цитирования: в черновой сборке относительный адрес совпадает
        # со ссылкой «Партитура (PDF)» рядом, и первый replace по странице задел бы не тот тег.
        m = re.search(r'<div class="cite" id="cite-%s">.*?</div>' % re.escape(target['id']), text, re.S)
        assert m, f'в копии нет блока цитирования {target["id"]}'
        assert original_url in m.group(0), f'подменять нечего: адреса {original_url!r} нет в блоке'
        mutated_block = m.group(0).replace(original_url, new, 1)
        target_page.write_text(text[:m.start()] + mutated_block + text[m.end():], encoding='utf-8')
        mutated = re.search(r'<span class="cite-url">([^<]+)</span>', mutated_block, re.S)
        assert mutated and mutated.group(1) == new, f'{label}: подмена не применилась — в блоке {mutated and mutated.group(1)!r}'
        result = run(copy)
        out = (result.stdout or '') + (result.stderr or '')
        assert result.returncode != 0, f'{label}: check_site не заметил подмену {new!r}'
        assert 'адрес файла' in out, f'{label}: упало, но не по адресу: {out[-300:]}'
        print(f'{label}: поймано')
        target_page.write_text(text, encoding='utf-8')
    assert run(copy).returncode == 0, 'после восстановления копия не проходит check_site'
print(f'cite-address regression: {len(cases)} подмен поймано, исходная сборка чистая')
