"""Сборка сайта Blazhevich.

  python3 build.py                                   черновик: noindex, плашка «не опубликовано»
  python3 build.py --release --domain https://site   публичная версия: индексация, canonical,
                                                     Open Graph с полными адресами, sitemap.xml, robots.txt

Результат в папке site/: index.html — витрина (первый экран, вступление, биография полосой,
полоса «Школа и традиция», лента новостей), страницы разделов works.html,
listen.html, schools.html, about.html, досье moscow.html, leningrad.html,
us-schools.html и английские зеркала всех страниц в en/. Старые адреса разделов
(scores.html, concertos.html, usa.html, biography.html) остаются страницами-переадресациями.
Эту папку целиком загружают на хостинг.
Для зеркал (РФ и США) собирайте обе копии с одним --domain — адресом основного сайта.
С флагом --single-page дополнительно собирается artifact.html — вся русская версия одной
страницей (нужна только для предпросмотра в Claude, на сервер не загружается; шрифты берёт с Google Fonts).
"""
import argparse, atexit, datetime, hashlib, html, json, pathlib, re, shutil, time
from urllib.parse import quote, urlsplit
from scores import score_selection

ROOT = pathlib.Path(__file__).parent

# Кросс-платформенная детерминированность сборки: текстовые файлы всегда пишутся с LF,
# чтобы сборка на Windows была байт-в-байт равна сборке на Linux — это нужно для сверки
# с опубликованной версией и повторяемости проверок. По умолчанию write_text на Windows
# переводит \n в CRLF, из-за чего собранные файлы отличались от живого сайта.
import sys as _sys
if _sys.version_info >= (3, 10):
    _write_text_orig = pathlib.Path.write_text
    def _write_text_lf(self, data, *args, **kwargs):
        kwargs.setdefault('newline', '\n')
        return _write_text_orig(self, data, *args, **kwargs)
    pathlib.Path.write_text = _write_text_lf

SRC = ROOT / 'src'
# Свой набор статики: новый плакат не сбрасывает кэш изображений главной.
_scores_hash = hashlib.sha256()
for _file in sorted((SRC / 'scores').iterdir()):
    if _file.is_file():
        _scores_hash.update(_file.name.encode() + b'\0' + _file.read_bytes())
SCORES_DIR = 'assets/scores-' + _scores_hash.hexdigest()[:10]
ap = argparse.ArgumentParser()
ap.add_argument('--release', action='store_true')
ap.add_argument('--domain', default='')
ap.add_argument('--lastmod', default='', help='optional YYYY-MM-DD content revision date')
ap.add_argument('--news-dir', default='', help='папка с выпусками ленты (по умолчанию data/news)')
ap.add_argument('--single-page', action='store_true', help='дополнительно собрать artifact.html (предпросмотр)')
a = ap.parse_args()
DOM = a.domain.rstrip('/')
if a.release and not DOM:
    raise SystemExit('Для --release нужен --domain, например --domain https://blazhevich.ru')

CSS = (SRC / 'style.css').read_text()
JS = (SRC / 'script.js').read_text()
EXTRA_CSS = ""  # всё оформление в src/style.css
CSS = CSS + EXTRA_CSS
# Стили живут отдельным файлом с хэшем содержимого в имени: страницы не таскают стили при каждом
# переходе, а .deploy/htaccess кэширует такой файл навсегда (immutable). Инлайн остаётся только
# в artifact.html — он собирается одним файлом для предпросмотра вне сайта.
CSS_FILE = 'main.' + hashlib.sha256(CSS.encode('utf-8')).hexdigest()[:10] + '.css'
# Шрифтовой CSS тоже с хэшем: text/css кэшируется на сутки, а старые имена шрифтов после
# чистки дублей исчезают — версия в имени избавляет от 404 у тех, у кого старый CSS в кэше.
FONTS_CSS = (ROOT / 'assets' / 'fonts.css').read_text()
FONTS_FILE = 'fonts.' + hashlib.sha256(FONTS_CSS.encode('utf-8')).hexdigest()[:10] + '.css'
# Картинки кэшируются браузером на 30 дней (см. .deploy/htaccess), а имена у них постоянные.
# Версия от имён и содержимого assets даёт новый адрес при любой замене файла,
# в том числе когда новый файл имеет тот же размер.
_asset_hash = hashlib.sha256()
_assets = sorted(((q.relative_to(ROOT / 'assets').as_posix(), q)
                  for q in (ROOT / 'assets').rglob('*') if q.is_file()), key=lambda item: item[0])
for _asset_name, _asset in _assets:
    _asset_hash.update(_asset_name.encode('utf-8'))
    _asset_hash.update(b'\0')
    _asset_hash.update(_asset.read_bytes())
    _asset_hash.update(b'\0')
ASSET_VER = _asset_hash.hexdigest()[:8]
_ASSET_RE = re.compile(r'((?:\.\./)?assets/[A-Za-z0-9_./-]+\.(?:webp|png|jpg|jpeg|svg))(?=["\s,)\\])')
def asset_urls(html):
    """К адресам картинок добавляется ?v=<версия>, чтобы кэш не показывал старый снимок."""
    return _ASSET_RE.sub(lambda m: m.group(1) + '?v=' + ASSET_VER, html)

FONTS_GOOGLE = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
                '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
                '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500&family=Onest:wght@400;600&display=swap">')
# favicon одним data-URI (тот же адрес — в 404.html): знаки SVG кодируются percent-ом, сырые пробелы
# в адресе дают ошибку W3C на каждой странице.
FAVICON_SVG = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><rect width='64' height='64' rx='14' fill='#e8dbbf'/>"
               "<text x='32' y='46' text-anchor='middle' font-family='Georgia,serif' font-weight='600' font-size='40' fill='#2a2118'>B</text></svg>")
FAVICON = '<link rel="icon" href="data:image/svg+xml,' + quote(FAVICON_SVG, safe="'=,/:") + '">'

def sec(name, lang='ru'):
    return (SRC / lang / f'{name}.html').read_text()

# ---------------- Русские страницы ----------------
# «Труды» собираются из src/ru/works.html (контентёр волны hub-pages). Пока файла нет,
# действует временный фолбэк волны: страница клеится из концертов и каталога нот.
WORKS_SECS = ['works'] if (SRC / 'ru' / 'works.html').exists() else ['concertos', 'scores']
PAGES = {  # файл: (секции, заголовок, описание)
    'index.html': (['hero', 'biography'],   # секция биографии живёт на витрине — её id-якоря ведут на index.html
                   'Blazhevich — Владислав Блажевич: тромбон, ноты, история',
                   'Владислав Блажевич (1881–1942): ноты, записи, биография, 13 концертов для тромбона, школы тромбона и признание в США.'),
    'works.html': (WORKS_SECS, 'Труды Блажевича — концерты, школы, этюды',
                   '13 концертов для тромбона, «Школа игры», этюды и ансамбли: каталог трудов Владислава Блажевича со ссылками на ноты.'),
    'listen.html': (['listen'], 'Слушать Блажевича — записи и видео',
                    'Аудиозаписи и видео произведений Владислава Блажевича.'),
    'schools.html': (['schools'], 'Школа и традиция — две школы русского тромбона',
                     'Московская и ленинградская школы тромбона и их досье: Москва, Петербург, американская линия.'),
    'about.html': (['about'], 'О проекте — Blazhevich',
                   'Источники, права на изображения и принципы работы сайта.'),
    'moscow.html': (['moscow'], 'Московская тромбоновая школа — Blazhevich',
                    'Московская школа тромбона: Витнебен, Борк, Блажевич, Щербинин и его ученики, гнесинская ветвь, ноты и записи.'),
    'leningrad.html': (['leningrad'], 'Ленинградская тромбоновая школа — Blazhevich',
                       'Петербургско-ленинградская школа тромбона: Тюрнер, Волков, Козлов, Венгловский, Квартет тромбонов филармонии, дискография.'),
    'shelf.html': (['shelf'], 'Полка тромбониста — Blazhevich',
                   'Что издано у Блажевича, где лежат ноты в открытом доступе и что охраняется: свои PDF с источником и ссылки на библиотеки.'),
    'memoirs.html': (['memoirs'], 'Мемуары и интервью — Blazhevich',
                     'Мемуары, интервью и очерки медников: трудности, подготовка губ, занятия, звук; Блажевич, Щербинин и Московская школа. Тексты с разбором, PDF и переводами.'),
    'support.html': (['support'], 'Поддержать проект — Blazhevich',
                     'Добровольные пожертвования на развитие сайта о Блажевиче: цель сбора, на что идут деньги и адреса в криптовалюте.'),
    'services.html': (['services'], 'Оркестровка по заказу — Blazhevich',
                      'Переложения и аранжировки по заказу для тромбонного хора, ансамбля меди и духового оркестра: партитура и партии.'),
    'us-schools.html': (['us-schools'], 'Американские школы тромбона — Blazhevich',
                        'Истмен и Ремингтон, Чикаго и Джейкобс, Curtis и Алесси, Northwestern: как устроены американские тромбоновые школы и чем они похожи на московскую и ленинградскую.'),
}
# реестр разделов (порядок 01–06): меню шапки, витрина и пейджер; третья колонка — подпись в списке разделов
HUB_RU = [('works', 'Труды', 'Каталог: 13 концертов, школы, этюды и ансамбли — со ссылками на ноты'),
          ('listen', 'Слушать', 'Записи и видео: как его музыка звучит сегодня'),
          ('biography', 'Биография', 'Москва, Большой театр, консерватория — по документам и источникам'),
          ('schools', 'Школа и традиция', 'Две школы русского тромбона и досье: Москва, Петербург, Америка'),
          ('memoirs', 'Мемуары', 'Мемуары, интервью и очерки медников: губы, занятия, звук, трудности; Блажевич, Щербинин, Московская школа'),
          ('about', 'О проекте', 'Источники, права на изображения и принципы работы')]
NAV_RU = [(i, t) for i, t, _ in HUB_RU]
# английские зеркала есть у всех страниц, кроме витрины (у неё — en/index.html)
from archive_info import EMAIL, MAIL, INFO, footer_links

EN_TWINS = {*INFO['ru'], 'works.html', 'listen.html', 'schools.html', 'about.html', 'shelf.html',
            'moscow.html', 'leningrad.html', 'us-schools.html', 'memoirs.html', 'support.html', 'services.html'}
# досье-подстраницы: крошка ведёт на родительский раздел, в меню подсвечен он же
PARENT_RU = {f: ('schools', 'Школа и традиция') for f in ('moscow.html', 'leningrad.html', 'us-schools.html')}
PARENT_RU['shelf.html'] = ('works', 'Труды')   # «Полка» — вход с «Трудов», в меню её нет
PARENT_RU['support.html'] = PARENT_RU['services.html'] = ('about', 'О проекте')   # пожертвования и услуги — вход с «О проекте»
PROJECT_PAGES = ('support.html', 'services.html')   # страницы о сайте и его авторе, не о Блажевиче: без его карточки в разметке
# английские досье: src/en/<имя>.html → en/<имя>.html (заголовок, описание)
EN_DOSSIERS = {
    'moscow.html': ('The Moscow trombone school — Blazhevich',
                    'The Moscow trombone school: Wittneben, Bork, Blazhevich, Shcherbinin and his pupils, the Gnesin branch, scores and recordings.'),
    'leningrad.html': ('The Leningrad trombone school — Blazhevich',
                       'The St. Petersburg–Leningrad trombone school: Türner, Volkov, Kozlov, Venglovsky, the Philharmonic Trombone Quartet, discography.'),
    'us-schools.html': ('American trombone schools — Blazhevich',
                        'Eastman and Remington, Chicago and Jacobs, Curtis and Alessi, New York and Northwestern: how American trombone schools are organised and how they compare with Moscow and Leningrad.'),
}
PAGE_OF_SECTION = {s: f for f, (ss, _, _) in PAGES.items() for s in ss}

def ids_in(html):
    return set(re.findall(r'\bid="([\w-]+)"', html))

def relink(html, page, id_page, old_map=None):
    """#id → нужная страница: якорь своей страницы остаётся, чужой становится page.html#id;
    старые якоря одностраничника (#scores, #usa, …) разводятся по словарю old."""
    here = ids_in(html)
    def fix(m):
        i = m.group(1)
        if i in here:
            return m.group(0)
        tgt = id_page.get(i)
        if tgt:
            if i == tgt[1] and tgt[0] != 'index.html':   # главная секция страницы → просто страница
                return f'href="{tgt[0]}"'
            return f'href="{tgt[0]}#{i}"'
        legacy = (old_map or {}).get(i)   # старые якоря одностраничника (#scores, #usa, …)
        return f'href="{legacy}"' if legacy else m.group(0)
    def fix_idx(m):
        pre, i = m.group(1), m.group(2)   # зашитые ссылки времён одностраничника: index.html#id и ../index.html#id
        if i in here:
            return f'href="{pre}#{i}"' if pre else m.group(0)
        tgt = id_page.get(i)
        if tgt:
            if i == tgt[1] and tgt[0] != 'index.html':
                return f'href="{pre}{tgt[0]}"'
            return f'href="{pre}{tgt[0]}#{i}"'
        legacy = (old_map or {}).get(i)
        return f'href="{pre}{legacy}"' if legacy else m.group(0)
    html = re.sub(r'href="#([\w-]+)"', fix, html)
    return re.sub(r'href="((?:\.\./)?)index\.html#([\w-]+)"', fix_idx, html)

DRAFT = '' if a.release else '<div class="draft">Предварительный просмотр · не опубликовано</div>\n'

def header(nav_html, lang_link, home, hero_page=False, skip_text='Перейти к содержимому'):
    bar_cls = ' class="on-hero"' if hero_page else ''   # витрина: шапка стоит под первым экраном
    # «Меню» — на всех страницах: на телефоне шапка в одну строку, разделы живут в поповере.
    # На витрине поповером служит меню первого экрана (#menu в hero), на внутренних — свой ниже.
    fab = '<button class="fab" type="button" popovertarget="menu">Меню</button>\n'
    pop = '' if hero_page else f'<nav id="menu" class="hero-menu" popover aria-label="Разделы">{nav_html}</nav>\n'
    return (f'<a class="skip" href="#main">{skip_text}</a>\n' + DRAFT
            + f'<header id="top-bar"{bar_cls}><div class="wrap bar">\n  <a href="{home}" class="brand" aria-label="Blazhevich — на главную">Blazhevich</a>\n'
            f'  {fab}<nav aria-label="Основная навигация">{nav_html}{lang_link}</nav>\n</div></header>\n' + pop)

# архивная виньетка в шапке раздела: декоративная (alt=""), источники снимков — в «О проекте»
VIGNETTE = {'works': 'v-conservatory-portico.webp', 'listen': 'v-bolshoi-colonnade.webp',
            'concertos': 'bolshoi-1905.webp', 'schools': 'conservatory-1940s.webp'}
# размеры файлов виньеток: с width/height браузер резервирует место до загрузки, вёрстка не прыгает
VIGNETTE_WH = {'v-conservatory-portico.webp': (420, 490), 'v-bolshoi-colonnade.webp': (470, 460),
               'conservatory-1940s.webp': (960, 600), 'bolshoi-1905.webp': (960, 600)}
def vignette(v, prefix=''):
    w, h = VIGNETTE_WH[v]
    return (f'<figure class="head-vignette" aria-hidden="true"><img src="{prefix}assets/{v}" alt="" '
            f'width="{w}" height="{h}" loading="lazy" decoding="async"></figure>')
# сцена во всю ширину с текстом поверх (assets/scene-*.webp делает tools/scenes/*.py)
SCENE = {'moscow', 'leningrad'}

def inner(h, crumb, href='index.html', prefix=''):
    """На внутренней странице заголовок секции становится h1 с «хлебной крошкой»."""
    sid = re.match(r'\s*<section id="([\w-]+)"', h)
    v = VIGNETTE.get(sid.group(1)) if sid else None
    fig = vignette(v, prefix) if v else ''
    cls = f' scene scene-{sid.group(1)}' if sid and sid.group(1) in SCENE else ''
    # url() во встроенном CSS считается от страницы: из папки en/ картинку сцены даём с префиксом
    sty = (f' style="--scene:url({prefix}assets/scene-{sid.group(1)}.webp);--scene-sm:url({prefix}assets/scene-{sid.group(1)}-960.webp)"'
           if cls and prefix else '')
    h = h.replace('<div class="section-head">',
                  f'<div class="section-head{cls}"{sty}><a class="crumb" href="{href}">← {crumb}</a>{fig}', 1)
    return re.sub(r'<h2>(.*?)</h2>', r'<h1 class="page-title">\1</h1>', h, count=1)

def heading_levels(html):
    """Действующее оглавление без скачков через уровень (решение владельца 23.11.2026). Теги не меняются — CSS завязан
    на h3/h4, — а заголовку, чей тег глубже своего места в оглавлении, добавляется aria-level="<место>": на внутренней
    странице h1 → h3 читается как 1 → 2. Роль heading у тега неявная, явный role="heading" валидатор считает лишним.
    Заголовок с вручную заданным role или aria-level не трогается."""
    stack = []
    def fix(m):
        tag, attrs = m.group(1), m.group(2)
        if re.search(r'\s(?:role|aria-level)=', attrs): return m.group(0)
        while stack and stack[-1] >= int(tag[1]): stack.pop()
        place = len(stack) + 1
        stack.append(int(tag[1]))
        return m.group(0) if place == int(tag[1]) else f'<{tag}{attrs} aria-level="{place}">'
    return re.sub(r'<(h[1-6])((?:\s[^>]*)?)>', fix, html)

def deco(h, prefix=''):
    """Раздел на общей странице: заголовок остаётся h2, справа — архивная виньетка."""
    sid = re.match(r'\s*<section id="([\w-]+)"', h)
    v = VIGNETTE.get(sid.group(1)) if sid else None
    if not v:
        return h
    fig = vignette(v, prefix)
    return re.sub(r'(<div class="section-head"[^>]*>)', lambda m: m.group(1) + fig, h, count=1)

DOSSIERS_RU = (('moscow.html', 'Московская школа', 'Очерк', 'Витнебен и Борк, Блажевич, Щербинин и его ученики'),
               ('leningrad.html', 'Ленинградская школа', 'Сборник', 'Тюрнер, Волков, Козлов, Венгловский; Квартет тромбонов филармонии'),
               ('us-schools.html', 'Американская линия', 'Досье', 'Райхман, Clef Studies и издания, связавшие русскую школу с США'))
DOSSIERS_EN = (('moscow.html', 'The Moscow school', 'Essay', 'Wittneben and Bork, Blazhevich, Shcherbinin and his pupils'),
               ('leningrad.html', 'The Leningrad school', 'Collection', 'Türner, Volkov, Kozlov, Venglovsky; the Philharmonic Trombone Quartet'),
               ('us-schools.html', 'The American line', 'Dossier', 'Raichman, the Clef Studies and the editions that linked the Russian school with the USA'))

def bio_school(lang, bio_html, sch_html):
    """Витрина (решение владельца 21–22.11.2026): биография во всю ширину листа — как на странице
    раздела; под ней компактная полоса «Школа и традиция»: вводка, три досье, вход в раздел."""
    ru = lang == 'ru'
    bio = re.sub(r'^\s*<section[^>]*>\s*<div class="wrap">(.*)</div>\s*</section>\s*$', r'\1', bio_html, flags=re.S)
    h2, eyebrow, lead = re.search(
        r'<div class="section-head"><h2>(.*?)</h2><div class="eyebrow">(.*?)</div><p>(.*?)</p>',
        sch_html, re.S).groups()
    cards = ''.join(f'    <a class="dossier-card" href="{f}"><span class="eyebrow">{k}</span><b>{t}</b><span>{d}</span><i aria-hidden="true">→</i></a>\n'
                    for f, t, k, d in (DOSSIERS_RU if ru else DOSSIERS_EN))
    if ru:
        bio_label, sec_label, more = 'Биография', 'Школа и традиция', 'Весь раздел «Школа и традиция»'
    else:
        bio_label, sec_label, more = 'Biography', 'The school and its lineage', 'The full section: the school and its lineage'
    return (f'<section id="biography" class="block bio-band" aria-label="{bio_label}"><div class="wrap">\n'
            f'{bio}</div></section>\n'
            f'<section class="block school-strip" aria-label="{sec_label}"><div class="wrap">\n'
            f'  <div class="section-head"><h2>{h2}</h2><div class="eyebrow">{eyebrow}</div><p>{lead}</p></div>\n'
            f'  <div class="dossiers-strip">\n{cards}  </div>\n'
            f'  <a class="school-more" href="schools.html">{more} <i aria-hidden="true">→</i></a>\n'
            f'</div></section>\n')

def pager(page_id, lang, prefix=''):
    """Пейджер разделельной страницы: ← предыдущий · все разделы · следующий → (порядок 01–05)."""
    ru = lang == 'ru'
    hub = HUB_RU if ru else EN_HUB
    idx = next((i for i, item in enumerate(hub) if item[0] == page_id), None)
    if idx is None:
        raise ValueError(f'Нет раздела {page_id!r} в хабе {lang}')
    T = ('Все разделы', 'Переход между разделами') if ru else ('All sections', 'Section navigation')
    href = {'biography': 'index.html#biography'}   # биография живёт на витрине, у неё нет своей страницы
    links = ''
    if idx > 0:
        p = hub[idx - 1]
        links += f'<a class="pg-way" rel="prev" href="{prefix}{href.get(p[0], p[0] + ".html")}">← {p[1]}</a>'
    links += f'<a class="pg-all" href="{prefix}index.html">{T[0]}</a>'
    if idx < len(hub) - 1:
        n_ = hub[idx + 1]
        links += f'<a class="pg-way" rel="next" href="{prefix}{href.get(n_[0], n_[0] + ".html")}">{n_[1]} →</a>'
    return f'<nav class="pager wrap" aria-label="{T[1]}">{links}</nav>\n'

# ---------------- База файлов (этап 1): реестр трудов и загрузки ----------------
FILES_BASE = ''   # адрес файлового сервера; пока пусто — пути files/… отдаются как есть
WORKS_REGISTRY_PATH = ROOT / 'data' / 'works.json'
WORKS_REGISTRY = json.loads(WORKS_REGISTRY_PATH.read_text(encoding='utf-8')) if WORKS_REGISTRY_PATH.exists() else []
WORK_TYPE = {'concert': ('Концерт', 'Concert'), 'school': ('Школа', 'School'), 'etudes': ('Этюды', 'Studies'),
             'ensemble': ('Ансамбль', 'Ensemble'), 'arrangement': ('Обработка', 'Arrangement')}

def validate_works(registry):
    """Реестр трудов не молча ломает страницу: битая запись падает сборкой с понятной ошибкой."""
    seen = set()
    for w in registry:
        wid = w.get('id', '')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', wid):
            raise SystemExit(f'data/works.json: bad id {wid!r} (нужен латинский slug)')
        if wid in seen:
            raise SystemExit(f'data/works.json: дублируется id {wid!r}')
        seen.add(wid)
        if not w.get('title'):
            raise SystemExit(f'data/works.json: у записи {wid!r} нет title')
        if w.get('type') not in WORK_TYPE:
            raise SystemExit(f'data/works.json: у записи {wid!r} тип {w.get("type")!r} не из WORK_TYPE')
        for field in ('notes_url', 'parts_url', 'audio_url'):
            url = w.get(field)
            if not url:
                continue
            if isinstance(url, list):
                urls = url
            else:
                urls = [url]
            for u in urls:
                if not (ROOT / u).exists():
                    raise SystemExit(f'data/works.json: {wid!r} указывает на {field}={u!r}, файла нет')
        if any(w.get(f) for f in ('notes_url', 'parts_url', 'audio_url')) and not w.get('origin'):
            raise SystemExit(f'data/works.json: у записи {wid!r} есть файлы, но нет origin (откуда файл)')
        if w.get('notes_url'):   # источник файла назван всегда: «что в открытом доступе — публикуй, с указанием источника»
            if not w.get('source_title'):
                raise SystemExit(f'data/works.json: у записи {wid!r} есть файл, но нет source_title (источник)')
            if w.get('source_url') and not w['source_url'].startswith('https://'):
                raise SystemExit(f'data/works.json: {wid!r}: source_url должен начинаться с https://')
            digest = hashlib.sha256((ROOT / w['notes_url']).read_bytes()).hexdigest()
            if w.get('sha256') != digest:
                raise SystemExit(f'data/works.json: {wid!r}: sha256 не совпадает с файлом {w["notes_url"]}')

SHELF_PATH = ROOT / 'data' / 'shelf.json'
SHELF = json.loads(SHELF_PATH.read_text(encoding='utf-8')) if SHELF_PATH.exists() else []   # внешнее: ссылками, без файла
SHELF_ORDER = {'schools': ('Школы', 'Schools', 'shelf-1'), 'etudes': ('Этюды и упражнения', 'Studies and exercises', 'shelf-2'),
               'ensembles': ('Ансамбли', 'Ensembles', 'shelf-3'), 'studies': ('Исследования', 'Research', 'shelf-2')}
WORKS_BY_ID = {w['id']: w for w in WORKS_REGISTRY}


def validate_shelf(items):
    seen = set()
    for it in items:
        iid = it.get('id', '')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', iid) or iid in seen or iid in WORKS_BY_ID:
            raise SystemExit(f'data/shelf.json: плохой или повторный id {iid!r}')
        seen.add(iid)
        if it.get('shelf') not in SHELF_ORDER or not it.get('title') or not it.get('title_en'):
            raise SystemExit(f'data/shelf.json: у записи {iid!r} нет shelf/title/title_en')
        if it.get('url') and not it['url'].startswith('https://'):
            raise SystemExit(f'data/shelf.json: {iid!r}: ссылка url должна начинаться с https://')
        if it.get('file') and it['file'] not in WORKS_BY_ID:
            raise SystemExit(f'data/shelf.json: {iid!r}: file={it["file"]!r} — такой записи в works.json нет')


validate_shelf(SHELF)

validate_works(WORKS_REGISTRY)

# ---------------- Реестр 13 концертов: data/concerts.json ----------------
# Таблица концертов на «Трудах» и разметка MusicComposition собираются отсюда; в src/ остаётся
# маркер <!--concert-rows-->. Каталожный ID (VB-01…VB-13) — внутренний ключ проекта: он идёт
# в identifier разметки и станет анкором постоянных ссылок и цитат (data/works.md).
CONCERTS_PATH = ROOT / 'data' / 'concerts.json'
CONCERTS = json.loads(CONCERTS_PATH.read_text(encoding='utf-8')) if CONCERTS_PATH.exists() else []
CONCERT_RECORDING = {'lambert': ('запись Ламберта', 'Lambert recording')}

def validate_concerts(registry):
    """Реестр концертов не молча ломает страницу: номер, каталожный ID и тексты проверяются сборкой."""
    seen_num, seen_id = set(), set()
    for c in registry:
        n = c.get('number')
        if not isinstance(n, int) or not 1 <= n <= 13 or n in seen_num:
            raise SystemExit(f'data/concerts.json: плохой или повторный number {n!r}')
        seen_num.add(n)
        cid = c.get('catalog_id', '')
        if not re.fullmatch(r'VB-\d{2}', cid) or cid in seen_id:
            raise SystemExit(f'data/concerts.json: плохой или повторный catalog_id {cid!r} (у № {n})')
        seen_id.add(cid)
        for field in ('key', 'key_en', 'date', 'date_en', 'summary', 'summary_en'):
            if not c.get(field):
                raise SystemExit(f'data/concerts.json: у концерта № {n} пусто поле {field}')
        unknown = set(c.get('recordings', [])) - set(CONCERT_RECORDING)
        if unknown:
            raise SystemExit(f'data/concerts.json: у концерта № {n} неизвестная запись {sorted(unknown)!r}')
    if seen_num != set(range(1, 14)):
        raise SystemExit('data/concerts.json: в реестре должны быть 13 концертов (№ 1–13)')

validate_concerts(CONCERTS)

def concerts_table_rows(lang):
    """Строки таблицы концертов: 4-я колонка — пояснение из реестра и чип записи, если она есть."""
    e = lambda t: html.escape(str(t), quote=False)
    ru = lang == 'ru'
    out = []
    for c in sorted(CONCERTS, key=lambda x: x['number']):
        key = c['key'] if ru else c['key_en']
        date = c['date'] if ru else c['date_en']
        cell = e(c['summary'] if ru else c['summary_en'])
        for rec in c.get('recordings', []):
            cell += f' <span class="chip">{e(CONCERT_RECORDING[rec][0 if ru else 1])}</span>'
        out.append(f'        <tr><td>{c["number"]}</td><td>{e(key)}</td><td>{e(date)}</td><td>{cell}</td></tr>')
    return '\n'.join(out)

def files_block(lang, prefix=''):
    """Блок «Файлы для скачивания» на странице «Труды»: рендерится из data/works.json."""
    rows = [w for w in WORKS_REGISTRY if w.get('notes_url') or w.get('audio_url')]
    if not rows:
        return ''
    ru = lang == 'ru'
    e = lambda t: html.escape(str(t), quote=True)
    T = (('Файлы для скачивания', 'Локальная база нот и аудио',
          'Выберите PDF и введите код из письма. Повторно подтверждать почту для каждого файла не нужно.',
          'Партитура (PDF)', 'Аудио', 'Источник файла', 'Источник',
          'Все файлы бесплатны. Если они пригодились —', 'поддержать проект', 'нужна музыка для своего состава — оркестровка по заказу') if ru else
         ('Downloads', 'The local score and audio base',
          'Choose a PDF and enter the code emailed to you. You won’t need a separate code for each file.',
          'Score (PDF)', 'Audio', 'File origin', 'Source',
          'Every file is free. If they were useful —', 'support the project',
          'need music for your own players — arranging on request'))
    items = ''
    for w in rows:
        kind = WORK_TYPE.get(w.get('type'), ('', ''))[0 if ru else 1]
        title = w.get('title') if ru else (w.get('title_en') or w.get('title', ''))
        note = w.get('comment') if ru else (w.get('comment_en') or w.get('comment', ''))
        origin = w.get('origin') if ru else (w.get('origin_en') or w.get('origin', ''))
        edition = w.get('edition') if ru else (w.get('edition_en') or w.get('edition', ''))
        source = w.get('source_title_en') if not ru and w.get('source_title_en') else w.get('source_title')
        source_html = (f'<a href="{e(w["source_url"])}">{e(source)}</a>' if w.get('source_url') else e(source)) if source else ''
        facts = ' · '.join(x for x in (edition, f'{w["pages"]} {"стр." if ru else "pp."}' if w.get('pages') else '') if x)
        year = f' <span class="tag">{e(w["year"])}</span>' if w.get('year') else ''
        links = ''
        if w.get('notes_url'):
            links += f'<a href="{e((FILES_BASE + w["notes_url"]) if FILES_BASE else (prefix + w["notes_url"]))}">{T[3]}</a>'
        if w.get('audio_url'):
            links += f'<a href="{e((FILES_BASE + w["audio_url"]) if FILES_BASE else (prefix + w["audio_url"]))}">{T[4]}</a>'
        items += (f'    <li class="file-row"><p class="file-name"><b>{e(title)}</b>'
                  + (f' <span class="tag">{e(kind)}</span>' if kind else '') + year + '</p>'
                  + (f'<p>{note}</p>' if note else '')
                  + (f'<p>{facts}</p>' if facts else '')
                  + (f'<p>{T[6]}: {source_html}</p>' if source_html else '')
                  + (f'<p>{T[5]}: {e(origin)}</p>' if origin else '')
                  + (f'<p class="file-links">{links}</p>' if links else '') + '</li>\n')
    return ('<section id="files" class="block files-block" aria-labelledby="files-title"><div class="wrap">\n'
            f'  <div class="section-head"><h2 id="files-title">{T[0]}</h2><div class="eyebrow">{T[1]}</div><p>{T[2]}</p></div>\n'
            f'  <ul class="files-list">\n{items}  </ul>\n'
            f'  <p class="files-support">{T[7]} <a href="support.html">{T[8]}</a> · <a href="services.html">{T[9]}</a>.</p>\n'
            '</div></section>\n')

def shelves_block(lang, prefix=''):
    """Полки каталога на «Трудах»: карточки из data/shelf.json (внешнее — ссылкой, свои записи реестра — файлом)."""
    ru = lang == 'ru'
    e = lambda x: html.escape(str(x), quote=True)
    pick = lambda it, k: it[k] if ru else (it.get(k + '_en') or it[k])
    out = '<div class="shelves" id="catalog">\n'
    for shelf, (t_ru, t_en, cls) in SHELF_ORDER.items():
        cards = ''
        for it in SHELF:
            if it['shelf'] != shelf:
                continue
            w = WORKS_BY_ID.get(it.get('file'))
            url = prefix + w['notes_url'] if w else it['url']
            cards += (f'        <article class="card" data-instrument="{e(pick(it, "instrument"))}" id="shelf-{it["id"]}">'
                      f'<h4>{e(pick(it, "title"))}</h4><div class="tag">{e(pick(it, "tag"))}</div><p>{e(pick(it, "description"))}</p>'
                      + (f'<a href="{e(url)}">{e(pick(it, "url_title"))}</a>' if url else '') + '</article>\n')
        if cards:
            out += (f'    <div class="shelf {cls}" id="shelf-cat-{shelf}"><h3 class="shelf-title">{t_ru if ru else t_en}</h3>\n'
                    f'      <div class="grid">\n{cards}      </div>\n    </div>\n')
    return out + '  </div>'

def link_concertos(h, lang, prefix=''):
    """В строку концерта таблицы ставится ссылка на свой PDF, если он есть в реестре."""
    for w in WORKS_REGISTRY:
        if w.get('number') and w.get('notes_url'):
            cell = re.compile(r'(<tr><td>%d</td>.*?)(</td></tr>)' % w['number'], re.S)
            label = f'PDF, {w["pages"]} стр.' if lang == 'ru' else f'PDF, {w["pages"]} pp.'
            h, n = cell.subn(lambda m: m.group(1) + f'<span class="chip"><a href="{prefix}{w["notes_url"]}">{label}</a></span>'
                             + m.group(2), h, count=1)
            if n != 1:
                raise SystemExit(f'works: в таблице концертов нет строки № {w["number"]} ({w["id"]})')
    return h

def work_render(h, lang, prefix=''):
    h = h.replace('<!--concert-rows-->', concerts_table_rows(lang))
    return link_concertos(h.replace('<!--catalog-->', shelves_block(lang, prefix)), lang, prefix)

def shelf_page(lang, prefix=''):
    """«Полка тромбониста»: что издано, где лежит файл, каков статус прав — таблицей из реестра и shelf.json."""
    ru = lang == 'ru'
    e = lambda x: html.escape(str(x), quote=True)
    pick = lambda it, k: it[k] if ru else (it.get(k + '_en') or it[k])
    if ru:
        title, eye = 'Полка тромбониста', 'Что издано и где лежит'
        lead = ('Блажевич умер в 1942 году, его музыка — общественное достояние. Свои файлы лежат на сайте, '
                'для каждого назван источник; остальное — ссылками на библиотеки и издателей. '
                'Переложения других авторов отмечены собственным статусом. Для PDF на этом сайте нужен код из письма.')
        heads = ('Что', 'Издание', 'Статус', 'Где взять')
        own, own_rights, ext, label = 'Файлы на сайте', 'Файл на сайте, общественное достояние', 'По ссылкам', 'Открыть PDF'
    else:
        title, eye = 'Trombonist’s shelf', 'What was published and where it lives'
        lead = ('Blazhevich died in 1942 and his music is in the public domain. Our own files are hosted here, '
                'each with its source named; everything else is given as links to libraries and publishers. '
                'Arrangements by other authors carry their own status. PDFs on this site require a code sent by email.')
        heads = ('What', 'Edition', 'Status', 'Where to get it')
        own, own_rights, ext, label = 'Files on this site', 'File on this site, public domain', 'By link', 'Open PDF'

    def table(rows):
        return ('<div class="table-scroll" tabindex="0" role="region" aria-label="' + e(title) + '"><table class="shelf-table">\n'
                '  <thead><tr>' + ''.join(f'<th scope="col">{e(x)}</th>' for x in heads) + '</tr></thead>\n  <tbody>\n'
                + rows + '  </tbody>\n</table></div>\n')

    rows = ''
    for w in WORKS_REGISTRY:
        if not w.get('notes_url'):
            continue
        source_title = w.get('source_title_en') if not ru and w.get('source_title_en') else w.get('source_title')
        src = (f'<a href="{e(w["source_url"])}">{e(source_title)}</a>' if w.get('source_url') else e(source_title))
        # статус прав по записи: своя запись реестра по умолчанию — общественное достояние, чужое переложение — rights
        rights = e(pick(w, 'rights')) if w.get('rights') else own_rights
        rows += (f'    <tr id="shelf-{w["id"]}"><td><b>{e(pick(w, "title"))}</b></td><td>{e(pick(w, "edition"))}</td>'
                 f'<td>{rights}</td><td><a href="{prefix}{w["notes_url"]}">{label}</a>&nbsp;· {src}</td></tr>\n')
    xrows = ''
    for it in SHELF:
        if not it.get('url') and not it.get('file'):   # карточка без издания и ссылки — на «Полке» не о чём сказать
            continue
        link = (f'<a href="{prefix}{WORKS_BY_ID[it["file"]]["notes_url"]}">{label}</a>' if it.get('file')
                else f'<a href="{e(it["url"])}">{e(pick(it, "url_title"))}</a>')
        xrows += (f'    <tr id="shelf-{it["id"]}"><td><b>{e(pick(it, "title"))}</b><br>{e(pick(it, "description"))}</td>'
                  f'<td>{e(pick(it, "edition"))}</td><td>{e(pick(it, "rights"))}</td><td>{link}</td></tr>\n')
    # секция «block», не «chapter»: grid главы зажимал .wrap в колонку 200px, таблица жила на своём min-width
    return ('<section id="shelf" class="block"><div class="wrap">\n  <div class="staff" aria-hidden="true"></div>\n'
            f'  <div class="section-head"><h2>{title}</h2><div class="eyebrow">{eye}</div><p>{lead}</p></div>\n'
            f'  <h3>{own}</h3>\n' + table(rows) + f'  <h3>{ext}</h3>\n' + table(xrows) + '</div></section>\n')

# ---------------- Поддержать проект и оркестровка по заказу (25.12.2026): страницы из data/ ----------------
from wallet_address import CHAINS as COIN_CHAINS, check as wallet_check

DONATE_PATH = ROOT / 'data' / 'donate.json'
SERVICES_PATH = ROOT / 'data' / 'services.json'
DONATE = json.loads(DONATE_PATH.read_text(encoding='utf-8')) if DONATE_PATH.exists() else None
SERVICES = json.loads(SERVICES_PATH.read_text(encoding='utf-8')) if SERVICES_PATH.exists() else None
EXPLORER = {'btc': 'https://mempool.space/address/', 'tron': 'https://tronscan.org/#/address/',
            'eth': 'https://etherscan.io/address/', 'ton': 'https://tonviewer.com/'}   # история поступлений открыта каждому


def _bilingual(row, fields, where):
    """У текстовых полей записи должны быть оба языка: английская страница не показывает русский текст."""
    for key in fields:
        if not str(row.get(key) or '').strip() or not str(row.get(key + '_en') or '').strip():
            raise SystemExit(f'{where}: пусто или нет {key} / {key}_en')


def validate_donate(d):
    """Страница принимает деньги: неверная запись останавливает сборку, а не выходит на сайт.
    Адрес проверяется форматом и контрольной суммой (wallet_address.py): перевод по опечатанному адресу не вернуть."""
    where = 'data/donate.json'
    if not isinstance(d, dict):
        raise SystemExit(f'{where}: ожидается объект')
    try:
        datetime.date.fromisoformat(d['updated'])
        goal, raised = float(d['goal']['amount']), float(d['collected']['amount'])
        datetime.date.fromisoformat(d['collected']['asof'])
    except (KeyError, TypeError, ValueError):
        raise SystemExit(f'{where}: нужны updated и collected.asof (даты ГГГГ-ММ-ДД), goal.amount и collected.amount (числа)')
    if not goal > 0 or raised < 0:
        raise SystemExit(f'{where}: цель сбора больше нуля, собранное — не отрицательное число')
    if not re.fullmatch(r'[A-Z]{3,8}', str(d['goal'].get('currency', ''))):
        raise SystemExit(f'{where}: goal.currency — код валюты заглавными буквами, например USDT')
    if not isinstance(d.get('published'), bool):
        raise SystemExit(f'{where}: published — true (реквизиты подтверждены) или false')
    _bilingual(d, ('lead', 'warning'), where)
    if not isinstance(d.get('coins'), list) or not d['coins']:
        raise SystemExit(f'{where}: coins — непустой список')
    ids = set()
    for coin in d['coins']:
        at = f'{where}: монета {coin.get("id")!r}' if isinstance(coin, dict) else f'{where}: запись coins'
        if not isinstance(coin, dict):
            raise SystemExit(f'{at}: ожидается объект')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', str(coin.get('id') or '')) or coin['id'] in ids:
            raise SystemExit(f'{at}: id из латиницы и цифр с дефисами, без повторов')
        ids.add(coin['id'])
        if coin.get('chain') not in COIN_CHAINS:
            raise SystemExit(f'{at}: chain — одна из {", ".join(COIN_CHAINS)}')
        problem = wallet_check(coin['chain'], coin.get('address'))
        if problem:
            raise SystemExit(f'{at}: {problem}')
        _bilingual(coin, ('name', 'network'), at)
        if coin.get('qr') and not (ROOT / coin['qr']).is_file():
            raise SystemExit(f'{at}: нет файла QR {coin["qr"]} (его делает tools/make_donate_qr.py)')
    items = d.get('items', [])
    if not isinstance(items, list) or not all(isinstance(it, dict) for it in items):
        raise SystemExit(f'{where}: items — список статей сметы')
    for item in items:
        at = f'{where}: статья сметы {item.get("id")!r}'
        _bilingual(item, ('title',), at)
        if item.get('note') or item.get('note_en'):
            _bilingual(item, ('note',), at)
        if item.get('amount') is not None:
            try:
                float(item['amount'])
            except (TypeError, ValueError):
                raise SystemExit(f'{at}: amount — число в валюте цели')


def validate_services(s):
    """Страница услуги: текст без одного из языков останавливает сборку."""
    where = 'data/services.json'
    for key in ('lead', 'price', 'provider', 'disclaimer', 'order_subject'):
        _bilingual(s, (key,), where)
    for key, fields in (('kinds', ('title', 'text')), ('steps', ('title', 'text')),
                        ('sources', ('text',)), ('deliverables', ('text',))):
        if not isinstance(s.get(key), list) or not s[key]:
            raise SystemExit(f'{where}: {key} — непустой список')
        for row in s[key]:
            _bilingual(row, fields, f'{where}: {key}')
    for key in ('order_lines', 'order_lines_en'):
        if not isinstance(s.get(key), list) or not s[key]:
            raise SystemExit(f'{where}: {key} — непустой список строк письма')


validate_donate(DONATE)
validate_services(SERVICES)

def _amount(value, ru):
    """Сумма без лишних нулей: 300; по-русски 1 500,5, по-английски 1,500.5."""
    text = f'{value:,.2f}'.rstrip('0').rstrip('.')
    return text.replace(',', ' ').replace('.', ',') if ru else text

def donate_page(lang, prefix=''):
    """«Поддержать проект»: цель, смета и адреса в криптовалюте — из data/donate.json. Цифры вносятся вручную,
    QR — свои файлы, чужих виджетов и скриптов нет (CSP их закрывает, сайт полностью статичен)."""
    ru = lang == 'ru'
    e = lambda x: html.escape(str(x), quote=True)
    pick = lambda row, k: row[k] if ru else row[k + '_en']
    d = DONATE
    if ru:
        title, eye = 'Поддержать проект', 'Сбор на развитие сайта'
        fund_h, spend_h, coin_h = 'Как идёт сбор', 'На что идут деньги', 'Криптовалюта'
        raised_w, of_w = 'Собрано', 'из'
        updated = 'Цифры вносятся вручную по данным кошельков; обновлено'
        draft = 'Черновик: адреса и цифры на этой странице ещё не подтверждены — не использовать для перевода.'
        qr_alt, copy_w, explorer_w = 'QR-код с адресом', 'Копировать адрес', 'Поступления в обозревателе цепочки'
    else:
        title, eye = 'Support the project', 'Fund for the site’s development'
        fund_h, spend_h, coin_h = 'How the fund stands', 'What the money pays for', 'Cryptocurrency'
        raised_w, of_w = 'Raised', 'of'
        updated = 'The figures are entered by hand from the wallet records; last update'
        draft = 'Draft: the addresses and figures on this page are not confirmed yet — do not use them to send money.'
        qr_alt, copy_w, explorer_w = 'QR code for the address', 'Copy address', 'Incoming transfers in the block explorer'
    unit = d['goal']['currency']
    goal, raised = _amount(d['goal']['amount'], ru), _amount(d['collected']['amount'], ru)
    summary = f'{raised_w} {raised} {of_w} {goal} {unit}'
    when = ru_date(d['collected']['asof']) if ru else en_date(d['collected']['asof'])
    items = ''.join(
        f'      <li><b>{e(pick(it, "title"))}</b>'
        + (f' <span>{e(_amount(it["amount"], ru))} {unit}</span>' if it.get('amount') is not None else '')
        + (f'<p>{e(pick(it, "note"))}</p>' if it.get('note') else '') + '</li>\n'
        for it in d.get('items', []))
    coins = ''
    for c in d['coins']:
        addr, explorer = c['address'], EXPLORER.get(c['chain'])
        coins += (f'      <li class="coin" id="coin-{e(c["id"])}"><h3>{e(pick(c, "name"))}</h3><p class="coin-net">{e(pick(c, "network"))}</p>\n'
                  + (f'        <img class="coin-qr" src="{prefix}{e(c["qr"])}" alt="{qr_alt} {e(pick(c, "name"))}: {e(addr)}" '
                     'width="168" height="168" loading="lazy" decoding="async">\n' if c.get('qr') else '')
                  + f'        <p class="coin-addr"><code>{e(addr)}</code></p>\n'
                    f'        <p class="coin-actions"><button type="button" class="copy" data-copy="{e(addr)}" aria-live="polite">{copy_w}</button></p>\n'
                  + (f'        <p class="coin-links"><a href="{explorer}{e(addr)}">{explorer_w}</a></p>\n' if explorer else '')
                  + '      </li>\n')
    return ('<section id="support" class="block project-page"><div class="wrap">\n  <div class="staff" aria-hidden="true"></div>\n'
            f'  <div class="section-head"><h2>{title}</h2><div class="eyebrow">{eye}</div><p>{e(pick(d, "lead"))}</p></div>\n'
            + (f'  <p class="draft-note">{draft}</p>\n' if not d['published'] else '')
            + '  <div class="fund">\n'
              f'    <h2>{fund_h}</h2>\n    <p class="fund-sum">{raised_w} <b>{raised}</b> {of_w} {goal} {unit}</p>\n'
              f'    <progress class="fund-bar" value="{min(d["collected"]["amount"], d["goal"]["amount"]):g}" '
              f'max="{d["goal"]["amount"]:g}">{summary}</progress>\n'
              f'    <p class="note">{updated}: {when}.</p>\n  </div>\n'
            + f'  <div class="fund-items">\n    <h2>{spend_h}</h2>\n    <ul>\n{items}    </ul>\n  </div>\n'
            + f'  <div class="coins-wrap">\n    <h2>{coin_h}</h2>\n    <p>{e(pick(d, "warning"))}</p>\n'
              f'    <ul class="coins">\n{coins}    </ul>\n  </div>\n'
            '</div></section>\n')

def services_page(lang, prefix=''):
    """«Оркестровка по заказу»: переложения и аранжировки для медных и духового оркестра — из data/services.json.
    Заявка — письмом на адрес проекта; приёма оплаты на сайте нет."""
    ru = lang == 'ru'
    e = lambda x: html.escape(str(x), quote=True)
    pick = lambda row, k: row[k] if ru else row[k + '_en']
    s = SERVICES
    if ru:
        title, eye = 'Оркестровка по заказу', 'Переложения и аранжировки для медных и духового оркестра'
        kinds_h, send_h, get_h = 'Что можно заказать', 'Что прислать', 'Что вы получите'
        order_h, price_h, about_h = 'Как заказать', 'Стоимость', 'Об этой странице'
        write, or_w = 'Написать о заказе', 'или письмо в свободной форме:'
    else:
        title, eye = 'Arranging on request', 'Transcriptions and arrangements for brass and wind band'
        kinds_h, send_h, get_h = 'What you can order', 'What to send', 'What you receive'
        order_h, price_h, about_h = 'How to order', 'Cost', 'About this page'
        write, or_w = 'Write about an order', 'or a message in your own words:'
    letter = '\n'.join(pick(s, 'order_lines'))
    mail = f'mailto:{EMAIL}?subject={quote(pick(s, "order_subject"))}&body={quote(letter)}'
    kinds = ''.join(f'      <div class="svc"><h3>{e(pick(k, "title"))}</h3><p>{e(pick(k, "text"))}</p></div>\n' for k in s['kinds'])
    bullets = lambda rows: ''.join(f'      <li>{e(pick(x, "text"))}</li>\n' for x in rows)
    steps = ''.join(f'      <li><h3>{e(pick(st, "title"))}</h3><p>{e(pick(st, "text"))}</p></li>\n' for st in s['steps'])
    return ('<section id="services" class="block project-page"><div class="wrap">\n  <div class="staff" aria-hidden="true"></div>\n'
            f'  <div class="section-head"><h2>{title}</h2><div class="eyebrow">{eye}</div><p>{e(pick(s, "lead"))}</p></div>\n'
            f'  <h2>{kinds_h}</h2>\n  <div class="svc-grid">\n{kinds}  </div>\n'
            f'  <div class="svc-cols">\n    <div>\n      <h2>{send_h}</h2>\n      <ul class="svc-list">\n{bullets(s["sources"])}      </ul>\n    </div>\n'
            f'    <div>\n      <h2>{get_h}</h2>\n      <ul class="svc-list">\n{bullets(s["deliverables"])}      </ul>\n    </div>\n  </div>\n'
            f'  <h2>{order_h}</h2>\n  <ol class="steps" role="list">\n{steps}  </ol>\n'
            f'  <div class="order">\n    <p><a class="btn btn-brass" href="{e(mail)}">{write}</a></p>\n    <p class="note">{or_w} {MAIL}</p>\n  </div>\n'
            f'  <h2>{price_h}</h2>\n  <p>{e(pick(s, "price"))}</p>\n'
            f'  <h2>{about_h}</h2>\n  <p>{e(pick(s, "provider"))} {e(pick(s, "disclaimer"))}</p>\n'
            '</div></section>\n')

def stub(target, title, lang):
    """Старый адрес раздела → раздел общей страницы."""
    return ('<!doctype html>\n'
            f'<html lang="{lang}">\n<head>\n<meta charset="utf-8">\n<meta name="robots" content="noindex,follow">\n'
            f'<meta http-equiv="refresh" content="0; url={target}">\n<title>{title}</title>\n</head>\n<body>\n'
            f'<p><a href="{target}">{title}</a></p>\n</body>\n</html>\n')

EN_WORDS = [('Перейти к содержимому', 'Skip to content'), ('Основная навигация', 'Main navigation'), ('на главную', 'home'),
            ('Предварительный просмотр · не опубликовано', 'Preview · not published'),
            ('Меню', 'Menu'), ('aria-label="Разделы"', 'aria-label="Sections"')]
def en_words(html):
    for ru, en_ in EN_WORDS:
        html = html.replace(ru, en_)
    return html

def site_footer(lang):
    """Подвал: имя и годы, разделы, досье школ, язык. Ссылки с адресом страницы — подвал общий для витрины, разделов и досье."""
    ru = lang == 'ru'
    nav = NAV_RU if ru else [(i, t) for i, t, _ in EN_HUB]

    def nav_href(i):
        pages = PAGES if ru else EN_PAGES
        if f'{i}.html' in pages or i == 'memoirs':   # настоящая страница раздела; английские «Мемуары» собраны из данных
            return f'{i}.html'
        return f'index.html#{i}'

    secs = ''.join(f'<li><a href="{nav_href(i)}">{t}</a></li>' for i, t in nav)
    T = (dict(who='Владислав Блажевич', about='Тромбонист, педагог, композитор. Независимый проект о его жизни, нотах и школе.',
              s='Разделы', d='Школы тромбона', m='Московская тромбоновая школа', l='Ленинградская тромбоновая школа', u='Американские школы',
              o='Язык', other='<a href="en/index.html" hreflang="en" lang="en">English version</a>',
              fine='Источники и права на изображения указаны в разделе <a href="about.html">«О проекте»</a>.', top='Наверх', nav='Подвал')
         if ru else
         dict(who='Vladislav Blazhevich', about='Trombonist, teacher, composer. An independent project about his life, scores and school.',
              s='Sections', d='Trombone schools', m='The Moscow trombone school', l='The Leningrad trombone school', u='American schools',
              o='Language', other='<a href="../index.html" hreflang="ru" lang="ru">Русская версия</a>',
              fine='Sources and image credits are listed under <a href="about.html">About</a>.', top='Back to top', nav='Footer'))
    return ('<footer><div class="wrap foot">\n'
            f'  <div class="foot-id"><a href="index.html" class="brand">Blazhevich</a><p class="foot-name">{T["who"]} <span>1881–1942</span></p><p>{T["about"]}</p></div>\n'
            f'  <div class="foot-col" role="navigation" aria-label="{T["nav"]}"><h2>{T["s"]}</h2><ul class="foot-secs">{secs}</ul></div>\n'
            f'  <div class="foot-col"><h2>{T["d"]}</h2><ul><li><a href="moscow.html">{T["m"]}</a></li><li><a href="leningrad.html">{T["l"]}</a></li><li><a href="us-schools.html">{T["u"]}</a></li></ul>'
            f'<h2>{T["o"]}</h2><ul><li>{T["other"]}</li></ul></div>\n'
            f'  <p class="foot-fine">{T["fine"]}<br>{footer_links(lang)}</p>\n'
            '</div></footer>\n')

# ---- типографика русских страниц ----
_NB = ' '
_SHORT = re.compile(r'(?<![\w-])(в|во|к|ко|с|со|о|об|у|и|а|на|по|из|за|от|до|не|ни|но) (?=\S)', re.I)
def typo(html):
    """Неразрывные пробелы в русском тексте: после коротких предлогов и союзов, после №, между инициалами,
    перед тире и между числом и словом «год/лет» — чтобы строка не кончалась на «в», «и», «№» или «1905». Теги не трогаются."""
    def fix(t):
        t = t.replace('№ ', '№' + _NB)
        t = re.sub(r'(?<![А-Яа-яЁё])([А-ЯЁ]\.) (?=[А-ЯЁ])', r'\1' + _NB, t)
        t = re.sub(r'(\d) (год[а-я]{0,2}|лет|г\.|гг\.)(?![а-яё])', r'\1' + _NB + r'\2', t)
        t = _SHORT.sub(lambda m: m.group(1) + _NB, t)
        return t.replace(' —', _NB + '—')
    return ''.join(x if x.startswith('<') else fix(x) for x in re.split(r'(<[^>]+>)', html))

FOOTER_RU = lambda: site_footer('ru')
FOOTER_EN = lambda: site_footer('en')

# ---------------- JSON-LD: разметка для поисковиков (только в публичной сборке, адреса абсолютные) ----------------
PERSON_SAME_AS = ['https://ru.wikipedia.org/wiki/Блажевич,_Владислав_Михайлович',
                  'https://en.wikipedia.org/wiki/Vladislav_Blazhevich',
                  'https://imslp.org/wiki/Category:Blazhevich,_Vladislav']
CRUMBS = {  # страница: цепочка «хлебных крошек» (подпись, адрес от корня сайта)
    'moscow.html': [('Главная', ''), ('Школа и традиция', 'schools.html'), ('Московская тромбоновая школа', 'moscow.html')],
    'leningrad.html': [('Главная', ''), ('Школа и традиция', 'schools.html'), ('Ленинградская тромбоновая школа', 'leningrad.html')],
    'us-schools.html': [('Главная', ''), ('Школа и традиция', 'schools.html'), ('Американские школы тромбона', 'us-schools.html')],
    'en/moscow.html': [('Home', 'en/'), ('The school and its lineage', 'en/schools.html'), ('The Moscow trombone school', 'en/moscow.html')],
    'en/leningrad.html': [('Home', 'en/'), ('The school and its lineage', 'en/schools.html'), ('The Leningrad trombone school', 'en/leningrad.html')],
    'en/us-schools.html': [('Home', 'en/'), ('The school and its lineage', 'en/schools.html'), ('American trombone schools', 'en/us-schools.html')],
    'support.html': [('Главная', ''), ('О проекте', 'about.html'), ('Поддержать проект', 'support.html')],
    'en/support.html': [('Home', 'en/'), ('About', 'en/about.html'), ('Support the project', 'en/support.html')],
    'services.html': [('Главная', ''), ('О проекте', 'about.html'), ('Оркестровка по заказу', 'services.html')],
    'en/services.html': [('Home', 'en/'), ('About', 'en/about.html'), ('Arranging on request', 'en/services.html')],
}

def jsonld(path, lang, url, title, desc):
    ru = lang == 'ru'
    person = {'@type': 'Person', '@id': f'{DOM}/#blazhevich',
              'name': 'Владислав Блажевич' if ru else 'Vladislav Blazhevich',
              'alternateName': ['Vladislav Blazhevich', 'Владислав Михайлович Блажевич'] if ru
                               else ['Владислав Блажевич', 'Владислав Михайлович Блажевич'],
              'birthDate': '1881-08-15', 'deathDate': '1942-04-10',
              'jobTitle': 'Тромбонист, педагог, композитор' if ru else 'Trombonist, teacher, composer',
              'sameAs': PERSON_SAME_AS}
    name = path.removeprefix('en/')
    kind = {'contact.html': 'ContactPage', 'about.html': 'AboutPage',
            'works.html': 'CollectionPage', 'listen.html': 'CollectionPage',
            'schools.html': 'CollectionPage', 'shelf.html': 'CollectionPage',
            'memoirs.html': 'CollectionPage'}.get(name, 'WebPage')
    wp = {'@type': kind, '@id': f'{url}#page', 'url': url, 'name': title, 'description': desc,
          'inLanguage': lang, 'isPartOf': {'@id': f'{DOM}/#website'}}
    g = [wp]
    # страницы ленты, текстов «Мемуаров», пожертвований и услуг — не о Блажевиче: его карточка в их разметке лишняя
    if not name.startswith(('news/', 'memoirs/')) and name not in INFO[lang] and name not in PROJECT_PAGES:
        wp['about'] = {'@id': person['@id']}
        g.append(person)
    if name == 'index.html':
        g.append({'@type': 'WebSite', '@id': f'{DOM}/#website', 'url': f'{DOM}/', 'name': 'Blazhevich',
                  'inLanguage': ['ru', 'en'], 'about': {'@id': person['@id']}})
    if name in ('index.html', 'contact.html'):
        contact = {'@type': 'ContactPoint', '@id': f'{DOM}/#contact', 'email': EMAIL,
                   'url': f'{DOM}/contact.html', 'contactType': 'Corrections and rights inquiries'}
        wp['mainEntity' if name == 'contact.html' else 'mentions'] = {'@id': contact['@id']}
        g.append(contact)
    if path in ('works.html', 'en/works.html'):   # список концертов живёт на странице «Трудов»
        items = []
        for c in sorted(CONCERTS, key=lambda x: x['number']):
            n = c['number']
            compose = {'@type': 'MusicComposition', '@id': f'{url}#concerto-{n}',
                       'identifier': {'@type': 'PropertyValue', 'propertyID': 'Blazhevich catalogue',
                                      'value': c['catalog_id']},
                       'name': f'Концерт № {n} для тромбона' if ru else f'Trombone Concerto No. {n}',
                       'composer': {'@id': person['@id']}, 'url': f'{url}#concertos'}
            key = c['key'] if ru else c['key_en']
            date = c['date'] if ru else c['date_en']
            if key != '—':
                compose['musicalKey'] = key
            if re.fullmatch(r'\d{4}', date):   # спорные даты («1926 или 1930-е») в разметку не идут
                compose['dateCreated'] = date
            # карточка IMSLP того же концерта — только если она уже записана в реестре трудов
            imslp = next((w['source_url'] for w in WORKS_REGISTRY
                          if w.get('number') == n and (w.get('source_url') or '').startswith('https://imslp.org/')), '')
            if imslp:
                compose['sameAs'] = imslp
            items.append({'@type': 'ListItem', 'position': n, 'item': compose})
        g.append({'@type': 'ItemList', '@id': f'{url}#concertos-list',
                  'name': '13 концертов для тромбона' if ru else 'The 13 trombone concertos',
                  'numberOfItems': len(items), 'itemListElement': items})
        wp['mainEntity'] = {'@id': f'{url}#concertos-list'}
    if path in CRUMBS:
        g.append({'@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': i, 'name': n_, 'item': f'{DOM}/{u}'} for i, (n_, u) in enumerate(CRUMBS[path], 1)]})
    data = json.dumps({'@context': 'https://schema.org', '@graph': g}, ensure_ascii=False, separators=(',', ':'))
    return '<script type="application/ld+json">' + data.replace('</', '<\\/') + '</script>'

# ---------------- «Лента»: дайджест новостей медных (docs/PLAN.md, этап «Лента») ----------------
# Выпуски лежат в data/news/ГГГГ-ММ-ДД.json, их пишет tools/news_agent.py. Пока выпусков нет,
# сборка ничего не добавляет: ни панели на главной, ни /news/, ни feed.xml.
NEWS_DIR = pathlib.Path(a.news_dir) if a.news_dir else ROOT / 'data' / 'news'
NEWS_MAX, NEWS_ARCHIVE, NEWS_FEED = 15, 90, 50
NEWS_INSTR = {'trombone': 'тромбон', 'trumpet': 'труба', 'horn': 'валторна', 'tuba': 'туба', 'euphonium': 'эуфониум',
              'cornet': 'корнет', 'flugelhorn': 'флюгельгорн', 'brass-band': 'брасс-бэнд'}
NEWS_KIND = {'competition': 'конкурс', 'vacancy': 'вакансия', 'premiere': 'премьера', 'appointment': 'назначение',
             'obituary': 'память', 'festival': 'фестиваль', 'album': 'альбом', 'masterclass': 'мастер-класс'}
# Английское зеркало ленты (решение владельца 16.12.2026): карточка идёт в /en/news/ только с готовым переводом —
# поля title_en и summary_en у позиции; без них выпуск на английской версии не показывается.
NEWS_INSTR_EN = {'trombone': 'trombone', 'trumpet': 'trumpet', 'horn': 'horn', 'tuba': 'tuba', 'euphonium': 'euphonium',
                 'cornet': 'cornet', 'flugelhorn': 'flugelhorn', 'brass-band': 'brass band'}
NEWS_KIND_EN = {'competition': 'competition', 'vacancy': 'vacancy', 'premiere': 'premiere', 'appointment': 'appointment',
                'obituary': 'in memoriam', 'festival': 'festival', 'album': 'album', 'masterclass': 'masterclass'}
_MONTHS = 'января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split()
_MONTHS_EN = 'January February March April May June July August September October November December'.split()
_esc = lambda t: html.escape(str(t), quote=True)
_weburl = lambda u: isinstance(u, str) and re.match(r'https?://[^\s"<>]+$', u) is not None

def ru_date(iso):
    d = datetime.date.fromisoformat(iso)
    return f'{d.day} {_MONTHS[d.month - 1]} {d.year}'

def en_date(iso):
    d = datetime.date.fromisoformat(iso)
    return f'{_MONTHS_EN[d.month - 1]} {d.day}, {d.year}'

def load_news():
    """Выпуски от нового к старому. Позиция без заголовка, ссылки на первоисточник или даты публикации в выпуск не идёт."""
    out = []
    for f in sorted(NEWS_DIR.glob('[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json'), reverse=True)[:NEWS_ARCHIVE]:
        d = json.loads(f.read_text(encoding='utf-8'))
        datetime.date.fromisoformat(f.stem)
        items = []
        for i in d.get('items', []):
            # Оригинал остаётся в data/news. Для карточки, метаданных и RSS выбираем один заголовок.
            title = i.get('title_ru') or (i.get('title') if i.get('lang', 'ru') == 'ru' else '')
            if title and title.strip() and _weburl(i.get('url')) and i.get('published'):
                items.append(dict(i, title=title.strip()))
        items.sort(key=lambda i: i['published'], reverse=True)          # свежие выше…
        items.sort(key=lambda i: float(i.get('score', 0)), reverse=True)   # …но главный порядок — по оценке (сортировка устойчивая)
        if items:
            out.append({'release': f.stem, 'items': items[:NEWS_MAX]})
    return out

def load_news_en(issues):
    """Английская лента: только позиции с готовым переводом (title_en и summary_en); выпуск без них в зеркало не идёт."""
    out = []
    for s in issues:
        items = []
        for i in s['items']:
            title, summary = (i.get('title_en') or '').strip(), (i.get('summary_en') or '').strip()
            if not title or not summary:
                continue
            url = i['url_en'] if _weburl(i.get('url_en')) else i['url']
            source = i.get('source_en') or i.get('source') or ''
            if not source or re.search('[А-Яа-яЁё]', source):
                source = urlsplit(url).hostname or 'Source'
            items.append(dict(i, title=title, summary=summary, source=source, url=url))
        if items:
            out.append({'release': s['release'], 'items': items})
    return out

def news_card(i, lang='ru', *, compact=False):
    ru = lang == 'ru'
    instr, kind = (NEWS_INSTR, NEWS_KIND) if ru else (NEWS_INSTR_EN, NEWS_KIND_EN)
    tags = [instr[t] for t in i.get('instruments', []) if t in instr] + [kind[t] for t in i.get('kinds', []) if t in kind]
    date = ru_date if ru else en_date
    ilang = i.get('lang', 'ru')
    more = ''.join(f'<a href="{_esc(c["url"])}" rel="noopener">{_esc(c.get("source", "ещё источник"))}</a>'
                   for c in i.get('cluster', []) if ru and _weburl(c.get('url')))
    # Решение владельца 15.12.2026: иностранные статьи переводятся полностью — перевод живёт в
    # body_ru (список абзацев) и показывается в карточке с указанием источника оригинала.
    body_ru = i.get('body_ru') or []
    if ru and body_ru:
        from_lang = {'en': 'с английского', 'de': 'с немецкого', 'fr': 'с французского',
                     'nl': 'с нидерландского'}.get(ilang) or f'с языка оригинала ({_esc(ilang)})'
        paras = ''.join(f'<p>{_esc(p)}</p>' for p in body_ru)
        orig = f'<a href="{_esc(i["url"])}" rel="noopener">{_esc(i.get("source") or i["title"])}</a>'
        body_html = (f'<div class="news-body" lang="ru">{paras}'
                     f'<p class="news-trans">Перевод {from_lang} — blazhevich.tech · оригинал: {orig}</p></div>')
        if compact or i.get('summary'):
            body_html = f'<details class="news-text"><summary>Читать перевод</summary>{body_html}</details>'
    else:
        body_html = ''
    return (f'<li class="news-item" data-agent-instruments="{_esc(" ".join(i.get("instruments", [])))}">'
            f'<p class="news-meta"><span class="news-source">{_esc(i.get("source", ""))}</span><time datetime="{_esc(i["published"])}">{date(i["published"])}</time></p>'
            f'<h3><a href="{_esc(i["url"])}" rel="noopener">{_esc(i["title"])}</a></h3>'
            + (f'<p class="news-sum">{_esc(i["summary"])}</p>' if i.get('summary') else '')
            + body_html
            + (f'<p class="news-tags">{"".join(f"<span>{t}</span>" for t in tags)}</p>' if tags else '')
            + (f'<p class="news-more">Об этом же: {more}</p>' if more else '') + '</li>')

def news_chips(items, lang='ru'):
    """Чипы фильтра по инструментам — только те, что есть в выпуске. Без JavaScript скрыты (фильтровать нечем)."""
    names = NEWS_INSTR if lang == 'ru' else NEWS_INSTR_EN
    have = [k for k in names if any(k in i.get('instruments', []) for i in items)]
    if len(have) < 2:
        return ''
    all_label = 'Все' if lang == 'ru' else 'All'
    return (f'<p class="news-chips" data-agent-chips hidden><button type="button" data-agent-filter="" aria-pressed="true">{all_label}</button>'
            + ''.join(f'<button type="button" data-agent-filter="{k}" aria-pressed="false">{names[k]}</button>' for k in have) + '</p>')

def news_panel(issues, lang='ru'):
    """Вся лента на главной, от свежего выпуска к старым, без сетевой подгрузки."""
    items = [item for issue in issues for item in issue['items']]
    ru = lang == 'ru'
    title = 'Лента' if ru else 'Feed'
    label = 'Новости медных духовых' if ru else 'Brass news'
    count = 'Заметок' if ru else 'Items'
    expand, collapse = ('Развернуть ленту', 'Свернуть ленту') if ru else ('Expand feed', 'Collapse feed')
    archive = 'Выпуски по датам' if ru else 'Browse issues by date'
    rss = '<a href="feed.xml">RSS</a>' if ru else ''
    return ('<section id="news" class="block news-panel" aria-labelledby="news-title"><div class="wrap">\n'
            f'  <div class="section-head"><h2 id="news-title">{title}</h2></div>\n'
            + news_chips(items, lang)
            + f'<div class="news-tools"><span>{count}: <output data-agent-count>{len(items)}</output></span>'
            f'<button type="button" data-agent-expand data-agent-collapse="{collapse}" aria-controls="news-stream" '
            f'aria-expanded="false" hidden>{expand}</button></div>\n'
            f'<ol class="news-list" id="news-stream" data-agent-list tabindex="0" aria-label="{label}">'
            + ''.join(news_card(i, lang, compact=True) for i in items) + '</ol>\n'
            f'  <p class="news-foot"><a href="news/#archive">{archive}</a>{rss}</p>\n'
            '</div></section>\n')

def news_page(issue, issues, permalink, lang='ru'):
    """Страница выпуска: /news/ (свежий, с архивом по дням) и /news/ГГГГ-ММ-ДД.html (постоянный адрес)."""
    cur = ' aria-current="page"'   # вне f-string-выражения: бэкслеш внутри выражения валиден только с Python 3.12
    if lang != 'ru':   # английское зеркало: те же классы, архив — только по переводённым выпускам, RSS один (русский)
        arch = ''.join(f'<li><a href="{i["release"]}.html"{cur if permalink and i is issue else ""}>'
                       f'<time datetime="{i["release"]}">{en_date(i["release"])}</time></a><span>{len(i["items"])}</span></li>' for i in issues)
        return ('<section id="news" class="block news-page"><div class="wrap">\n'
                '  <div class="section-head"><a class="crumb" href="../index.html">← Home</a>'
                f'<h1 class="page-title">Feed</h1><div class="eyebrow">Issue of <time datetime="{issue["release"]}">{en_date(issue["release"])}</time></div>'
                '<p>Brass news · <a href="#archive">Browse past issues</a></p></div>\n'
                + news_chips(issue['items'], 'en')
                + f'<ol class="news-list" data-agent-list data-agent-release="{issue["release"]}">' + ''.join(news_card(i, 'en') for i in issue['items']) + '</ol>\n'
                + f'  <div class="news-archive" id="archive"><h2>Archive by date</h2><ol>{arch}</ol></div>\n'
                '</div></section>\n')
    arch = ''.join(f'<li><a href="{i["release"]}.html"{cur if permalink and i is issue else ""}>'
                   f'<time datetime="{i["release"]}">{ru_date(i["release"])}</time></a><span>{len(i["items"])}</span></li>' for i in issues)
    return ('<section id="news" class="block news-page"><div class="wrap">\n'
            '  <div class="section-head"><a class="crumb" href="../index.html">← Главная</a>'
            f'<h1 class="page-title">Лента</h1><div class="eyebrow">Выпуск от <time datetime="{issue["release"]}">{ru_date(issue["release"])}</time></div>'
            '<p>Новости медных духовых · <a href="#archive">Архив выпусков</a></p></div>\n'
            + news_chips(issue['items'])
            + f'<ol class="news-list" data-agent-list data-agent-release="{issue["release"]}">' + ''.join(news_card(i) for i in issue['items']) + '</ol>\n'
            + f'  <div class="news-archive" id="archive"><h2>Архив по дням</h2><ol>{arch}</ol><p class="note"><a href="../feed.xml">RSS-лента</a></p></div>\n'
            '</div></section>\n')

def news_feed(issues):
    """RSS 2.0: последние позиции ленты. Адрес канала — домен публичной сборки (в черновике — основной домен проекта)."""
    from xml.sax.saxutils import escape
    from email.utils import format_datetime
    base = DOM or 'https://blazhevich.tech'
    rfc = lambda iso: format_datetime(datetime.datetime.fromisoformat(iso + 'T00:00:00+00:00'))
    rows = [(i, s['release']) for s in issues for i in s['items']][:NEWS_FEED]
    items = ''.join(
        f'  <item><title>{escape(i["title"])}</title><link>{escape(i["url"])}</link><guid isPermaLink="false">{escape(i.get("id") or i["url"])}</guid>'
        f'<pubDate>{rfc(i["published"])}</pubDate><source url="{escape(base)}/news/{rel}.html">{escape(i.get("source", ""))}</source>'
        + (f'<description>{escape(i.get("summary") or " ".join(i.get("body_ru") or []))}</description>'
           if (i.get('summary') or i.get('body_ru')) else '') + '</item>\n' for i, rel in rows)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n<channel>\n'
            f'  <title>Blazhevich — Лента: новости медных духовых</title>\n  <link>{base}/news/</link>\n'
            '  <description>Дайджест: тромбон, труба, валторна, туба, брасс-бэнды. Ссылки на первоисточники.</description>\n'
            f'  <language>ru</language>\n  <lastBuildDate>{rfc(issues[0]["release"])}</lastBuildDate>\n'
            f'  <atom:link href="{base}/feed.xml" rel="self" type="application/rss+xml"/>\n{items}</channel>\n</rss>\n')

NEWS = load_news()
NEWS_EN = load_news_en(NEWS)
NEWS_EN_TWINS = {'news/', 'news/index.html'} | {f'news/{s["release"]}.html' for s in NEWS_EN} if NEWS_EN else set()

# ---------------- «Мемуары»: мемуары, интервью и очерки медников — тексты, переводы и разбор ----------------
# Свод раздела (вступление, темы опыта, группы текстов) — data/memoirs/index.json, по файлу на текст — data/memoirs/<id>.json;
# файлы — memoirs/<id>.pdf (оригинал) и memoirs/<id>-ru.pdf (русский перевод). Папка уходит в сборку как есть: files/ для них
# не годится — там каждый PDF закрывается access.php (закрытая библиотека нот). Описание полей — data/memoirs.md.
MEMOIRS_DIR = ROOT / 'data' / 'memoirs'
MEMOIRS_FILES = ROOT / 'memoirs'
MEMOIR_ID = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
MEMOIR_KIND = {'memoirs': ('мемуары', 'memoirs'), 'interview': ('интервью', 'interview'), 'essay': ('очерк', 'essay'),
               'biography': ('биография', 'biography'), 'article': ('статья', 'article'), 'book': ('книга', 'book'),
               'roundtable': ('круглый стол', 'round table')}
# Разделы опыта на странице текста; первые пять — темы витрины раздела, в порядке задачи владельца 25.12.2026.
MEMOIR_SECTION = {'difficulties': ('Трудности и как с ними справлялись', 'Hardships and how they coped'),
                  'lips': ('Подготовка губ, амбушюр и дыхание', 'Lips, embouchure and breathing'),
                  'practice': ('Занятия', 'Practice'),
                  'sound': ('Звук и мощь', 'Sound and power'),
                  'school': ('Школа и педагогика', 'School and teaching'),
                  'orchestra': ('Оркестр и быт', 'Orchestra and everyday life')}
MEMOIR_LANG = {'ru': ('русский', 'Russian'), 'en': ('английский', 'English'), 'fr': ('французский', 'French'),
               'de': ('немецкий', 'German')}
MEMOIR_FROM = {'ru': 'с русского', 'en': 'с английского', 'fr': 'с французского', 'de': 'с немецкого'}
MEMOIR_SHOWN = 12   # сколько пунктов темы видно на витрине; остальные — под «Ещё N текстов»
_txt = lambda t: html.escape(str(t), quote=False)   # в тексте страниц кавычки остаются типографскими
CYRILLIC = re.compile('[А-Яа-яЁё]')

def validate_memoirs(index, entries):
    """Данные раздела: оба языка у каждого текста, английский без кириллицы, файлы на месте и все заняты."""
    def bad(msg):
        raise SystemExit(f'data/memoirs: {msg}')
    for key in ('title', 'eyebrow', 'lead', 'rights'):
        if not all(isinstance(index.get(key), dict) and str(index[key].get(l, '')).strip() for l in ('ru', 'en')):
            bad(f'index.json: поле {key} нужно на обоих языках')
    groups, themes = index.get('groups', []), index.get('themes', [])
    ids = [e.get('id') for e in entries]
    listed = [i for g in groups for i in g.get('order', [])]
    if not ids or len(set(ids)) != len(ids) or sorted(listed) != sorted(ids):
        bad('каждый текст должен входить в order ровно одной группы')
    for what, items in (('группа', groups), ('тема', themes)):
        if len({i.get('id') for i in items}) != len(items):
            bad(f'повторяющийся id {what}ы')
        for item in items:
            if not all(isinstance(item.get(l), dict) and str(item[l].get('title', '')).strip() for l in ('ru', 'en')):
                bad(f'{what} {item.get("id")!r}: нет названия на обоих языках')
    for t in themes:
        if t.get('id') not in MEMOIR_SECTION or any(i not in ids for i in t.get('order', []) + t.get('skip', [])):
            bad(f'тема {t.get("id")!r}: id не из разделов опыта или ведёт на неизвестный текст')
    files = {p.name for p in MEMOIRS_FILES.iterdir() if p.is_file()} if MEMOIRS_FILES.is_dir() else set()
    used = set()
    for e in entries:
        where = f'текст {e.get("id")!r}'
        if not isinstance(e.get('id'), str) or not MEMOIR_ID.fullmatch(e['id']):
            bad(f'{where}: id из латинских букв, цифр и дефисов')
        if e.get('kind') not in MEMOIR_KIND or e.get('lang') not in MEMOIR_LANG or not isinstance(e.get('year'), str):
            bad(f'{where}: kind и lang — из словарей сборщика, year — строка')
        for key in ('orig', 'tr'):
            f = e.get(key)
            if f is None and key == 'tr':
                continue
            tail = '' if key == 'orig' else '-ru'
            if not isinstance(f, dict) or f.get('file') != f'{e["id"]}{tail}.pdf' or not isinstance(f.get('pages'), int):
                bad(f'{where}: файл {key} — {{file: {e["id"]}{tail}.pdf, pages: число}}')
            used.add(f['file'])
        for s in e.get('sources', []):
            if not _weburl(s.get('url')) or not isinstance(s.get('label'), dict) \
                    or not all(isinstance(s['label'].get(l), str) for l in ('ru', 'en')):
                bad(f'{where}: источник — {{url, label: {{ru, en}}}}')
        for l in ('ru', 'en'):
            d = e.get(l)
            if not isinstance(d, dict):
                bad(f'{where}: нет текста на {l}')
            if l == 'en' and CYRILLIC.search(json.dumps(d, ensure_ascii=False)):
                bad(f'{where}: кириллица в английском тексте')
            if any(not isinstance(d.get(k), str) for k in ('title', 'short', 'author', 'subject', 'lead')) \
                    or not all(d[k].strip() for k in ('title', 'short', 'lead')):
                bad(f'{where}.{l}: нужны строки title, short, lead (author и subject могут быть пустыми)')
            about, exp = d.get('about'), d.get('experience')
            if not isinstance(about, list) or not about or not all(isinstance(p, str) and p.strip() for p in about):
                bad(f'{where}.{l}: about — непустой список абзацев')
            if not isinstance(exp, dict) or any(k not in MEMOIR_SECTION or not isinstance(v, list) or not v
                                                or not all(isinstance(p, str) and p.strip() for p in v) for k, v in exp.items()):
                bad(f'{where}.{l}: experience — словарь «раздел опыта → непустой список абзацев»')
            quotes, points = d.get('quotes', []), d.get('points', {})
            if not isinstance(quotes, list) or any(not isinstance(q, dict) or not str(q.get('text', '')).strip()
                                                   or not all(isinstance(q.get(k, ''), str) for k in ('who', 'where')) for q in quotes):
                bad(f'{where}.{l}: quotes — список {{text, who, where}}')
            if not isinstance(points, dict) or any(k not in MEMOIR_SECTION or not isinstance(v, str) for k, v in points.items()):
                bad(f'{where}.{l}: points — словарь «раздел опыта → предложение»')
    if files - used:
        bad(f'в memoirs/ файлы вне данных: {", ".join(sorted(files - used))}')

def load_memoirs():
    """Записи в порядке каталога: группы index.json задают порядок, порядок файлов внутри группы — её order."""
    if not MEMOIRS_DIR.is_dir():
        raise SystemExit('Нет data/memoirs/: раздел «Мемуары» собран из данных')
    index = json.loads((MEMOIRS_DIR / 'index.json').read_text(encoding='utf-8'))
    entries = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(MEMOIRS_DIR.glob('*.json')) if p.name != 'index.json']
    validate_memoirs(index, entries)
    by_id = {e['id']: e for e in entries}
    return index, [by_id[i] for g in index['groups'] for i in g['order']]

def _plural(n, forms):
    """Три формы слова по числу: 1 текст, 2 текста, 5 текстов."""
    if n % 10 == 0 or n % 10 > 4 or 12 <= n % 100 <= 14:
        return forms[2]
    return forms[0 if n % 10 == 1 else 1]

def _paras(items):
    return ''.join(f'<p>{_txt(p)}</p>' for p in items)

def memoirs_hub(lang):
    """Витрина раздела: темы опыта (кто что говорит — ссылками на разборы) и каталог текстов по группам."""
    ru = lang == 'ru'
    loc = lambda d: d[lang]
    T = (dict(toc='По странице', themes='Опыт музыкантов по темам', catalogue='Каталог текстов', texts=('текст', 'текста', 'текстов'),
              files=('файл', 'файла', 'файлов'), orig='оригинал', tr=', русский перевод', write='Написать сайту') if ru else
         dict(toc='On this page', themes='Players’ experience by theme', catalogue='Catalogue of texts', texts=('texts',) * 3,
              files=('files',) * 3, orig='original', tr=', Russian translation', write='Write to the site', more='more texts'))
    themes, groups = MEMOIRS_INDEX['themes'], MEMOIRS_INDEX['groups']
    by_id = {e['id']: e for e in MEMOIRS}
    toc = ''.join(f'<li><a href="#{t["id"]}"><span>{n:02d}.</span> {_txt(loc(t)["title"])}</a></li>' for n, t in enumerate(themes, 1)) \
        + f'<li><a href="#catalogue"><span>{len(themes) + 1:02d}.</span> {T["catalogue"]}</a></li>'
    blocks = ''
    for t in themes:
        point = lambda i: loc(by_id[i])['points'].get(t['id'], '').strip()   # отобранные по порядку темы, затем — остальные в порядке каталога
        skip = set(t.get('skip', []))                                      # skip — пункт к теме не относится, в витрине не показываем
        ids = [i for i in t['order'] if point(i)] + [i for i in by_id if point(i) and i not in t['order'] and i not in skip]
        items = lambda seq: ''.join(f'<li><a href="memoirs/{i}.html"><b>{_txt(loc(by_id[i])["short"])}</b></a> — {_txt(point(i))}</li>'
                                    for i in seq)
        more = ids[MEMOIR_SHOWN:]
        blocks += ('<article class="memoir-theme" id="{}"><h3>{}</h3>{}<ul class="memoir-points">{}</ul>'.format(
            t['id'], _txt(loc(t)['title']), _paras(loc(t)['text']), items(ids[:MEMOIR_SHOWN]))
            + (f'<details class="memoir-more"><summary>{len(more)} {_plural(len(more), T["texts"]) if ru else T["more"]}</summary>'
               f'<ul class="memoir-points">{items(more)}</ul></details>' if more else '') + '</article>\n')
    def row(e):
        d = loc(e)
        meta = ' · '.join(x for x in (MEMOIR_KIND[e['kind']][0 if ru else 1], d['author'], e['year'],
                                      'PDF: ' + T['orig'] + (T['tr'] if 'tr' in e else '')) if x)
        return (f'<li class="memoir-row"><h4><a href="memoirs/{e["id"]}.html">{_txt(d["title"])}</a></h4>'
                f'<p class="memoir-meta">{_txt(meta)}</p><p>{_txt(d["lead"])}</p></li>\n')
    catalogue = ''.join(
        '<section class="memoir-group" id="g-{}"><h3>{}</h3>{}<ol class="memoir-index">{}</ol></section>\n'.format(
            g['id'], _txt(loc(g)['title']), _paras(loc(g).get('text', [])),
            ''.join('    ' + row(by_id[i]) for i in g['order']))
        for g in groups)
    n_files = sum(1 + ('tr' in e) for e in MEMOIRS)
    head = MEMOIRS_INDEX
    return ('<section id="memoirs" class="block memoirs-hub"><div class="wrap">\n'
            f'  <div class="section-head"><h2>{_txt(head["title"][lang])}</h2><div class="eyebrow">{_txt(head["eyebrow"][lang])}</div>'
            f'<p>{_txt(head["lead"][lang])}</p><nav class="dossier-toc memoir-toc" aria-label="{T["toc"]}"><ol>{toc}</ol></nav></div>\n'
            f'  <h2 id="themes">{T["themes"]}</h2>\n  <div class="memoir-themes">\n  {blocks}  </div>\n'
            f'  <h2 id="catalogue">{T["catalogue"]}</h2>\n'
            f'  <p class="note memoir-count">{len(MEMOIRS)} {_plural(len(MEMOIRS), T["texts"])}, '
            f'{n_files} {_plural(n_files, T["files"])}</p>\n'
            f'  <div class="memoir-groups">\n{catalogue}  </div>\n'
            f'  <p class="note memoir-rights">{_txt(head["rights"][lang])} '
            f'<a href="contact.html">{T["write"]}</a></p>\n</div></section>\n')   # обе витрины лежат рядом со своей страницей контактов

def memoir_page(entry, lang, prefix=''):
    """Страница текста: о чём он, опыт музыканта по разделам, дословные цитаты, файлы и первоисточник."""
    ru = lang == 'ru'
    d = entry[lang]
    T = (dict(about='О чём этот текст', experience='Опыт музыканта', quotes='Дословно', read='Читать', orig='Оригинал',
              tr='Русский перевод', open='Открыть PDF', pages='стр.', toc='По странице') if ru else
         dict(about='What this text is about', experience='The player’s experience', quotes='In their own words', read='Read',
              orig='Original', tr='Russian translation', open='Open PDF', pages='pp.', toc='On this page'))
    group = next(g for g in MEMOIRS_INDEX['groups'] if entry['id'] in g['order'])
    meta = ' · '.join(x for x in (d['author'], d['subject'], entry['year']) if x)
    sections = [(k, title, d['experience'][k]) for k, title in ((k, v[0 if ru else 1]) for k, v in MEMOIR_SECTION.items())
                if d['experience'].get(k)]
    toc = [('about', T['about']), ('experience', T['experience'])] + ([('quotes', T['quotes'])] if d['quotes'] else []) + [('read', T['read'])]
    toc = ''.join(f'<li><a href="#{i}"><span>{n:02d}.</span> {t}</a></li>' for n, (i, t) in enumerate(toc, 1))
    quote = lambda q: ('«' if ru else '“') + _txt(q['text']) + ('»' if ru else '”')
    who = lambda q: _txt(' · '.join(x for x in (q.get('who', ''), q.get('where', '')) if x))
    o = entry['orig']
    rows = [f'<li class="file-row"><p class="file-name"><b>{T["orig"]}</b><span class="note">PDF · {o["pages"]} {T["pages"]}</span></p>'
            f'<p class="file-links"><a href="{prefix}memoirs/{o["file"]}">{T["open"]}</a>'
            + ''.join(f'<a href="{_esc(s["url"])}" rel="noopener">{_txt(s["label"][lang])}</a>' for s in entry.get('sources', []))
            + '</p></li>']
    tr = entry.get('tr')
    if tr:
        made = f'Перевод {MEMOIR_FROM.get(tr.get("from", entry["lang"]), "с языка оригинала")} — blazhevich.tech' if ru \
            else f'Translated from {MEMOIR_LANG[tr.get("from", entry["lang"])][1].lower()} by blazhevich.tech'
        rows.append(f'<li class="file-row"><p class="file-name"><b>{T["tr"]}</b><span class="note">PDF · {tr["pages"]} {T["pages"]} · {made}</span></p>'
                    f'<p class="file-links"><a href="{prefix}memoirs/{tr["file"]}">{T["open"]}</a></p></li>')
    head = (f'  <div class="section-head"><h2>{_txt(d["title"])}</h2>'
            f'<div class="eyebrow">{_txt(group[lang]["title"])} · {MEMOIR_KIND[entry["kind"]][0 if ru else 1]}</div>'
            + (f'<p class="memoir-meta">{_txt(meta)}</p>' if meta else '')
            + f'<p>{_txt(d["lead"])}</p><nav class="dossier-toc" aria-label="{T["toc"]}"><ol>{toc}</ol></nav></div>\n')
    return ('<section id="memoir" class="block memoir-page"><div class="wrap">\n' + head
            + f'  <h2 id="about">{T["about"]}</h2>\n  <div class="memoir-text">{_paras(d["about"])}</div>\n'
            + (f'  <h2 id="experience">{T["experience"]}</h2>\n  <div class="memoir-facts">\n'
               + ''.join(f'    <div id="{k}"><h3>{title}</h3>{_paras(paras)}</div>\n' for k, title, paras in sections) + '  </div>\n'
               if sections else '')
            + (f'  <h2 id="quotes">{T["quotes"]}</h2>\n'
               + ''.join(f'  <blockquote class="quote"><p>{quote(q)}</p>' + (f'<footer>{who(q)}</footer>' if who(q) else '') + '</blockquote>\n'
                         for q in d['quotes']) if d['quotes'] else '')
            + f'  <h2 id="read">{T["read"]}</h2>\n  <ul class="files-list">\n' + ''.join('    ' + r + '\n' for r in rows)
            + '  </ul>\n</div></section>\n')

def memoir_pager(entry, lang, prefix=''):
    """← предыдущий текст · все тексты · следующий → в порядке каталога."""
    ru = lang == 'ru'
    n = next(i for i, e in enumerate(MEMOIRS) if e['id'] == entry['id'])
    short = lambda e: e[lang]['short']
    links = (f'<a class="pg-way" rel="prev" href="{prefix}memoirs/{MEMOIRS[n - 1]["id"]}.html">← {_txt(short(MEMOIRS[n - 1]))}</a>' if n else '') \
        + f'<a class="pg-all" href="{prefix}memoirs.html">{"Все тексты" if ru else "All texts"}</a>' \
        + (f'<a class="pg-way" rel="next" href="{prefix}memoirs/{MEMOIRS[n + 1]["id"]}.html">{_txt(short(MEMOIRS[n + 1]))} →</a>'
           if n < len(MEMOIRS) - 1 else '')
    return f'<nav class="pager wrap" aria-label="{"Соседние тексты" if ru else "Neighbouring texts"}">{links}</nav>\n'

MEMOIRS_INDEX, MEMOIRS = load_memoirs()
MEMOIR_TWINS = {f'memoirs/{e["id"]}.html' for e in MEMOIRS}   # языковые пары страниц текстов: hreflang и sitemap
for e in MEMOIRS:   # хлебные крошки страниц текстов — в JSON-LD
    CRUMBS[f'memoirs/{e["id"]}.html'] = [('Главная', ''), ('Мемуары и интервью', 'memoirs.html'), (e['ru']['title'], f'memoirs/{e["id"]}.html')]
    CRUMBS[f'en/memoirs/{e["id"]}.html'] = [('Home', 'en/'), ('Memoirs and interviews', 'en/memoirs.html'),
                                             (e['en']['title'], f'en/memoirs/{e["id"]}.html')]

# OG-картинки под страницы: файл делает tools/media/make_og.py, результат коммитится.
# Страницы без своей картинки (витрина, лента) и EN-зеркала берут общую или картинку своей RU-страницы.
OG_DEFAULT = ('og-image.jpg', 'Владислав Блажевич с тромбоном перед Большим залом консерватории и Большим театром',
              'Vladislav Blazhevich with his trombone in front of the Great Hall of the Moscow Conservatory and the Bolshoi Theatre')
OG = {
    'works.html':      ('og-works.jpg', 'Большой зал Московской консерватории, архивная виньетка сайта', 'The Great Hall of the Moscow Conservatory, the site’s archival vignette'),
    'listen.html':     ('og-listen.jpg', 'Колоннада Большого театра, архивная виньетка сайта', 'The colonnade of the Bolshoi Theatre, the site’s archival vignette'),
    'schools.html':    ('og-schools.jpg', 'Московская консерватория, 1940-е годы', 'The Moscow Conservatory in the 1940s'),
    'about.html':      ('og-about.jpg', 'Большой театр, 1905 год', 'The Bolshoi Theatre, 1905'),
    'shelf.html':      ('og-works.jpg', 'Большой зал Московской консерватории, архивная виньетка сайта', 'The Great Hall of the Moscow Conservatory, the site’s archival vignette'),
    'moscow.html':     ('og-moscow.jpg', 'Большой зал Московской консерватории', 'The Great Hall of the Moscow Conservatory'),
    'leningrad.html':  ('og-leningrad.jpg', 'Здание Петербургской консерватории на Театральной площади', 'The St. Petersburg Conservatory on Theatre Square'),
    'us-schools.html': ('og-us-schools.jpg', 'Истменская школа музыки в Рочестере', 'The Eastman School of Music in Rochester'),
    'support.html':    ('og-about.jpg', 'Большой театр, 1905 год', 'The Bolshoi Theatre, 1905'),
    'services.html':   ('og-about.jpg', 'Большой театр, 1905 год', 'The Bolshoi Theatre, 1905'),
}

def head(title, desc, path, lang, prefix, fonts):
    url = f'{DOM}/{path}'.replace('/index.html', '/') if DOM else ''
    og_file, alt_ru, alt_en = OG.get(path.removeprefix('en/'), OG_DEFAULT)
    alt = alt_ru if lang == 'ru' else alt_en
    img = f'{DOM}/assets/{og_file}' if DOM else f'{prefix}assets/{og_file}'
    m = [f'<title>{title}</title>',
         f'<meta name="description" content="{desc}">',
         f'<meta name="robots" content="{"index,follow" if a.release else "noindex,nofollow"}">',
         '<meta name="theme-color" content="#e8dbbf">', FAVICON,
         f'<link rel="apple-touch-icon" href="{prefix}assets/apple-touch-icon.png">',
         '<meta property="og:type" content="website">',
         f'<meta property="og:locale" content="{"ru_RU" if lang == "ru" else "en_US"}">',
         '<meta property="og:site_name" content="Blazhevich">',
         f'<meta property="og:title" content="{title}">',
         f'<meta property="og:description" content="{desc}">',
         f'<meta property="og:image" content="{img}">',
         f'<meta property="og:image:alt" content="{alt}">',
         '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">',
         '<meta name="twitter:card" content="summary_large_image">',
         f'<meta name="twitter:image" content="{img}">',
         f'<meta name="twitter:image:alt" content="{alt}">']
    if DOM:
        m += [f'<link rel="canonical" href="{url}">', f'<meta property="og:url" content="{url}">']
        if path in ('index.html', 'en/index.html'):   # языковые пары: общая страница и два досье
            m += [f'<link rel="alternate" hreflang="ru" href="{DOM}/">',
                  f'<link rel="alternate" hreflang="en" href="{DOM}/en/">',
                  f'<link rel="alternate" hreflang="x-default" href="{DOM}/">']
        elif path.removeprefix('en/') in EN_TWINS or path.removeprefix('en/') in NEWS_EN_TWINS \
                or path.removeprefix('en/') in MEMOIR_TWINS:   # раздел, досье, выпуск ленты или текст «Мемуаров» с английским зеркалом
            f_ = path.removeprefix('en/')
            f_ = f_[:-11] + '/' if f_.endswith('/index.html') else f_   # индекс ленты живёт на адресе news/
            m += [f'<link rel="alternate" hreflang="ru" href="{DOM}/{f_}">',
                  f'<link rel="alternate" hreflang="en" href="{DOM}/en/{f_}">',
                  f'<link rel="alternate" hreflang="x-default" href="{DOM}/{f_}">']
        elif lang == 'ru':   # страница только по-русски (например, «Школы США»): ссылка на себя
            m += [f'<link rel="alternate" hreflang="ru" href="{url}">',
                  f'<link rel="alternate" hreflang="x-default" href="{url}">']
        m.append(jsonld(path, lang, url, title, desc))
    if path in ('index.html', 'en/index.html'):   # снимок первого экрана браузер начинает качать сразу, не дожидаясь разбора встроенных стилей
        hs = ', '.join(f'{prefix}assets/hero-home-{w}.avif {w}w' for w in (960, 1440, 2880))   # те же srcset и sizes, что у <source> в hero
        m.append(f'<link rel="preload" as="image" type="image/avif" imagesrcset="{hs}" '
                 'imagesizes="(max-aspect-ratio: 2880/1568) 184vh, 100vw" fetchpriority="high">')
        # шрифт надписи BLAZHEVICH на первом экране: без preload браузер узнаёт о нём только после разбора fonts.css
        m.append(f'<link rel="preload" as="font" type="font/woff2" href="{prefix}assets/fonts/cormorant-garamond-500-normal-latin.woff2" crossorigin>')
    if NEWS and lang == 'ru':   # автообнаружение RSS ленты
        m.append(f'<link rel="alternate" type="application/rss+xml" title="Blazhevich — Лента" href="{prefix}feed.xml">')
    m.append(fonts)
    return '\n'.join(m)

def page(lang, title, desc, path, prefix, body, fonts, footer):
    # Включая старые ручные ссылки. Оставляем #page= после параметра языка.
    suffix = '.php?lang=en' if lang == 'en' else '.php'
    body = re.sub(r'(href="(?:\.\./)*files/[a-zA-Z0-9_-]+\.pdf)(?=["#])',
                  lambda match: match[1] + suffix, body)
    if lang == 'ru':
        body, footer = typo(body), typo(footer)
    body = heading_levels(body)
    html = ('<!doctype html>\n'
            f'<html lang="{lang}">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
            + head(title, desc, path, lang, prefix, fonts)
            + f'\n<link rel="stylesheet" href="{prefix}assets/{CSS_FILE}">\n</head>\n<body>\n{body}{footer}<script>\n{JS}</script>\n</body>\n</html>\n')
    if path in ('works.html', 'en/works.html'):
        base = prefix + SCORES_DIR
        html = html.replace('</head>', f'<link rel="stylesheet" href="{base}/scores.css">\n'
                            f'<script defer src="{base}/viewer.js"></script>\n</head>')
    if footer:
        html = html.replace('</head>', f'<script defer src="{prefix}assets/privacy.js"></script>\n</head>')
    return asset_urls(html)


def clean_out(path, tries=5):
    """Очистка site/. На Windows свежие файлы иногда заняты антивирусом или индексатором — повторяем."""
    for i in range(tries):
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            return
        time.sleep(0.3 * (i + 1))
    raise SystemExit(f'Не удалось очистить {path}: файлы заняты другим процессом, закройте просмотр и повторите')

def sync_locked_out(source, target):
    """Windows не переименовывает каталог, открытый локальным предпросмотром; синхронизируем его содержимое."""
    source_files = {p.relative_to(source) for p in source.rglob('*') if p.is_file()}
    for old in sorted((p for p in target.rglob('*') if p.is_file()), key=lambda p: len(p.parts), reverse=True):
        if old.relative_to(target) not in source_files:
            old.unlink()
    for src in sorted((p for p in source.rglob('*') if p.is_file()), key=lambda p: p.as_posix()):
        dst = target / src.relative_to(source)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    for old in sorted((p for p in target.rglob('*') if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if not any(old.iterdir()):
            old.rmdir()


FINAL_OUT = ROOT / 'site'
STAGE_ROOT = ROOT / 'site.next'
PREVIOUS_OUT = ROOT / 'site.previous'
OUT = STAGE_ROOT / 'site'

# Если предыдущий процесс оборвался ровно во время подмены, возвращаем последний
# рабочий артефакт. В остальных случаях staging и старый backup безопасно убираются.
if not FINAL_OUT.exists() and PREVIOUS_OUT.exists():
    PREVIOUS_OUT.replace(FINAL_OUT)
clean_out(STAGE_ROOT)
clean_out(PREVIOUS_OUT)
atexit.register(clean_out, STAGE_ROOT)
(OUT / 'en').mkdir(parents=True)
shutil.copytree(ROOT / 'assets', OUT / 'assets')
shutil.copytree(SRC / 'scores', OUT / SCORES_DIR)
(OUT / 'assets' / CSS_FILE).write_text(CSS)
(OUT / 'assets' / FONTS_FILE).write_text(FONTS_CSS)
# Не оставляем рядом открытый PDF. PHP не разбирает байты после __halt_compiler().
# Путь и смещение задаёт сам файл, а не параметры запроса.
(OUT / 'files').mkdir()
shutil.copy2(SRC / 'access.php', OUT / 'files' / 'access.php')
score_header = (b"<?php require __DIR__ . '/access.php'; "
                b"send_score(__FILE__, __COMPILER_HALT_OFFSET__); __halt_compiler();")
for source in (ROOT / 'files').iterdir():
    if not source.is_file() or not re.fullmatch(r'[a-zA-Z0-9_-]+\.pdf', source.name):
        raise SystemExit(f'Неизвестный формат в files/: {source.name}')
    with (OUT / 'files' / (source.name + '.php')).open('wb') as dest, source.open('rb') as pdf:
        dest.write(score_header)
        shutil.copyfileobj(pdf, dest)
# «Мемуары»: оригиналы и переводы лежат открытой папкой memoirs/ — без access.php, это не ноты
if MEMOIRS_FILES.is_dir():
    shutil.copytree(MEMOIRS_FILES, OUT / 'memoirs')
# Закрытая библиотека независима от доступа к нотам из «Трудов».
if (ROOT / 'src' / 'library' / 'index.php').is_file():
    (OUT / 'library').mkdir()
    shutil.copy2(ROOT / 'src' / 'library' / 'index.php', OUT / 'library' / 'index.php')

DATA_PAGES = ('shelf.html', 'memoirs.html', 'support.html', 'services.html')   # собираются из данных, исходника в src/ у них нет
# карта «id → (страница, главная секция страницы)»
id_page = {}
for f, (ss, _, _) in PAGES.items():
    for s_ in ([] if f in DATA_PAGES else ss):
        for i in ids_in(sec(s_)):
            id_page[i] = (f, s_)
# старые якоря одностраничника: куда теперь ведёт каждый раздел (ссылки из контента и стабы).
# «В США» переехала в досье us-schools.html; якорь #usa появляется вместе с главой.
OLD_RU = {'scores': 'works.html', 'concertos': 'works.html#concertos', 'listen': 'listen.html',
          'biography': 'index.html#biography', 'schools': 'schools.html', 'about': 'about.html',
          'usa': 'us-schools.html#usa' if 'usa' in id_page else 'us-schools.html'}
STUB_TITLE_RU = {'scores': 'Ноты', 'concertos': 'Концерты', 'usa': 'В США', 'biography': 'Биография'}

nav = ''.join(f'<a href="{"index.html#biography" if i == "biography" else i + ".html"}">{t}</a>' for i, t in NAV_RU)
HUB_N = {f'{i}.html': n for n, (i, _, _) in enumerate(HUB_RU)}   # номер страницы в порядке разделов 01–05
for f, (ss, title, desc) in PAGES.items():
    par = PARENT_RU.get(f)
    parts = ([] if f in DATA_PAGES else   # страницы из данных — «Полка» и «Мемуары» — в src/ не живут
             [work_render(sec(s_), 'ru') if f == 'works.html' else sec(s_) for s_ in ss])
    en_href = 'en/index.html' if f == 'index.html' else f'en/{f}'
    if f == 'index.html':   # витрина: первый экран, вступление, биография + полоса «Школы», лента
        hdr = header(nav, '<a class="lang" href="en/index.html" hreflang="en" lang="en">EN</a>', 'index.html', hero_page=True)
        hero = sec('hero')
        # Шапка — banner-landmark перед main; CSS оставляет её fixed/sticky и показывает после hero.
        body = (hdr + '<main id="main">\n' + hero + bio_school('ru', sec('biography'), sec('schools'))
                + (news_panel(NEWS) if NEWS else '') + '</main>\n')
        footer = FOOTER_RU()
    else:
        crumb = (par[1], f'{par[0]}.html') if par else ('Разделы', 'index.html')
        if f == 'works.html':
            content = score_selection('ru', WORKS_REGISTRY, FILES_BASE, SCORES_DIR) + ''.join(parts) + files_block('ru')
        elif f == 'shelf.html':
            content = inner(shelf_page('ru'), *crumb)
        elif f == 'memoirs.html':
            content = inner(memoirs_hub('ru'), *crumb)
        elif f in PROJECT_PAGES:
            content = inner((donate_page if f == 'support.html' else services_page)('ru'), *crumb)
        else:
            content = inner(parts[0], *crumb) + ''.join(parts[1:])
        body = header(nav, f'<a class="lang" href="{en_href}" hreflang="en" lang="en">EN</a>', 'index.html') \
            + '<main id="main">\n' + content \
            + (pager(f[:-5], 'ru') if f in HUB_N else '') + '</main>\n'
        footer = FOOTER_RU()
    body = relink(body, f, id_page, OLD_RU)
    key = (par[0] if par else f[:-5]) + '.html'   # какой пункт меню подсвечен
    # точная страница — aria-current="page"; досье подсвечивает свой раздел — aria-current="true"
    cur = 'aria-current="true"' if par else 'aria-current="page"'
    for pat in (f'<a href="#{key[:-5]}">', f'<a href="{key}">'):
        if pat in body:
            body = body.replace(pat, pat[:-1] + f' class="active" {cur}>', 1)
            break
    (OUT / f).write_text(page('ru', title, desc, f, '', body,
                              f'<link rel="stylesheet" href="assets/{FONTS_FILE}">', footer))
if NEWS:   # «Лента»: свежий выпуск с архивом, постоянные адреса выпусков, RSS и снимок для живого обновления
    (OUT / 'news').mkdir()
    nav_news = ''.join('<a href="../' + (f'{i}.html' if f'{i}.html' in PAGES else f'index.html#{i}') + f'">{t}</a>' for i, t in NAV_RU) \
        + '<a href="index.html" class="active">Лента</a>'
    news_footer = re.sub(r'href="(?!https?:|#|mailto:)', 'href="../', FOOTER_RU())
    for n_, issue in enumerate([NEWS[0]] + NEWS):
        permalink = n_ > 0
        f = f'news/{issue["release"]}.html' if permalink else 'news/index.html'
        title = (f'Лента: выпуск от {ru_date(issue["release"])} — Blazhevich' if permalink else 'Лента — новости медных инструментов — Blazhevich')
        desc = f'Новости медных духовых, выпуск от {ru_date(issue["release"])}: ' + '; '.join(i['title'] for i in issue['items'][:3])
        en_news = (f'../en/news/{issue["release"]}.html' if permalink else '../en/news/')   # зеркало выпуска, если он переведён
        en_news = en_news if f'news/{issue["release"]}.html' in NEWS_EN_TWINS else '../en/index.html'
        body = header(nav_news, f'<a class="lang" href="{en_news}" hreflang="en" lang="en">EN</a>', '../index.html') \
            + '<main id="main">\n' + news_page(issue, NEWS, permalink) + '</main>\n'
        (OUT / f).write_text(page('ru', _esc(title), _esc(desc[:300]), f, '../', body,
                                  f'<link rel="stylesheet" href="../assets/{FONTS_FILE}">', news_footer))
    (OUT / 'feed.xml').write_text(news_feed(NEWS))
    # Снимок для читателя, без полей английского зеркала и исходных заголовков.
    fields = ('id', 'title', 'url', 'source', 'published', 'summary', 'body_ru', 'instruments', 'kinds', 'score', 'cluster')
    today = {'release': NEWS[0]['release'], 'items': [
        {'lang': 'ru', **{k: i[k] for k in fields if k in i}} for i in NEWS[0]['items']
    ]}
    (OUT / 'news' / 'today.json').write_text(json.dumps(today, ensure_ascii=False, separators=(',', ':')) + '\n')

# «Мемуары»: страница каждого текста (постоянный адрес memoirs/<id>.html); в меню подсвечен раздел
nav_mem = ''.join('<a href="../' + (f'{i}.html' if f'{i}.html' in PAGES else f'index.html#{i}') + f'">{t}</a>' for i, t in NAV_RU)
nav_mem = nav_mem.replace('<a href="../memoirs.html">', '<a href="../memoirs.html" class="active" aria-current="true">', 1)
memoirs_footer = re.sub(r'href="(?!https?:|#|mailto:)', 'href="../', FOOTER_RU())
for entry in MEMOIRS:
    f = f'memoirs/{entry["id"]}.html'
    d = entry['ru']
    body = header(nav_mem, f'<a class="lang" href="../en/{f}" hreflang="en" lang="en">EN</a>', '../index.html') \
        + '<main id="main">\n' + inner(memoir_page(entry, 'ru', '../'), 'Мемуары и интервью', '../memoirs.html', '../') \
        + memoir_pager(entry, 'ru', '../') + '</main>\n'
    (OUT / f).write_text(page('ru', _esc(f'{d["title"]} — Мемуары — Blazhevich'), _esc(d['lead'][:300]), f, '../', body,
                              f'<link rel="stylesheet" href="../assets/{FONTS_FILE}">', memoirs_footer))

for k, tgt in OLD_RU.items():   # старые адреса разделов одностраничника
    if f'{k}.html' in PAGES:    # настоящий раздел — не переадресация
        continue
    (OUT / f'{k}.html').write_text(stub(tgt, f'{STUB_TITLE_RU[k]} — Blazhevich', 'ru'))

# ---------------- Английские страницы: один исходник, по странице на раздел ----------------
en = re.sub(r'(src="|srcset="|, )assets/', r'\1../assets/', sec('page', 'en'))  # пути к картинкам из папки en/
en_secs = {re.match(r'<section id="([\w-]+)"', p).group(1): p for p in re.split(r'(?=<section id=")', en) if p.strip()}
# «Труды» по-английски — одна секция works (контентёр волны hub-pages); пока её нет, склейка концертов и каталога
EN_WORKS_SECS = ['works'] if 'works' in en_secs else ['concertos', 'scores']
EN_PAGES = {  # файл en/<имя>: (секции, заголовок, описание)
    'works.html': (EN_WORKS_SECS, 'Works by Vladislav Blazhevich — Blazhevich',
                   'The catalogue: 13 trombone concertos, method books, studies and ensembles — with links to the scores.'),
    'listen.html': (['listen'], 'Listen to Blazhevich — Blazhevich', 'Recordings and video: how his music sounds today.'),
    'schools.html': (['schools'], 'The Moscow and St Petersburg trombone schools — Blazhevich', 'Two Russian trombone schools and the dossiers: Moscow, St Petersburg, America.'),
    'about.html': (['about'], 'About the project — Blazhevich', 'Sources, image credits and how this project works.'),
}
EN_HUB = [('works', 'Works', 'The catalogue: 13 concertos, schools, studies and ensembles — with links to the scores'),
          ('listen', 'Listen', 'Recordings and video: how his music sounds today'),
          ('biography', 'Biography', 'Moscow, the Bolshoi, the Conservatory — by documents and sources'),
          ('schools', 'The school and its lineage', 'Two Russian trombone schools and the dossiers: Moscow, St Petersburg, America'),
          ('memoirs', 'Memoirs', 'Memoirs, interviews and essays by brass players: lips, practice, sound, hardships; Blazhevich, Shcherbinin, the Moscow school'),
          ('about', 'About', 'Sources, image credits and how this project works')]
EN_STUB_TITLE = {'scores': 'Scores', 'concertos': 'Concertos', 'usa': 'In America', 'biography': 'Biography'}
need = {s_ for ss, _, _ in EN_PAGES.values() for s_ in ss} | {'biography'}   # секция нужна витрине en/
if need - set(en_secs):
    raise SystemExit(f'В src/en/page.html нет секций: {", ".join(sorted(need - set(en_secs)))}')
if 'works' in en_secs:
    en_secs['works'] = work_render(en_secs['works'], 'en', '../')
id_page_en = {}
for f_, (ss_, _, _) in EN_PAGES.items():
    for s_ in ss_:
        for i in ids_in(en_secs[s_]):
            id_page_en[i] = (f_, s_)
for f_ in EN_DOSSIERS:   # идентификаторы досье (m-bork, raichman, …) тоже разводятся по страницам
    for i in ids_in(sec(f_[:-5], 'en')):
        id_page_en.setdefault(i, (f_, f_[:-5]))
if 'usa' in en_secs:   # глава ждёт переноса в en/us-schools.html: её якоря пока ведут на досье американских школ
    for i in ids_in(en_secs['usa']):
        id_page_en.setdefault(i, ('us-schools.html', i))
OLD_EN = {'scores': 'works.html', 'concertos': 'works.html#concertos', 'listen': 'listen.html',
          'biography': 'index.html#biography', 'schools': 'schools.html', 'about': 'about.html',
          'usa': 'us-schools.html#usa' if 'usa' in id_page_en else 'us-schools.html'}
nav_en = ''.join(f'<a href="{"index.html#biography" if i == "biography" else i + ".html"}">{t}</a>' for i, t, _ in EN_HUB)
FONTS_EN = f'<link rel="stylesheet" href="../assets/{FONTS_FILE}">'
if NEWS_EN:   # английское зеркало ленты: /en/news/ и постоянные адреса переводённых выпусков
    (OUT / 'en' / 'news').mkdir()
    nav_news_en = nav_en.replace('href="', 'href="../../') + '<a href="../index.html" class="active">Feed</a>'
    news_footer_en = re.sub(r'href="(?!https?:|#|mailto:)', 'href="../../', FOOTER_EN())
    for n_, issue in enumerate([NEWS_EN[0]] + NEWS_EN):
        permalink = n_ > 0
        f = f'en/news/{issue["release"]}.html' if permalink else 'en/news/index.html'
        title = (f'Feed: issue of {en_date(issue["release"])} — Blazhevich' if permalink else 'Feed — brass news — Blazhevich')
        desc = f'Brass news, issue of {en_date(issue["release"])}: ' + '; '.join(i['title'] for i in issue['items'][:3])
        ru_news = f'../../news/{issue["release"]}.html' if permalink else '../../news/'
        body = header(nav_news_en, f'<a class="lang" href="{ru_news}" hreflang="ru" lang="ru">RU</a>', '../index.html',
                      skip_text='Skip to content') + '<main id="main">\n' + news_page(issue, NEWS_EN, permalink, 'en') + '</main>\n'
        (OUT / f).write_text(page('en', _esc(title), _esc(desc[:300]), f if permalink else 'en/news/', '../../', en_words(body),
                                  f'<link rel="stylesheet" href="../../assets/{FONTS_FILE}">', news_footer_en))
hdr_en = header(nav_en, '<a class="lang" href="../index.html" hreflang="ru" lang="ru">RU</a>', 'index.html',
                hero_page=True, skip_text='Skip to content')
hero = en_secs['hero']
body = (hdr_en + '<main id="main">\n' + hero + bio_school('en', en_secs['biography'], en_secs['schools'])
        + (news_panel(NEWS_EN, 'en') if NEWS_EN else '') + '</main>\n')
(OUT / 'en' / 'index.html').write_text(page(
    'en', 'Vladislav Blazhevich — trombone',
    'Vladislav Blazhevich (1881–1942): biography, the 13 trombone concertos, Clef Studies and other method books, how his music reached America.',
    'en/index.html', '../', en_words(relink(body, 'index.html', id_page_en, OLD_EN)), FONTS_EN, FOOTER_EN()))
for f_, (ss_, title, desc) in EN_PAGES.items():   # страницы разделов
    body = (header(nav_en, f'<a class="lang" href="../{f_}" hreflang="ru" lang="ru">RU</a>', 'index.html', skip_text='Skip to content')
            + '<main id="main">\n' + (score_selection('en', WORKS_REGISTRY, FILES_BASE or '../', '../' + SCORES_DIR)
                                        + en_secs[ss_[0]] if f_ == 'works.html'
                                        else inner(en_secs[ss_[0]], 'Sections', 'index.html', '../'))
            + ''.join(en_secs[s_] for s_ in ss_[1:])
            + (files_block('en', '../') if f_ == 'works.html' else '')
            + pager(f_[:-5], 'en') + '</main>\n')
    body = relink(body, f_, id_page_en, OLD_EN)
    for pat in (f'<a href="#{f_[:-5]}">', f'<a href="{f_}">'):
        if pat in body:
            body = body.replace(pat, pat[:-1] + ' class="active" aria-current="page">', 1)
            break
    (OUT / 'en' / f_).write_text(page('en', title, desc, f'en/{f_}', '../', en_words(body), FONTS_EN, FOOTER_EN()))
# английское зеркало «Мемуаров»: раздел и страницы текстов собраны из тех же данных, что и русские
MEMOIRS_TITLE_EN = 'Memoirs and interviews — Blazhevich'
MEMOIRS_DESC_EN = ('Memoirs, interviews and essays by brass players: hardships, embouchure, practice, sound; Blazhevich, '
                   'Shcherbinin and the Moscow school. Texts with commentary, PDFs and translations.')
nav_mem_en = nav_en.replace('<a href="memoirs.html">', '<a href="memoirs.html" class="active" aria-current="page">', 1)
body = (header(nav_mem_en, '<a class="lang" href="../memoirs.html" hreflang="ru" lang="ru">RU</a>', 'index.html', skip_text='Skip to content')
        + '<main id="main">\n' + inner(memoirs_hub('en'), 'Sections', 'index.html', '../') + pager('memoirs', 'en') + '</main>\n')
(OUT / 'en' / 'memoirs.html').write_text(page('en', MEMOIRS_TITLE_EN, MEMOIRS_DESC_EN, 'en/memoirs.html', '../', en_words(body), FONTS_EN, FOOTER_EN()))
(OUT / 'en' / 'memoirs').mkdir()
nav_mem_en = nav_en.replace('href="', 'href="../../').replace(
    '<a href="../../memoirs.html">', '<a href="../../memoirs.html" class="active" aria-current="true">', 1)
memoirs_footer_en = re.sub(r'href="(?!https?:|#|mailto:|\.\./)', 'href="../../', FOOTER_EN())   # ссылка на русскую версию уже с ../
for entry in MEMOIRS:
    f = f'en/memoirs/{entry["id"]}.html'
    d = entry['en']
    body = header(nav_mem_en, f'<a class="lang" href="../../memoirs/{entry["id"]}.html" hreflang="ru" lang="ru">RU</a>', '../index.html',
                  skip_text='Skip to content') \
        + '<main id="main">\n' + inner(memoir_page(entry, 'en', '../../'), 'Memoirs and interviews', '../../memoirs.html', '../../') \
        + memoir_pager(entry, 'en', '../../') + '</main>\n'
    (OUT / f).write_text(page('en', _esc(f'{d["title"]} — Memoirs — Blazhevich'), _esc(d['lead'][:300]), f, '../../', en_words(body),
                              f'<link rel="stylesheet" href="../../assets/{FONTS_FILE}">', memoirs_footer_en))
EN_DATA_PAGES = {   # файл en/<имя>: (заголовок, описание, подпись крошки, родительский раздел — он подсвечен в меню)
    'shelf.html': ('Trombonist’s shelf — Blazhevich',
                   'What Blazhevich published, where the scores are in open access and what is protected: our own PDFs with their sources and links to libraries.',
                   'Works', 'works.html'),
    'support.html': ('Support the project — Blazhevich',
                     'Voluntary donations towards the Blazhevich site: what the fund is for, how it stands and where to send cryptocurrency.',
                     'About', 'about.html'),
    'services.html': ('Arranging on request — Blazhevich',
                      'Transcriptions and arrangements on request for trombone choir, brass ensemble and wind band: score and parts.',
                      'About', 'about.html'),
}
for f, (title, desc, crumb, parent) in EN_DATA_PAGES.items():   # английские зеркала страниц из данных
    body = (header(nav_en.replace(f'<a href="{parent}">', f'<a href="{parent}" class="active" aria-current="true">', 1),
                   f'<a class="lang" href="../{f}" hreflang="ru" lang="ru">RU</a>', 'index.html', skip_text='Skip to content')
            + '<main id="main">\n'
            + inner({'shelf.html': shelf_page, 'support.html': donate_page, 'services.html': services_page}[f]('en', '../'), crumb, parent, '../')
            + '</main>\n')
    (OUT / 'en' / f).write_text(page('en', title, desc, f'en/{f}', '../', en_words(body), FONTS_EN, FOOTER_EN()))
for k, tgt in OLD_EN.items():   # старые адреса английских разделов
    if f'{k}.html' in EN_PAGES:
        continue
    (OUT / 'en' / f'{k}.html').write_text(stub(tgt, f'{EN_STUB_TITLE[k]} — Blazhevich', 'en'))
nav_en_dossier = nav_en.replace('<a href="schools.html">', '<a href="schools.html" class="active" aria-current="true">', 1)
for f, (title, desc) in EN_DOSSIERS.items():
    src = re.sub(r'(src="|srcset="|, )assets/', r'\1../assets/', sec(f[:-5], 'en'))
    body = (header(nav_en_dossier, f'<a class="lang" href="../{f}" hreflang="ru" lang="ru">RU</a>', 'index.html', skip_text='Skip to content')
            + '<main id="main">\n' + inner(src, 'The school and its lineage', 'schools.html', '../') + '</main>\n')
    body = relink(body, f, id_page_en, OLD_EN)
    (OUT / 'en' / f).write_text(page('en', title, desc, f'en/{f}', '../', en_words(body), FONTS_EN, FOOTER_EN()))

for lang, folder, prefix, menu in [('ru', '', '', nav), ('en', 'en/', '../', nav_en)]:
    ru = lang == 'ru'
    other = 'en' if ru else 'ru'
    for name, (title, desc, text) in INFO[lang].items():
        twin = ('en/' if ru else '../') + name
        switch = f'<a class="lang" href="{twin}" hreflang="{other}" lang="{other}">{other.upper()}</a>'
        section = (f'<section id="{name[:-5]}" class="block"><div class="wrap">'
                   f'<div class="section-head"><h2>{title}</h2><div class="eyebrow">{desc}</div></div>'
                   f'<div class="about"><div><p>{text}</p></div><div class="about-credit"><p>{MAIL}</p></div></div>'
                   '</div></section>')
        body = (header(menu, switch, 'index.html', skip_text='Перейти к содержимому' if ru else 'Skip to content')
                + '<main id="main">' + inner(section, 'Разделы' if ru else 'Sections') + '</main>')
        fonts = f'<link rel="stylesheet" href="{prefix}assets/{FONTS_FILE}">'
        (OUT / folder / name).write_text(page(lang, title + ' — Blazhevich', desc, folder + name, prefix,
                                              body if ru else en_words(body), fonts, site_footer(lang)))

from archive_markdown import export
export(OUT, DOM or 'https://blazhevich.tech', EN_TWINS)

if a.release:
    today = datetime.date.fromisoformat(a.lastmod).isoformat() if a.lastmod else datetime.date.today().isoformat()
    urls = [''] + [f for f in PAGES if f != 'index.html'] + ['en/', *('en/' + f for f in EN_DATA_PAGES), 'en/memoirs.html'] + [f'en/{f}' for f in (*EN_PAGES, *EN_DOSSIERS)]
    urls += [f'{p}memoirs/{e["id"]}.html' for e in MEMOIRS for p in ('', 'en/')]   # страницы текстов «Мемуаров», оба языка
    urls += [prefix + name for prefix in ('', 'en/') for name in INFO['ru']]
    def sitemap_url(u, lastmod):
        """Адрес + языковые пары (hreflang), те же, что в <head> страницы; для поисковиков без обхода HTML."""
        row = f'  <url><loc>{DOM}/{u}</loc><lastmod>{lastmod}</lastmod>'
        twin = '' if u in ('', 'en/') else u.removeprefix('en/')
        if twin == '' or twin in EN_TWINS or twin in NEWS_EN_TWINS or twin in MEMOIR_TWINS:
            pair = ['', 'en/'] if twin == '' else [twin, f'en/{twin}']
            row += ''.join(f'<xhtml:link rel="alternate" hreflang="{h}" href="{DOM}/{p}"/>' for h, p in zip(('ru', 'en', 'x-default'), (*pair, pair[0])))
        else:   # страница только по-русски (лента): ссылка на себя
            row += ''.join(f'<xhtml:link rel="alternate" hreflang="{h}" href="{DOM}/{u}"/>' for h in ('ru', 'x-default'))
        return row + '</url>\n'
    (OUT / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
        '        xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        + ''.join(sitemap_url(u, today) for u in urls)
        + (sitemap_url('news/', NEWS[0]["release"]) if NEWS else '')
        + ''.join(sitemap_url(f'news/{i["release"]}.html', i["release"]) for i in NEWS)
        + (sitemap_url('en/news/', NEWS_EN[0]["release"]) if NEWS_EN else '')
        + ''.join(sitemap_url(f'en/news/{i["release"]}.html', i["release"]) for i in NEWS_EN) + '</urlset>\n')
    (OUT / 'robots.txt').write_text(f'User-agent: *\nAllow: /\nDisallow: /library/\nContent-Signal: search=yes, ai-train=no\n\nSitemap: {DOM}/sitemap.xml\n')
else:   # черновая сборка (тест-поддомен): meta noindex закрывает страницы, robots.txt закрывает весь сайт (аудит 03.12.2026)
    (OUT / 'robots.txt').write_text('User-agent: *\nDisallow: /\n')

# ---------------- Одностраничная версия для предпросмотра на claude.ai ----------------
one = ''.join(deco(sec(s_)) for s_ in WORKS_SECS + ['listen', 'biography', 'schools', 'about'])
nav = ''.join(f'<a href="#{i}">{t}</a>' for i, t, _ in HUB_RU)
art = ('<title>Blazhevich</title>\n<meta name="claude:viewport-fit-sides" content="cover">\n'
       '<meta name="robots" content="noindex,nofollow">\n<meta name="theme-color" content="#e8dbbf">\n' + FAVICON + '\n' + FONTS_GOOGLE
       + f'\n<style>\n{CSS}</style>\n\n'
       + header(nav, '', f'#{PAGES["works.html"][0][0]}')
       + f'<main id="main">\n{one}</main>\n'
       + '<footer><div class="wrap foot"><a href="#scores" class="brand">Blazhevich</a><span>Владислав Блажевич · Vladislav Blazhevich</span></div></footer>\n'
       + f'<script>\n{JS}</script>\n')
if a.single_page:
    (ROOT / 'artifact.html').write_text(art)
shutil.copy2(ROOT / '404.html', STAGE_ROOT / '404.html')
# Заглушка «сайт временно закрыт»: включается правилом в .deploy/htaccess (503 на всё),
# поэтому файл должен быть в каждой сборке. Содержимое правится в maintenance.html в корне.
shutil.copy2(ROOT / 'maintenance.html', STAGE_ROOT / 'maintenance.html')
try:
    import enhancements as _enhancements
except ModuleNotFoundError:
    # Изолированные сборки Python (python313._pth, например встроенный Python в приложениях)
    # не добавляют папку скрипта в sys.path — добавляем её явно и повторяем импорт.
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import enhancements as _enhancements
_enhancements_root = _enhancements.ROOT
try:
    _enhancements.ROOT = STAGE_ROOT
    _enhancements.apply()
finally:
    _enhancements.ROOT = _enhancements_root

# Подмена начинается только после полной генерации и enhancements.apply(). Если Windows
# держит сам каталог открытым предпросмотром, обновляем его содержимое из готового staging.
if FINAL_OUT.exists():
    try:
        FINAL_OUT.replace(PREVIOUS_OUT)
    except PermissionError:
        sync_locked_out(OUT, FINAL_OUT)
    else:
        try:
            OUT.replace(FINAL_OUT)
        except BaseException:
            if PREVIOUS_OUT.exists() and not FINAL_OUT.exists():
                PREVIOUS_OUT.replace(FINAL_OUT)
            raise
else:
    OUT.replace(FINAL_OUT)
clean_out(PREVIOUS_OUT)
clean_out(STAGE_ROOT)
print('Собрано в site:', 'ПУБЛИЧНАЯ версия для ' + DOM if a.release else 'черновик')
