"""Альманах: обложка, полосы статей и анонсы по прежним адресам."""
import json
import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARTICLES = json.loads((ROOT / 'data' / 'almanac.json').read_text(encoding='utf-8'))
SECTIONS = {
    'workshop': ('Мастерская', 'Workshop'),
    'performance': ('Исполнительство', 'Performance'),
    'people': ('Личности', 'People'),
    'research': ('Исследования', 'Research'),
    'memoir-archive': ('Мемуары и интервью', 'Memoirs and interviews'),
}
TITLE = ('Альманах', 'Almanac')
DESCRIPTION = ('Практика игры на тромбоне, записи этюдов, судьбы музыкантов, письма и воспоминания.',
               'Trombone practice, recorded études, musicians’ lives, letters and memoirs.')


def teasers(source, lang):
    """Старые фрагменты сохраняются даже без JavaScript. Анонс и обложка берут текст из одного места."""
    def render(match):
        slug = match[1]
        article = ARTICLES[slug][lang]
        return (f'<article class="folio-teaser" id="{slug}" aria-labelledby="{slug}-title">'
                f'<h3 id="{slug}-title"><a href="almanac/{slug}.html">{escape(article["short"])}</a></h3>'
                f'<p>{escape(article["lead"])}</p></article>')
    return re.sub(r'<!--almanac:([a-z0-9-]+)-->', render, source)


def cover(lang, art, memoirs):
    en = lang == 'en'
    prefix = '../' if en else ''
    intro = 'A journal for brass players' if en else 'Журнал для музыкантов-духовиков'
    contents = 'Contents' if en else 'Содержание'
    sections = ''.join(f'<a href="#{key}">{labels[en]}</a>' for key, labels in SECTIONS.items())
    groups = {key: [] for key in SECTIONS}
    for slug, item in ARTICLES.items():
        groups[item['section']].append(slug)

    def story(slug, feature=False):
        d = ARTICLES[slug][lang]
        title, lead = escape(d['short']), escape(d['lead'])
        call = ('Read the article' if en else 'Читать статью') if feature else ''
        tag = 'h2' if feature else 'h3'
        read = f'<span class="folio-call" aria-hidden="true">{call}</span>' if feature else ''
        return (f'<div class="folio-story"><{tag}><a href="almanac/{slug}.html">{title}</a></{tag}>'
                f'<p>{lead}</p>{read}</div>')

    def group(key, picture=''):
        stories = ''.join(story(slug) for slug in groups[key])
        return (f'<section id="{key}" class="folio-group"><h2>{SECTIONS[key][en]}</h2>'
                f'<div class="folio-entries">{picture}<div>{stories}</div></div></section>')

    feature, *other = groups['performance']
    portrait = plate('skobelev-profile', en, prefix)
    boston = plate('rochut-1927', en, prefix)
    illustration = ('Illustration: a trombonist and an orchestra by the river' if en
                    else 'Иллюстрация: тромбонист и оркестр на берегу реки')
    by_id = {entry['id']: entry[lang] for entry in memoirs}
    archive = ''.join(f'<li><a href="memoirs/{key}.html">{escape(by_id[key]["short"])}</a></li>'
                      for key in ('scherbinin', 'kleinhammer', 'jacobs-lecture'))
    all_texts = f'Browse all {len(memoirs)} texts' if en else f'Весь каталог ({len(memoirs)})'
    return (f'<div class="wrap folio-cover"><div class="folio-mast">'
            f'<h1 class="page-title">{TITLE[en]}</h1><p>{intro}</p></div>'
            f'<nav class="folio-contents" aria-label="{contents}">{sections}</nav>'
            f'<section id="performance" class="folio-feature" aria-label="{SECTIONS["performance"][en]}">'
            f'<img src="{prefix}{art}/orchestra.webp" width="1792" height="1008" alt="{illustration}" fetchpriority="high">'
            f'<div>{story(feature, True)}{"".join(story(k) for k in other)}</div></section>'
            f'<div class="folio-pair">{group("workshop")}{group("people", portrait)}</div>'
            f'{group("research", boston)}'
            f'<section id="memoir-archive" class="folio-archive"><div>'
            f'<h2><a href="memoirs.html">{SECTIONS["memoir-archive"][en]}</a></h2>'
            f'<a class="folio-call" href="memoirs.html">{all_texts}</a></div><ul>{archive}</ul></section></div>')


def plate(slug, en, base, scores=None):
    # Не обрезаем архивные снимки и страницы изданий. Клик по нотам открывает исходный просмотр.
    plates = {
        'practice-guide': (f'{scores}/sequences-3.webp', 1300, 1734, 'В. Блажевич. «Секвенции», упражнение № 1.',
                           'V. Blazhevich. Sequences, exercise 1.', 'sequences'),
        'heavy-routine': ('assets/trombonist-ladilov-shcherbinin.webp', 482, 352,
                          'К. Ладилов и В. Щербинин. Из статьи О. Макаришина, journalpro.ru.',
                          'K. Ladilov and V. Shcherbinin. From O. Makarishin’s article, journalpro.ru.', None),
        'world-practice': (f'{scores}/slide-trombone-school-1925-46.webp', 1300, 1740,
                           'В. Блажевич. «Школа для раздвижного тромбона», издание 1925 года.',
                           'V. Blazhevich. Method for Slide Trombone, 1925 edition.', 'slide-trombone-school-1925'),
        'skobelev-profile': ('assets/trombonist-skobelev.webp', 760, 950, 'Анатолий Скобелев. Фото: форум «Классика».',
                             'Anatoly Skobelev. Photograph: Klassika forum.', None),
        'rochut-1927': ('assets/bso-trombones-1928.webp', 972, 648,
                        'Тромбонисты Бостонского симфонического оркестра, 1928 год. ITA Journal, осень 1986. Скан: yeodoug.com.',
                        'Boston Symphony trombones, 1928. ITA Journal, Fall 1986. Scan: yeodoug.com.', None),
        'style-dates': (f'{scores}/concerto-2-2.webp', 1300, 1725, 'В. Блажевич. Концерт № 2, клавир. Издание 1933 года.',
                        'V. Blazhevich. Concerto No. 2, piano score. 1933 edition.', 'concerto-2'),
    }
    src, w, h, ru_credit, en_credit, score = plates[slug]
    caption = en_credit if en else ru_credit
    if score:
        label = 'View score' if en else 'Открыть ноты'
        image = f'<img src="{base}{src}" width="{w}" height="{h}" alt="">'
        image = f'<a href="../works.html#score-{score}">{image}<span>{label}</span></a>'
    else:
        label = 'Enlarge photograph' if en else 'Увеличить снимок'
        image = (f'<a class="plate-zoom" href="{base}{src}" aria-label="{label}: {caption}">'
                 f'<img src="{base}{src}" width="{w}" height="{h}" alt="{caption}" loading="lazy"></a>')
    return f'<figure>{image}<figcaption>{caption}</figcaption></figure>'


def article(slug, lang, base, scores):
    en = lang == 'en'
    info = ARTICLES[slug]
    d = info[lang]
    section = info['section']
    related = info['related']
    text = (ROOT / 'src' / lang / 'almanac' / f'{slug}.html').read_text(encoding='utf-8')
    label = 'Related reading' if en else 'Читайте также'
    source = {'works': ('Труды', 'Works'), 'listen': ('Слушать', 'Listen'),
              'schools': ('Школа и традиция', 'The school and its lineage'),
              'moscow': ('Московская школа', 'Moscow school'),
              'leningrad': ('Ленинградская школа', 'Leningrad school'),
              'us-schools': ('Американские школы', 'American schools')}[info['source']][en]
    return (f'<article class="wrap folio-article" id="{slug}">'
            f'<div class="folio-path"><a href="../almanac.html">{TITLE[en]}</a>'
            f'<a href="../almanac.html#{section}">{SECTIONS[section][en]}</a></div>'
            f'<h1 class="page-title">{escape(d["title"])}</h1>'
            f'<div class="folio-columns">{plate(slug, en, base, scores)}'
            f'<div class="study-body">{text}</div></div>'
            f'<div class="folio-related"><h2>{label}</h2>'
            f'<a href="{related}.html">{escape(ARTICLES[related][lang]["short"])}</a>'
            f'<a href="../{info["source"]}.html">{source}</a>'
            f'<a href="../almanac.html">{TITLE[en]}</a></div></article>')
