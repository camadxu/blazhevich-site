"""Подборка для исполнителя над полным каталогом работ Блажевича."""
from html import escape
import json
from pathlib import Path


PREVIEWS = json.loads((Path(__file__).parent / 'data/score-previews.json').read_text(encoding='utf-8'))
LAMBERT = 'https://www.caleblambertlowbrass.com/blazhevich-recording-project'
GROUPS = (
    ('practice', 'Школы и упражнения', 'Methods & exercises',
     ('slide-trombone-school-1925', 'sequences', 'trombone-school'), (
         ('#shelf-clef-studies', 'Школа в ключах: издания', 'Clef Studies: editions'),
         ('almanac/world-practice.html', 'Шесть этюдов с комментариями педагогов', 'Six studies with teaching notes'))),
    ('solo', 'Концерты: ноты', 'Concerto scores', ('concerto-2', 'concerto-5'), (
        ('#concertos', 'Все 13 концертов', 'All 13 concertos'),
        (LAMBERT, 'Калеб Ламберт · записи концертов № 1–4', 'Caleb Lambert · Concertos Nos. 1–4'))),
    ('duets', 'Дуэты', 'Duets', ('concert-duets',), (
        ('#shelf-cat-ensembles', 'Другие ансамбли', 'Other ensembles'),)),
    ('band', 'Оркестр', 'Band', ('daily-collective-exercises',), (
        ('#files', 'Все нотные файлы', 'All sheet music files'),
        ('shelf.html', 'Издания и права', 'Editions and rights'))),
)


def score_selection(lang, registry, files_base, assets):
    """Адреса PDF и число страниц всегда берём из реестра, а не из макета."""
    works = {w['id']: w for w in registry}
    ru = lang == 'ru'

    def text(russian, english):
        return escape(russian if ru else english)

    def link(href, label, cls=''):
        return f'<a class="{cls}" href="{escape(href)}">{label}</a>'

    def duet_index(pick, url, pages, playlist):
        # В скане IMC № 1454 первая страница — обложка. В печати с. 2 = с. 3 PDF.
        starts = pick['starts']
        if (len(starts) != 38 or starts != sorted(set(starts))
                or starts[0] != pick['views'][0][0] or starts[-1] > pages):
            raise ValueError('concert-duets: invalid PDF page index')
        recordings = {number: link(href, text(r, e), 'recording')
                      for group, href, r, e in pick['recordings'] for number in group}
        numbers, details = [], []
        for n, page in enumerate(starts, 1):
            title = text(f'Дуэт № {n}', f'Duet No. {n}')
            numbers.append(f'<a href="#duet-{n}" aria-label="{title}">{n}</a>')
            where = text(f'В сборнике: с. {page - 1}', f'Printed page {page - 1}')
            system = pick['systems'].get(str(n))
            if system:
                where += text(f', {system}-я система', f', system {system}')
            label = text(f'Ноты · PDF, с. {page}', f'Score · PDF, p. {page}')
            score = link(f'{url}#page={page}', label, 'pdf')
            details.append(f'<div id="duet-{n}" tabindex="-1"><h3>{title}</h3>'
                           f'<p class="edition">{where}</p>{score}{recordings.get(n, "")}</div>')
        return f'''<div class="duet-index">
  <div class="duet-picker">
    <p id="duet-label">{text('Выберите номер дуэта', 'Choose a duet')}</p>
    <div class="duet-numbers" role="group" aria-labelledby="duet-label">{''.join(numbers)}</div>
    {playlist}
  </div>
  <div class="duet-sheet">
    <div class="duet-pages">{''.join(details)}</div>
    <button type="button" hidden aria-live="polite">{text('Скопировать ссылку на дуэт', 'Copy link to this duet')}</button>
  </div>
</div>'''

    def entry(key):
        work, pick = works[key], PREVIEWS[key]
        url = files_base + work['notes_url']
        title = text(*pick['title'])
        pages = int(work['pages'])
        views = pick['views']
        preview = ''
        for page, r, e in views:
            if not 1 <= page <= pages:
                raise ValueError(f'{key}: preview page {page} outside PDF')
            preview += link(f'{assets}/{key}-{page}.webp', f'{text(r, e)} · {page}')
        if key.startswith('concerto-'):
            title = link(f'concertos/{work["number"]}.html', title)
            part, piano = views[0][0], views[1][0]
            actions = (link(f'{url}#page={part}', text('Партия тромбона', 'Trombone part'), 'pdf')
                       + link(f'{url}#page={piano}', text('Клавир', 'Piano score'), 'pdf secondary')
                       + f'<small>{text("Партия в PDF: с.", "Part in PDF: pp.")} {part}–{pages}</small>')
        elif key == 'concert-duets':
            actions = link(url, text('Весь сборник · PDF', 'Full book · PDF'), 'pdf')
        else:
            actions = link(url, text('Открыть PDF', 'Open PDF'), 'pdf')
        audio, guide = '', ''
        if 'audio' in pick:
            href, r, e = pick['audio']
            audio = link(href, text(r, e), 'recording')
        if key == 'concert-duets':
            guide = duet_index(pick, url, pages, audio)
            audio = ''
        return f'''<article id="score-{key}">
  <a class="scan" href="{assets}/{key}-{views[0][0]}.webp" aria-label="{text('Рассмотреть', 'Preview')}: {text(*pick['title'])}">
    <img src="{assets}/{key}.webp" alt="" loading="lazy" width="300" height="420">
  </a>
  <div><h3>{title}</h3><p>{text(*pick['description'])}</p>
    <p class="edition">{text(*pick['edition'])} · {pages} {text('с.', 'pp.')}</p>{audio}
    <div hidden>{preview}</div>
  </div>
  <div class="score-actions">{actions}</div>
</article>{guide}'''

    title = text('Ноты и записи', 'Scores and recordings')
    nav, sections = '', ''
    for anchor, r, e, keys, more in GROUPS:
        label = text(r, e)
        nav += link('#' + anchor, label)
        links = ''.join(link(url, text(a, b)) for url, a, b in more)
        cards = '\n'.join(entry(key) for key in keys)
        sections += (f'<section id="{anchor}"><h2>{label}</h2>\n{cards}\n'
                     f'<div class="related">{links}</div></section>\n')
    nav += link('#catalog', text('Весь каталог', 'Full catalogue'))
    return f'''<div class="wrap">
<div class="section-head poster scores-cover">
  <a class="crumb" href="index.html">← {text('Разделы', 'Sections')}</a>
  <h1 class="page-title">{title}</h1>
  <div class="eyebrow">{text('Владислав Блажевич', 'Vladislav Blazhevich')}</div>
  <p><a href="#concertos">{text('Обзор 13 концертов', 'Guide to 13 concertos')} ↓</a><br>
  <a href="almanac/style-dates.html">{text('Блажевич и Шостакович: что известно о датах', 'Blazhevich and Shostakovich: what the dates tell us')}</a></p>
</div></div>
<div class="scores">
<nav aria-label="{title}">{nav}</nav>
<p class="access-note">{text('Страницы для просмотра открыты всем. Полные PDF — по коду из письма, без пароля.', 'Previews are open to everyone. To open the full PDFs, use a code sent by email. No password needed.')}</p>
{sections}
<dialog aria-labelledby="scan-title">
  <form method="dialog"><strong id="scan-title"></strong><button>{text('Закрыть', 'Close')}</button></form>
  <div class="scan-pages"></div>
  <div class="scan-view"><button aria-label="{text('Изменить масштаб', 'Toggle zoom')}" aria-pressed="false"><img alt=""></button></div>
</dialog>
</div>'''
