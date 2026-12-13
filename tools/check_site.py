"""Проверка собранного сайта без внешних зависимостей (только Python 3 из коробки).

  python3 tools/check_site.py            проверяет папку site/
  python3 tools/check_site.py путь/к/site

Что проверяется:
  • все страницы на месте: витрина, пять разделов, три досье — на обоих языках;
  • каждая внутренняя ссылка (href/src/srcset и url() во внешних CSS) ведёт на существующий файл,
    а ссылка с #якорем — на существующий id в целевой странице;
  • нет повторяющихся id на странице, у каждой страницы ровно один <h1>;
  • JSON-LD на всех HTML-страницах валиден, локальные hreflang-ссылки взаимны;
  • ни одна страница не загружает внешние ресурсы (скрипты, стили, картинки, шрифты с http/https);
  • витрина: список разделов и короткий вход в «Школу» на месте, меню ведёт на разделы, бокового меню (rail) нет;
  • переадресации со старых адресов (scores, concertos, usa) ведут на существующие страницы;
  • страница 404 собрана и ведёт на разделы;
  • состояние публикации: robots, плашка черновика, canonical, sitemap.xml, robots.txt;
  • баланс тегов: лишний или невложенный закрывающий тег (W3C: «End tag seen, but there were open elements»);
  • aria-имя только у элемента с ролью, aria-labelledby ведёт на существующий id; в оглавлении страницы
    нет скачков через уровень (aria-level учитывается, явный role="heading" на теге — лишний);
  • favicon — один data-URI SVG без пробелов во всех файлах, включая 404.html;
  • на страницах нет служебных пометок реестра (data/works.md) и ссылок на известные мёртвые сайты;
  • реестры сущностей (data/entities/): уникальные id, ссылки на произведения, персон и записи не висят,
    у каждого своего файла на «Трудах» есть блок «Источник · Права · Как цитировать», а постоянный адрес
    файла в нём совпадает с notes_url и ведёт на канонический домен по https (в черновой сборке — относительный);
  • ссылки, не отличимые от текста цветом, подчёркнуты; отдельные цели — не меньше 24 px;
  • CSP из .deploy/htaccess: форма директив, хэш каждого инлайн-скрипта сборки; HSTS с includeSubDomains.
Внешние ссылки (<a href="https://…">) только перечисляются; их доступность не проверяется.
Код выхода 1 — если найдены ошибки.
"""
import base64, hashlib, json, pathlib, re, sys
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

SITE = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent / 'site').resolve()
# Сайт — витрина index.html, пять разделов и три досье на каждом языке; старые адреса — переадресации
HUB = ['works.html', 'listen.html', 'schools.html', 'about.html']
PAGES = ['index.html', *HUB, 'moscow.html', 'leningrad.html', 'us-schools.html',
         'en/index.html', *[f'en/{p}' for p in HUB], 'en/moscow.html', 'en/leningrad.html', 'en/us-schools.html']
# старый адрес → (страница, обязательный якорь; '?' = якорь optional, пока глава переносится)
STUBS = (('scores.html', 'works.html', ''), ('concertos.html', 'works.html', 'concertos'), ('usa.html', 'us-schools.html', '?'),
         ('biography.html', 'index.html', 'biography'))
errors, external = [], set()
# сайты, которые больше не отвечают (аудит 03.12.2026): вместо прямой ссылки — архивная копия или без ссылки
DEAD = ('www.alexandergorbunov.ru',)
# фразы внутренней кухни (решения владельца, сверки сканов, даты публикации файла) — им место в git-истории
SERVICE = re.compile('решению владельца|предоставлен владельцем|подтверждено владельцем|запись реестра|PR #|'
                     'owner’s decision|provided by the project owner|entry in the works registry|confirmed by the owner|'
                     'Совпадает со сканом|Matches the IMSLP scan|на сайте с \\d|on the site since \\d|взято \\d|taken \\d')

# Баланс тегов: лишний или невложенный закрывающий тег (W3C: «End tag seen, but there were open elements»).
# Стек повторяет правила парсера HTML о неявном закрытии: <p> перед блочным тегом, <li> перед <li>, ячейки таблицы.
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}
BLOCKS = {'address', 'article', 'aside', 'blockquote', 'center', 'details', 'dialog', 'dir', 'div', 'dl', 'fieldset',
          'figcaption', 'figure', 'footer', 'form', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'header', 'hgroup', 'main',
          'menu', 'nav', 'ol', 'p', 'pre', 'section', 'summary', 'table', 'ul'}
CELLS = {'td', 'th'}
IMPLIED = {'li': {'p'}, 'ul': {'p', 'li'}, 'ol': {'p', 'li'}, 'dt': {'p'}, 'dd': {'p'},
           'dl': {'p', 'dt', 'dd'}, 'table': CELLS | {'tr', 'tbody', 'thead', 'tfoot'}, 'tbody': CELLS | {'tr'},
           'thead': CELLS | {'tr'}, 'tfoot': CELLS | {'tr'}, 'tr': CELLS, 'td': CELLS, 'th': CELLS,
           'optgroup': {'option'}, 'select': {'option', 'optgroup'},
           'body': {'p', 'li', 'dt', 'dd', 'option', 'optgroup'}, 'html': {'p', 'li', 'dt', 'dd', 'option', 'optgroup'}}
# старт-тег → что он неявно закрывает, пока то открыто сверху стека
CLOSES = {t: {'p'} for t in BLOCKS} | {'li': {'p', 'li'}, 'dt': {'p', 'dt', 'dd'}, 'dd': {'p', 'dt', 'dd'},
          'option': {'option'}, 'optgroup': {'option'}, 'tr': CELLS | {'tr'}, 'td': CELLS, 'th': CELLS,
          'tbody': CELLS | {'tr'}, 'thead': CELLS | {'tr'}, 'tfoot': CELLS | {'tr'}}

class P(HTMLParser):
    def __init__(self):
        super().__init__(); self.refs = []; self.ids = []; self.h1 = 0; self.res = []
        self.alternates = []; self.json_ld = []; self._json_ld = None; self.stack = []; self.bal = []
        self.named = []; self.heads = []; self.hrole = 0
    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if re.fullmatch(r'h[1-6]', tag):   # действующий уровень: тег или aria-level
            if d.get('role') == 'heading': self.hrole += 1   # роль у тега заголовка неявная: явный role — предупреждение W3C
            self.heads.append(int(d['aria-level']) if d.get('aria-level') else int(tag[1]))
        if 'aria-labelledby' in d or 'aria-label' in d: self.named.append((tag, d.get('role', ''), d.get('aria-labelledby', '')))
        if tag not in VOID:
            shut = CLOSES.get(tag, set())
            while self.stack and self.stack[-1][0] in shut: self.stack.pop()
            self.stack.append((tag, d.get('class', '')))
        if 'id' in d: self.ids.append(d['id'])
        if tag == 'h1': self.h1 += 1
        for k in ('href', 'src'):
            if k in d and d[k]:
                self.refs.append((tag, k, d[k], d.get('rel')))
        if 'srcset' in d:
            for part in d['srcset'].split(','):
                self.refs.append((tag, 'srcset', part.strip().split(' ')[0], None))
        if tag == 'link' and d.get('hreflang') and 'alternate' in (d.get('rel') or '').split():
            self.alternates.append((d['hreflang'], d.get('href', '')))
        if tag == 'script' and (d.get('type') or '').lower() == 'application/ld+json':
            self._json_ld = []
    def handle_data(self, data):
        if self._json_ld is not None:
            self._json_ld.append(data)
    def handle_endtag(self, tag):
        if tag == 'script' and self._json_ld is not None:
            self.json_ld.append(''.join(self._json_ld))
            self._json_ld = None
        if tag in VOID: return
        shut = IMPLIED.get(tag, {'p'})
        while self.stack and self.stack[-1][0] != tag and self.stack[-1][0] in shut: self.stack.pop()
        if self.stack and self.stack[-1][0] == tag: self.stack.pop()
        elif self.stack: self.bal.append(f'</{tag}> при открытом <{self.stack[-1][0]} class="{self.stack[-1][1]}">')
        else: self.bal.append(f'лишний </{tag}>')

parsed = {}
for pg in PAGES:
    f = SITE / pg
    if not f.exists():
        errors.append(f'нет страницы {pg}'); continue
    p = P(); p.feed(f.read_text(encoding='utf-8')); parsed[pg] = p
    dup = {i for i in p.ids if p.ids.count(i) > 1}
    if dup: errors.append(f'{pg}: повторяющиеся id {sorted(dup)}')
    if p.h1 != 1: errors.append(f'{pg}: <h1> встречается {p.h1} раз')

# JSON-LD проверяется у всех HTML-файлов, включая ленту, редиректы и 404.
for f in sorted(SITE.rglob('*.html')):
    pg = f.relative_to(SITE).as_posix()
    p = parsed.get(pg)
    if p is None:
        p = P(); p.feed(f.read_text(encoding='utf-8')); parsed[pg] = p
    for n, payload in enumerate(p.json_ld, 1):
        try:
            json.loads(payload)
        except json.JSONDecodeError as exc:
            errors.append(f'{pg}: невалидный JSON-LD #{n}: {exc.msg} (строка {exc.lineno}, столбец {exc.colno})')
    # Баланс тегов проверяется у всех HTML-файлов сборки.
    errors += [f'{pg}: {msg}' for msg in p.bal]
    # Служебные пометки реестра не публикуются (data/works.md): поля works.json пишутся для читателя.
    for m in SERVICE.finditer(re.sub(r'\s+', ' ', f.read_text(encoding='utf-8'))):
        errors.append(f'{pg}: служебная пометка «{m.group(0)}»')
    # Имя через aria-label(ledby) имеет смысл только у элемента с ролью: у div/span/p без роли оно запрещено (ARIA 1.2).
    for tag, role, refs in p.named:
        if not role and tag in ('div', 'span', 'p'): errors.append(f'{pg}: aria-имя на <{tag}> без role')
        for i in refs.split():
            if i not in p.ids: errors.append(f'{pg}: aria-labelledby ссылается на несуществующий id "{i}"')
    # В действующем оглавлении страницы нет скачков через уровень (h1 → h3 недопустимо): уровень задаёт aria-level.
    if p.hrole: errors.append(f'{pg}: role="heading" лишний на теге заголовка (предупреждение W3C) — уровень задаёт aria-level')
    stack = []
    for lvl in p.heads:
        while stack and stack[-1] >= lvl: stack.pop()
        if lvl > len(stack) + 1:
            errors.append(f'{pg}: заголовок уровня {lvl} сразу после уровня {len(stack)}'); break
        stack.append(lvl)

# CSP из .deploy/htaccess (уезжает в корень артефакт-ветки): инлайн-скрипты разрешены только по хэшу, поэтому каждый
# исполняемый <script> сборки должен быть перечислен в script-src. После правки src/script.js перенесите новый хэш
# из сообщения об ошибке в .deploy/htaccess — иначе на живом сайте не работает меню шапки и фильтр ленты.
htaccess = pathlib.Path(__file__).resolve().parent.parent / '.deploy' / 'htaccess'
if htaccess.exists():
    header = lambda name: (re.search(r'Header always set ' + name + r' "([^"]*)"', htaccess.read_text(encoding='utf-8')) or [None, ''])[1]
    csp, hsts = header('Content-Security-Policy'), header('Strict-Transport-Security')
    directive = lambda name: ((re.search(r'(?:^|;)\s*' + name + r'\s+([^;]*)', csp) or re.search(r'(?:^|;)\s*default-src\s+([^;]*)', csp)) or [None, ''])[1].replace("'", '').split()
    script = directive('script-src')
    for need in ("default-src 'self'", "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'self'"):
        if need not in csp: errors.append(f'.deploy/htaccess: в CSP нет «{need}»')
    if not script or "'unsafe-inline'" in script or "'unsafe-eval'" in script:
        errors.append('.deploy/htaccess: script-src в CSP разрешает любой инлайн-скрипт')
    for f in sorted(SITE.rglob('*')):
        if f.suffix not in ('.html', '.php'): continue
        text = f.read_text(encoding='utf-8')
        for m in re.finditer(r'<script\b([^>]*)>(.*?)</script>', text, re.S | re.I):   # JSON-LD не исполняется — CSP его не касается
            if re.search(r'\bsrc\s*=', m.group(1)) or (re.search(r'type="([^"]*)"', m.group(1)) or [None, 'text/javascript'])[1] not in ('', 'module', 'text/javascript', 'application/javascript'):
                continue
            digest = 'sha256-' + base64.b64encode(hashlib.sha256(m.group(2).encode('utf-8')).digest()).decode()
            if digest not in script:
                errors.append(f'{f.relative_to(SITE).as_posix()}: инлайн-скрипт не перечислен в CSP script-src ({digest})')
        if re.search(r'\son[a-z]+\s*=', text): errors.append(f'{f.relative_to(SITE).as_posix()}: обработчик on*= — CSP его блокирует')
    if 'max-age=31536000' not in hsts or 'includeSubDomains' not in hsts:
        errors.append('.deploy/htaccess: HSTS без includeSubDomains')

# favicon: один и тот же data-URI SVG во всех файлах, без пробелов (ошибка W3C) и не обрезан (404.html).
icons = {h for f in sorted(SITE.rglob('*.html')) for h in re.findall(r'<link rel="icon" href="([^"]*)"', f.read_text(encoding='utf-8'))}
for href in sorted(icons):
    try:
        svg = ElementTree.fromstring(unquote(href.split(',', 1)[1])).tag if href.startswith('data:image/svg+xml,') else ''
    except ElementTree.ParseError:
        svg = ''
    if re.search(r'\s', href) or svg != '{http://www.w3.org/2000/svg}svg':
        errors.append('favicon: data-URI SVG с пробелом в адресе или обрезан')
if len(icons) > 1:
    errors.append('favicon: в сборке больше одного варианта иконки')

def local_html(source, href):
    """Возвращает локальный HTML-путь для absolute/root-relative/relative URL."""
    u = urlsplit(href)
    raw = unquote(u.path)
    if u.scheme or u.netloc or raw.startswith('/'):
        target = SITE / raw.lstrip('/')
    else:
        target = (SITE / source).parent / raw
    if not raw or raw.endswith('/'):
        target /= 'index.html'
    target = target.resolve()
    try:
        rel = target.relative_to(SITE).as_posix()
    except ValueError:
        return None
    return rel if target.is_file() and target.suffix.lower() == '.html' else None

# Каждая локальная hreflang-ссылка должна быть взаимной: B ссылается обратно на A.
alternate_targets = {}
for pg, p in parsed.items():
    alternate_targets[pg] = [(lang, href, local_html(pg, href)) for lang, href in p.alternates]
for pg, links in alternate_targets.items():
    for lang, href, target in links:
        if target is None:
            continue
        if not any(back == pg for _, _, back in alternate_targets.get(target, [])):
            errors.append(f'{pg}: hreflang="{lang}" ведёт на {target}, но {target} не ссылается обратно на {pg}')

def ids_of(path):
    rel = path.relative_to(SITE).as_posix()
    if rel not in parsed:
        q = P(); q.feed(path.read_text(encoding='utf-8')); parsed[rel] = q
    return set(parsed[rel].ids)

checked = 0
for pg, p in list(parsed.items()):
    if pg not in PAGES: continue
    base = (SITE / pg).parent
    for tag, attr, url, rel in p.refs:
        if url.startswith(('http://', 'https://')):
            if tag == 'a':
                host = re.sub(r'^https?://([^/]+).*', r'\1', url)
                external.add(host)
                if host in DEAD: errors.append(f'{pg}: ссылка на мёртвый сайт {host}')
            elif not (tag == 'link' and rel in ('canonical', 'alternate')) and not (tag == 'meta'):
                errors.append(f'{pg}: внешний ресурс <{tag} {attr}> {url}')
            continue
        if url.startswith(('data:', 'mailto:', 'tel:')): continue
        path, _, frag = url.partition('#')
        path = path.split('?', 1)[0]
        target = (base / path).resolve() if path else (SITE / pg)
        checked += 1
        if path.endswith('/'): target = target / 'index.html'
        if not target.exists():
            errors.append(f'{pg}: битая ссылка {url}'); continue
        if frag and target.suffix == '.html' and frag not in ids_of(target):
            errors.append(f'{pg}: нет якоря #{frag} в {target.relative_to(SITE)}')

# витрина: список разделов + короткий вход в «Школу»; меню ведёт на страницы разделов; старые крупные блоки убраны
if 'index.html' in parsed:
    s = (SITE / 'index.html').read_text(encoding='utf-8')
    for p_ in HUB:
        if f'href="{p_}"' not in s: errors.append(f'index.html: меню не ведёт на {p_}')
    for p_ in ('moscow.html', 'leningrad.html', 'us-schools.html'):
        if f'href="{p_}"' not in s: errors.append(f'index.html: нет ссылки на досье {p_}')
    if 'class="rail"' in s or 'rail-edge' in s: errors.append('index.html: осталось боковое меню rail')
    if 'class="block bio-band"' not in s: errors.append('index.html: нет биографии во всю ширину')
    if 'class="block school-strip"' not in s: errors.append('index.html: нет полосы «Школа и традиция»')
    if any(marker in s for marker in ('class="block home-sections"', 'class="section-list"',
                                     'class="block home-school"', 'class="school-entry-link"')):
        errors.append('index.html: остались карточки разделов прежней витрины')

# переадресации со старых адресов ведут на существующую страницу (и якорь, если он указан)
for pre in ('', 'en/'):
    for k, base_, frag in STUBS:
        f = SITE / f'{pre}{k}'
        if not f.exists():
            errors.append(f'нет переадресации {pre}{k}'); continue
        m = re.search(r'url=([^"]+)"', f.read_text(encoding='utf-8'))
        tgt, _, got = (m.group(1) if m else '').partition('#')
        if not m or tgt != base_ or not (f.parent / tgt).exists():
            errors.append(f'{pre}{k}: переадресация ведёт не туда ({m.group(1) if m else "нет"})'); continue
        if got and got not in ids_of(f.parent / tgt):
            errors.append(f'{pre}{k}: нет якоря #{got} в {tgt}')
        if frag != '?' and got != frag:
            errors.append(f'{pre}{k}: ожидался адрес {base_}#{frag}, получено #{got}')
        checked += 1

# страница 404 входит в сборку (копирует её enhancements.py из 404.html в корне репозитория)
f404 = SITE / '404.html'
if not f404.exists():
    errors.append('нет 404.html')
else:
    t = f404.read_text(encoding='utf-8')
    if 'noindex' not in t: errors.append('404.html: нет noindex')
    for p_ in ('/works.html', '/about.html'):
        if f'href="{p_}"' not in t: errors.append(f'404.html: нет ссылки {p_}')

# «Полка»: чужое переложение под авторским правом (Cofield, 1994) не подписывается общественным достоянием.
for name in ('shelf.html', 'en/shelf.html'):
    row = re.search(r'<tr id="shelf-valse-de-concert">(.*?)</tr>', (SITE / name).read_text(encoding='utf-8'), re.S) \
        if (SITE / name).exists() else None
    if row and re.search('общественное достояние|public domain', row.group(1)):
        errors.append(f'{name}: переложение Cofield (1994) помечено общественным достоянием')

# Реестры сущностей (data/entities/): id не повторяются, ссылки на произведения, персон и записи не висят,
# у каждого своего файла на «Трудах» стоит блок «Источник · Права · Как цитировать» (data/entities/README.md).
# Полные правила полей проверяет сборка (validate_editions/validate_recordings); здесь — связи и вывод.
DATA = pathlib.Path(__file__).resolve().parent.parent / 'data'
def _registry(name):
    p = DATA / name
    return json.loads(p.read_text(encoding='utf-8')) if p.is_file() else []
_works, _shelf, _concerts = _registry('works.json'), _registry('shelf.json'), _registry('concerts.json')
_persons, _editions, _recordings = (_registry('entities/persons.json'), _registry('entities/editions.json'),
                                    _registry('entities/recordings.json'))
_work_keys = {w['id'] for w in _works} | {f'concerto-{c["number"]}' for c in _concerts} | {it['id'] for it in _shelf}
_person_ids = {p['id'] for p in _persons}
_rec_ids, _ed_ids = set(), set()
for _rec in _recordings:
    if _rec['id'] in _rec_ids:
        errors.append(f'data/entities/recordings.json: повторяется id {_rec["id"]}')
    _rec_ids.add(_rec['id'])
    errors += [f'data/entities/recordings.json: {_rec["id"]}: персоны {pid} нет в persons.json'
               for pid in _rec.get('persons') or [] if pid not in _person_ids]
    errors += [f'data/entities/recordings.json: {_rec["id"]}: произведения {work} нет ни в одном реестре'
               for work in _rec.get('works') or [] if work not in _work_keys]
for _ed in _editions:
    if _ed['id'] in _ed_ids:
        errors.append(f'data/entities/editions.json: повторяется id {_ed["id"]}')
    _ed_ids.add(_ed['id'])
    if _ed.get('work') not in _work_keys:
        errors.append(f'data/entities/editions.json: {_ed["id"]}: произведения {_ed.get("work")} нет ни в одном реестре')
_covered = {_ed.get('work') for _ed in _editions}
errors += [f'data/entities/editions.json: у произведения {w["id"]} нет ни одного издания'
           for w in _works if w['id'] not in _covered]
errors += [f'data/entities/editions.json: у позиции «Полки» {it["id"]} нет издания'
           for it in _shelf if it['id'] not in _covered and it.get('file') not in _covered]
errors += [f'data/concerts.json: у концерта № {c["number"]} записи {rid} нет в recordings.json'
           for c in _concerts for rid in c.get('recordings') or [] if rid not in _rec_ids]
for _name, _keys in (('works.html', ('Источник', 'Права', 'Как цитировать')),
                     ('en/works.html', ('Source', 'Rights', 'How to cite'))):
    if not (SITE / _name).is_file():
        continue
    _page = (SITE / _name).read_text(encoding='utf-8')
    # Постоянный адрес в цитате сверяется целиком: домен — с canonical этой же страницы, путь — с notes_url.
    # В черновой сборке без --domain canonical нет, адрес относительный — тогда проверяется только путь.
    _canon = re.search(r'<link rel="canonical" href="([^"]+)"', _page)
    _origin = ''
    if _canon:
        _u0 = urlsplit(_canon.group(1))
        _origin = f'{_u0.scheme}://{_u0.netloc}'
    for _w in _works:
        if not _w.get('notes_url'):
            continue
        _m = re.search(r'<div class="cite" id="cite-%s">(.*?)</div>' % re.escape(_w['id']), _page, re.S)
        if not _m:
            errors.append(f'{_name}: нет блока «Источник · Права · Как цитировать» у файла {_w["id"]}')
            continue
        errors += [f'{_name}: в блоке цитирования {_w["id"]} нет «{key}»' for key in _keys if f'<b>{key}</b>' not in _m.group(1)]
        _addr = re.search(r'<span class="cite-url">([^<]+)</span>', _m.group(1))
        if not _addr:
            errors.append(f'{_name}: в цитате {_w["id"]} нет адреса файла')
        else:
            _u = urlsplit(_addr.group(1))
            _path = unquote(_u.path).lstrip('/')
            if _path.startswith('../'):   # черновая сборка en/: адрес относительный
                _path = _path[3:]
            if _path != _w['notes_url']:
                errors.append(f'{_name}: в цитате {_w["id"]} адрес файла не совпадает с notes_url')
            if _u.scheme or _u.netloc:
                if _u.scheme != 'https':
                    errors.append(f'{_name}: в цитате {_w["id"]} адрес файла не по https')
                elif _origin and f'{_u.scheme}://{_u.netloc}' != _origin:
                    errors.append(f'{_name}: в цитате {_w["id"]} адрес файла вне канонического домена')
        if re.search(r'<b>(?:Права|Rights)</b>\s*</p>', _m.group(1)):
            errors.append(f'{_name}: в блоке цитирования {_w["id"]} пустой статус прав')

# sitemap.xml (публичная сборка) не должен перечислять переадресации с noindex
sm = SITE / 'sitemap.xml'
if sm.exists():
    for loc in re.findall(r'<loc>[^<]*/([^/<]*\.html)</loc>', sm.read_text(encoding='utf-8')):
        f = SITE / loc
        if f.exists() and 'noindex' in f.read_text(encoding='utf-8')[:600]:
            errors.append(f'sitemap.xml: в списке переадресация {loc}')

if not (SITE / 'assets' / 'fonts.css').is_file():
    errors.append('нет assets/fonts.css')
# Кавычки поглощают весь data: SVG, включая вложенные url(%23id).
css_urls = re.compile(r'''url\(\s*(?:"([^"]*)"|'([^']*)'|([^\s)]+))\s*\)''', re.I)
for css in sorted(SITE.rglob('*.css')):
    for match in css_urls.finditer(css.read_text(encoding='utf-8')):
        url = next(value for value in match.groups() if value is not None).strip()
        if not url or url.startswith('#') or url.lower().startswith('data:'): continue
        u = urlsplit(url)
        if u.scheme or u.netloc:
            errors.append(f'{css.relative_to(SITE)}: внешний ресурс {url}'); continue
        # Внешний CSS разрешает относительные URL от своей папки, не от HTML.
        path = unquote(u.path)
        target = SITE / path.lstrip('/') if path.startswith('/') else css.parent / path
        checked += 1
        if not target.is_file(): errors.append(f'{css.relative_to(SITE)}: нет файла {url}')

# Ссылки, не отличимые от текста цветом, подчёркнуты по умолчанию (WCAG 1.4.1): записи «Слушать», заголовки ленты.
for css in sorted(SITE.rglob('*.css')):
    for sel, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css.read_text(encoding='utf-8')):
        if any(re.search(r'(?:^|,|\{)\s*' + re.escape(t) + r'\s*$', sel.split('}')[-1]) for t in ('.record-links a', '.news-item h3 a')) \
                and re.search(r'text-decoration(?:-line)?:\s*none', body):
            errors.append(f'{css.relative_to(SITE)}: {sel.strip().splitlines()[-1]} — ссылка без подчёркивания')

# Цели вне текста — не меньше 24 px (WCAG 2.5.8): хлебная крошка и ссылка в чипе таблицы концертов.
# Ссылки внутри текста меньше (исключение «inline», у сносок зона расширена ::after) — их замер в браузере не считает.
main_css = next(iter((SITE / 'assets').glob('main.*.css')), None)
if main_css is not None:
    css = main_css.read_text(encoding='utf-8')
    def rules(selector):
        return [body for sel, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css)
                if selector in [x.strip() for x in sel.split('}')[-1].split(',')]]
    heights = [float(m.group(1)) for body in rules('.crumb') if (m := re.search(r'min-height:\s*([\d.]+)px', body))]
    if not any(h >= 24 for h in heights):
        errors.append(f'{main_css.name}: .crumb — цель меньше 24 px (нужен min-height:24px)')
    if not any('position:absolute' in b and re.search(r'(?:inset|top|bottom):\s*-\d', b) for b in rules('.chip a::after')):
        errors.append(f'{main_css.name}: .chip a::after — зона нажатия ссылки в чипе меньше 24 px (нужен ::after с отрицательным inset)')

# Лента (решение владельца 07.12.2026): подпись непереведённого заголовка читается как текст — «заголовок источника, en»
# выглядело незаполненным шаблоном; слова «ежедневный» в ленте нет — выпуски собираются вручную, расписания не существует.
NEWS_LANG = re.compile(r'<span class="news-lang">([^<]*)</span>')
news_lang_ok = re.compile(r'заголовок\s+на\s+(?:английском|немецком|французском|нидерландском|языке оригинала\s+\([a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?\))')  # typo() ставит неразрывные пробелы
for page in sorted(SITE.rglob('*.html')):
    html = page.read_text(encoding='utf-8')
    if 'заголовок источника' in html: errors.append(f'{page.relative_to(SITE)}: подпись непереведённого заголовка «заголовок источника»')
    for mark in NEWS_LANG.findall(html):
        if not news_lang_ok.fullmatch(mark): errors.append(f'{page.relative_to(SITE)}: подпись непереведённого заголовка «{mark}»')
    if page.parent.name != 'news' and 'id="news"' in html: html = html[html.index('id="news"'):].split('</section>')[0]   # на витрине — только панель ленты
    if (page.parent.name == 'news' or 'id="news"' in html) and re.search('ежедневн', html, re.I):
        errors.append(f'{page.relative_to(SITE)}: лента названа ежедневной — выпуски собираются вручную')
if (SITE / 'feed.xml').exists() and re.search('ежедневн', (SITE / 'feed.xml').read_text(encoding='utf-8'), re.I):
    errors.append('feed.xml: лента названа ежедневной — выпуски собираются вручную')

# P3 аудита 03.12.2026. Большой театр — с 1905 года (решение владельца 27.11.2026): в полосе фактов и оглавлении не «1905/06»
# (в абзаце об анкете 1928 года остаётся её собственное «1906–1928»). В английских страницах — устоявшиеся написания имён
# и ни одной подписи на русском, кроме ссылки на русскую версию и имён в оригинале.
EN_SPELLING = ('trombons', 'Grigoryev', 'Majorin', 'Slusny')
EN_RU_ALLOWED = ('Русская версия', 'Баташёв', 'Виктор Борисович', 'Виктор Борисович Баташёв', 'Владимир Арнольдович Щербинин',
                 'Владислав Михайлович Блажевич', 'Константин Михайлович Ладилов', 'Михаил Николаевич Турусин')
for page in sorted(SITE.rglob('*.html')):
    html = page.read_text(encoding='utf-8')
    rel = page.relative_to(SITE)
    if '1905/06' in html: errors.append(f'{rel}: «1905/06» — Большой театр с 1905 года')
    if rel.parts[0] != 'en': continue
    body = re.sub(r'<(script|style)\b.*?</\1>', ' ', html, flags=re.S)
    body = re.sub(r'<[^>]+>', ' ', body)
    for bad in EN_SPELLING:
        if bad in body: errors.append(f'{rel}: написание «{bad}»')
    left = body
    for ok in EN_RU_ALLOWED: left = left.replace(ok, ' ')
    left = re.sub(r'\b(?:Д|СМ|С)\s*\d[\d\s/-]*', ' ', left)   # номера пластинок «Д 005678-9», «СМ 01921/22» — каталожная подпись
    if re.search('[А-Яа-яЁё]{2,}', left):
        bad = re.search('[А-Яа-яЁё][А-Яа-яЁё ,.«»-]*', left).group(0).strip()
        errors.append(f'{rel}: текст на русском в английской странице — «{bad}»')

idx = (SITE / 'index.html').read_text(encoding='utf-8') if (SITE / 'index.html').exists() else ''
robots = re.search(r'<meta name="robots" content="([^"]+)"', idx)
canon = re.search(r'<link rel="canonical" href="([^"]+)"', idx)
# Черновая сборка (тест-поддомен) закрывается от индексации не только meta noindex, но и robots.txt целиком (аудит 03.12.2026).
_robots_txt = (SITE / 'robots.txt').read_text(encoding='utf-8') if (SITE / 'robots.txt').exists() else ''
if robots and robots.group(1).startswith('noindex') and 'Disallow: /' not in _robots_txt:
    errors.append('robots.txt: в черновой сборке нужен Disallow: / — тест-поддомен закрыт от индексации')
print(f'Папка: {SITE}')
print(f'Страниц: {sum(1 for p in PAGES if (SITE / p).exists())} из {len(PAGES)}; проверено локальных ссылок и путей: {checked}')
print('Режим:', 'ПУБЛИЧНЫЙ' if robots and robots.group(1).startswith('index') else 'ЧЕРНОВИК (noindex)',
      '| плашка черновика:', 'есть' if 'class="draft"' in idx else 'нет',
      '| canonical:', canon.group(1) if canon else 'нет',
      '| sitemap.xml:', 'есть' if (SITE / 'sitemap.xml').exists() else 'нет',
      '| robots.txt:', 'есть' if (SITE / 'robots.txt').exists() else 'нет')
print('Внешние сайты в ссылках (не проверялись на доступность):', ', '.join(sorted(external)))
if errors:
    print('\nОШИБКИ:'); [print(' -', e) for e in errors]; sys.exit(1)
print('Ошибок не найдено.')
