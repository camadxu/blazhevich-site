"""Check the bilingual musician directory after build.py (stdlib only)."""
from html.parser import HTMLParser
from pathlib import Path
import unittest

SITE = Path(__file__).resolve().parents[1] / 'site'


class Card(HTMLParser):
    def __init__(self, directory, slug):
        super().__init__()
        self.links = {}
        self.text = ''
        self.href = None
        html = (directory / (slug + '.html')).read_text(encoding='utf-8')
        self.feed(html.split('<main id="main">', 1)[1].split('</main>', 1)[0])
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.href = dict(attrs)['href']
            self.links[self.href] = ''

    def handle_endtag(self, tag):
        if tag == 'a':
            self.href = None

    def handle_data(self, data):
        self.text += data
        if self.href:
            self.links[self.href] += data


class Musicians(unittest.TestCase):
    def test_directory_leads_to_named_profiles_and_their_sources(self):
        cases = [
            ('rochut', 'Рошю', 'Rochut', '1927', ['almanac/rochut-1927.html', 'memoirs/double-valve.html']),
            ('gibson', 'Гибсон', 'Gibson', '1955', ['memoirs/bso1986.html', 'memoirs/yeo-two-orchestras.html']),
            ('bollinger', 'Боллинджер', 'Bollinger', '1986', ['us-schools.html#us-curtis']),
        ]
        for prefix in ('', 'en'):
            directory = SITE / prefix / 'people'
            index = Card(directory, 'index')
            for slug, ru, en, year, sources in cases:
                with self.subTest(prefix=prefix, slug=slug):
                    surname = en if prefix else ru
                    self.assertIn(surname, index.links.get(slug + '.html', ''))
                    page = Card(directory, slug)
                    self.assertIn(surname, page.text)
                    self.assertIn(year, page.text)
                    for source in sources:
                        self.assertTrue(page.links.get('../' + source))

    def test_identifiers_link_to_the_musicians_own_catalogue_records(self):
        records = {
            'Wikidata': 'https://www.wikidata.org/wiki/Q4087931',
            'VIAF': 'https://viaf.org/viaf/102464988',
            'GND': 'https://d-nb.info/gnd/124206786',
            'LCCN': 'https://id.loc.gov/authorities/names/n82144281',
            'ISNI': 'https://isni.org/isni/0000000110014674',
            'MusicBrainz': 'https://musicbrainz.org/artist/6b08b761-4344-447f-9b48-e9e2104d4401',
        }
        for prefix, heading in [('', 'Международные идентификаторы'), ('en', 'International identifiers')]:
            with self.subTest(prefix=prefix):
                directory = SITE / prefix / 'people'
                page = Card(directory, 'blazhevich')
                self.assertIn(heading, page.text)
                for label, url in records.items():
                    self.assertIn(label, page.links.get(url, ''))
                    self.assertIn(url.rsplit('/', 1)[1], page.links[url])
                self.assertNotIn(heading, Card(directory, 'piguzov').text)


if __name__ == '__main__':
    unittest.main()
