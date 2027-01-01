"""Bilingual musician directory. Render static links, including without JS."""
from html import escape
from itertools import groupby
import json
import re

CATALOGUES = {
    'wikidata': ('Wikidata', 'https://www.wikidata.org/wiki/'),
    'viaf': ('VIAF', 'https://viaf.org/viaf/'),
    'gnd': ('GND', 'https://d-nb.info/gnd/'),
    'lccn': ('LCCN', 'https://id.loc.gov/authorities/names/'),
    'isni': ('ISNI', 'https://isni.org/isni/'),
    'musicbrainz': ('MusicBrainz', 'https://musicbrainz.org/artist/'),
}


def load(path):
    rows = json.loads(path.read_text(encoding='utf-8'))
    people = {p['id']: p for p in rows}
    if len(people) != len(rows):
        raise ValueError('Duplicate person id')
    for key, p in people.items():
        if not re.fullmatch('[a-z][a-z0-9-]*', key) or key == 'index':
            raise ValueError(key)
        for system, identifier in p['authority'].items():
            if system not in CATALOGUES or not re.fullmatch('[A-Za-z0-9-]+', identifier):
                raise ValueError((key, system, identifier))
        for side, reverse in [('teacher', 'students'), ('students', 'teacher')]:
            for other in p[side]:
                if other == key or key not in people[other][reverse]:
                    raise ValueError((key, side, other))
    return people


def pages(people, lang, memoirs):
    ru = lang == 'ru'
    name, bio = ('name', 'bio') if ru else ('name_en', 'bio_en')
    title = 'Музыканты' if ru else 'Musicians'
    intro = 'Алфавитный указатель по фамилиям. Биографии, педагоги и ученики.' if ru else 'An index by surname with biographies, teachers and students.'
    def surname(p):
        return p[name].split()[-1].casefold().replace('ё', 'е').replace('ü', 'u')

    def link(p, label):
        return f'<a href="{p["id"]}.html">{escape(label)}</a>'

    sections, letters = [], []
    for letter, rows in groupby(sorted(people.values(), key=surname), lambda p: surname(p)[0].upper()):
        anchor = 'group-' + str(len(letters))
        letters.append(f'<a href="#{anchor}">{letter}</a>')
        items = []
        for p in rows:
            *first, last = p[name].split()
            label = last + (', ' + ' '.join(first) if first else '')
            items.append('<li>' + link(p, label) + '</li>')
        sections.append(f'<section id="{anchor}"><h2>{letter}</h2><ul>{"".join(items)}</ul></section>')
    yield 'index.html', title, intro, f'<h1 class="page-title">{title}</h1><p>{intro}</p><nav aria-label="{title}">{"".join(letters)}</nav><div class="names">{"".join(sections)}</div>'
    for key, p in people.items():
        body = f'<a href="index.html">← {title}</a><h1 class="page-title">{escape(p[name])}</h1>'
        years = '–'.join(p[k][:4] for k in ('born', 'died')) if p['born'] and p['died'] else ''
        if years:
            body += f'<div class="eyebrow">{years}</div>'
        articles = [memoirs[slug] for slug in p.get('memoirs', [])]
        copy = p[bio] or articles[0][lang]['lead']
        if copy.startswith(('(', '—')):
            copy = p[name] + ' ' + copy
        body += '<p>' + escape(copy) + '</p>'
        for ref in p.get('references', []):
            if not ref['url'].startswith(('https://', 'http://')):
                raise ValueError(f'Invalid reference for {key}')
            body += f'<p class="note"><a href="{escape(ref["url"])}">{escape(ref[lang])}</a></p>'
        for field, heading in [('teacher', 'Педагоги' if ru else 'Teachers'), ('students', 'Ученики' if ru else 'Students')]:
            if p[field]:
                body += f'<h2>{heading}</h2><ul>' + ''.join('<li>' + link(people[i], people[i][name]) + '</li>' for i in p[field]) + '</ul>'
        source = p.get('source')
        if not source and p['schools']:
            source = {'moscow': 'moscow', 'petersburg': 'leningrad', 'usa': 'us-schools', 'europe': 'schools'}[p['schools'][0]] + '.html'
        if source:
            more = 'К материалам о школе' if ru else 'Explore the school'
            if 'source_label' in p:
                more = p['source_label'][lang]
            body += f'<p><a href="../{escape(source)}">{escape(more)} →</a></p>'
        if articles:
            heading = 'Мемуары и интервью' if ru else 'Memoirs and interviews'
            body += f'<h2>{heading}</h2><ul>'
            for article in articles:
                href = '../memoirs/' + article['id'] + '.html'
                body += f'<li><a href="{href}">{escape(article[lang]["title"])}</a></li>'
            body += '</ul>'
        if p['authority']:
            heading = 'Международные идентификаторы' if ru else 'International identifiers'
            body += f'<h2>{heading}</h2><ul>'
            for system, identifier in p['authority'].items():
                label, base = CATALOGUES[system]
                body += f'<li><a href="{base}{identifier}">{label}: {identifier}</a></li>'
            body += '</ul>'
        yield key + '.html', p[name], copy[:155], body
