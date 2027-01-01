"""Страницы концертов: тексты из concerts.json, ноты из реестра и подборки исполнителя."""
from html import escape

from scores import LAMBERT, PREVIEWS


# Ссылки на исполнения, не встроенные плееры. № 7 — выпуск data/news/2026-12-16.json.
RECORDINGS = {
    'lambert': (LAMBERT, 'Калеб Ламберт · концерты № 1–4', 'Caleb Lambert · Concertos Nos. 1–4'),
    'masloboev': ('https://www.youtube.com/watch?v=bgpUtg1Fg7I',
                  'Антон Маслобоев, тромбон · Мария Джемесюк, фортепиано · YouTube',
                  'Anton Masloboev, trombone · Maria Dzhemesyuk, piano · YouTube'),
}


def title(n, lang):
    return f'Концерт № {n}' if lang == 'ru' else f'Concerto No. {n}'


def selector(lang, current=None):
    """Указатель доступен и над широкой таблицей, в том числе без JavaScript."""
    label = 'Выбрать концерт' if lang == 'ru' else 'Choose a concerto'
    base = '' if current else 'concertos/'
    links = []
    for n in range(1, 14):
        state = ' aria-current="page"' if current == n else ''
        links.append(f'<a href="{base}{n}.html" aria-label="{title(n, lang)}"{state}>{n}</a>')
    return f'<nav class="concert-index" aria-label="{label}">{"".join(links)}</nav>'


def article(c, lang, work, base):
    n = c['number']
    en = lang == 'en'

    def text(ru, english):
        return escape(english if en else ru)

    def field(key):
        return escape(c[key + ('_en' if en else '')])

    def link(url, ru, english):
        return f'<a href="{escape(url)}">{text(ru, english)}</a>'

    key = field('key')
    facts = (key + ' · ' if key != '—' else '') + field('date')
    history = f'<p>{field("summary")}</p>'
    if n >= 11:
        history += '<p>' + text(
            'Раннюю дату даёт список сочинений. Харламов относит последние три концерта к 1930-м годам: '
            'в программе класса Блажевича середины 1920-х их ещё нет.',
            'The earlier date comes from the list of works. Kharlamov suggests the 1930s for the last three '
            'concertos because they do not appear in Blazhevich’s mid-1920s syllabus.') + '</p>'

    sources = [('../about.html#s2', 'Список сочинений: тональности и даты', 'List of works: keys and dates'),
               ('../about.html#s3', 'А. Харламов об изданиях', 'A. Kharlamov on the editions'),
               ('../about.html#s6', 'К. Ламберт о сольных сочинениях', 'C. Lambert on the solo works')]
    if n in (2, 9):
        sources.append(('../almanac/style-dates.html', 'Даты в рукописях', 'Manuscript dates'))
    if n == 2:
        sources.append(('../us-schools.html#us45', 'Переложение для духового оркестра', 'Wind ensemble arrangement'))
    if n == 7:
        sources.append(('../us-schools.html#us42', 'Издание Marc Reift в Music8', 'Marc Reift edition at Music8'))
    if n == 9:
        sources.append(('../us-schools.html#raichman', 'Яков Райхман в США', 'Raichman in the US'))

    recordings = [RECORDINGS[r] for r in c.get('recordings', [])]
    media = ''
    if work and work.get('notes_url'):
        pick = PREVIEWS[work['id']]
        pdf = base + work['notes_url']
        part, piano = (view[0] for view in pick['views'][:2])
        edition = text(*pick['edition'])
        media = f'''<section class="concert-material"><h2>{text('Ноты', 'Sheet music')}</h2><p>{edition}</p>
          <div class="concert-pdf">{link(f'{pdf}#page={part}', 'Партия тромбона · PDF', 'Trombone part · PDF')}
          {link(f'{pdf}#page={piano}', 'Клавир · PDF', 'Piano score · PDF')}</div></section>'''
        if work.get('source_url'):
            sources.append((work['source_url'], work['source_title'], work['source_title_en']))
        if pick.get('audio'):
            recordings.insert(0, pick['audio'])
    if recordings:
        media += f'<section class="concert-material"><h2>{text("Слушать", "Listen")}</h2>'
        media += ''.join(f'<p>{link(*rec)}</p>' for rec in recordings) + '</section>'

    if not media:
        media = '<section><h2>' + text('Ноты и запись', 'Score and recording') + '</h2><p>' + text(
            'В собрании сайта пока нет ни нот, ни записи этого концерта.',
            'This collection does not yet include a score or recording of this concerto.') + '</p></section>'
    focus = text('При прослушивании', 'While listening') if recordings and not work else text('На репетиции', 'In rehearsal')
    artwork = ' has-recording' if recordings else ''
    return f'''<article class="wrap concert-sheet">
      <div class="concert-bar"><a class="crumb" href="../works.html#concertos">← {text('Все 13 концертов', 'All 13 concertos')}</a>
        {selector(lang, n)}</div>
      <div class="concert-head{artwork}"><div>
        <p>{text('Владислав Блажевич · Для тромбона', 'Vladislav Blazhevich · For trombone')}</p>
        <h1 class="page-title">{title(n, lang)}</h1><p>{facts}</p>
      </div></div>
      <div class="concert-columns">
        <div><section><h2>{text('История и издания', 'History and editions')}</h2>{history}</section>
          <section><h2>{focus}</h2><p>{field('practice')}</p></section></div>
        <div class="concert-resources">{media}<section class="concert-sources"><h2>{text('Источники', 'Sources')}</h2>
          <ul>{''.join(f'<li>{link(*source)}</li>' for source in sources)}</ul></section></div>
      </div>
    </article>'''
