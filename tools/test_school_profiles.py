"""Content regressions for the school biographies (stdlib only)."""
from html.parser import HTMLParser
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Nodes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.nodes = []

    def handle_starttag(self, tag, attrs):
        node = {'tag': tag, 'attrs': dict(attrs), 'text': ''}
        self.nodes.append(node)
        if tag not in {'br', 'hr', 'img', 'meta', 'link', 'input', 'source', 'wbr'}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]['tag'] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        for node in self.stack:
            node['text'] += data


def read(relative):
    return (ROOT / relative).read_text(encoding='utf-8')


def parse(relative):
    parser = Nodes()
    parser.feed(read(relative))
    return parser.nodes


class SchoolProfiles(unittest.TestCase):
    def test_malyukh_is_one_attributed_note_not_a_personal_chapter(self):
        source = read('src/ru/schools.html')
        matches = [node for node in parse('src/ru/schools.html')
                   if node['attrs'].get('id') == 'malyukh']
        self.assertEqual(len(matches), 1)
        note = matches[0]
        self.assertEqual(note['tag'], 'p')
        self.assertIn('note', note['attrs'].get('class', '').split())
        self.assertIn('Коршунов', note['text'])
        self.assertIn('По сведениям владельца сайта', note['text'])
        self.assertLess(len(note['text']), 350)
        self.assertNotIn('Вне двух столиц', source)
        self.assertNotIn('Брассиссимо', source)

    def test_batashev_honoured_title_is_linked_in_both_school_summaries(self):
        for relative, name, title in (
            ('src/ru/schools.html', 'Виктор Борисович Баташёв', 'заслуженный артист'),
            ('src/en/page.html', 'Viktor Borisovich Batashev', 'Honoured Artist'),
        ):
            with self.subTest(page=relative):
                notes = [node for node in parse(relative)
                         if node['tag'] == 'p' and name in node['text']
                         and title in node['text']]
                self.assertTrue(notes, 'the short school summary must distinguish the title')
                self.assertIn('https://www.mosconsv.ru/ru/eventdet/120631', read(relative))

    def test_verified_school_facts_are_sourced_in_both_languages(self):
        decrees = ('/acts/bank/24274', '/acts/bank/11005', '/acts/bank/21144')
        for language, schools, title in (
            ('ru', 'src/ru/schools.html', 'Заслуженный работник культуры РСФСР'),
            ('en', 'src/en/page.html', 'Honoured Cultural Worker of the RSFSR'),
        ):
            with self.subTest(language=language):
                school_source = read(schools)
                for decree in decrees:
                    self.assertIn(decree, school_source)
                for source in (school_source, read(f'src/{language}/moscow.html')):
                    self.assertIn('/acts/bank/505/print', source)
                    self.assertIn(title, source)
        self.assertNotIn('Окончание консерватории, класс в училище', read('src/ru/moscow.html'))
        self.assertNotIn('списки народных артистов РФ (Турусин', read('src/ru/moscow.html'))

    def test_piguzov_belongs_to_the_leningrad_school(self):
        for language, overview, name in (
            ('ru', 'src/ru/schools.html', 'Пигузов'),
            ('en', 'src/en/page.html', 'Piguzov'),
        ):
            with self.subTest(language=language):
                leningrad = f'src/{language}/leningrad.html'
                moscow = f'src/{language}/moscow.html'
                profiles = [node for node in parse(leningrad)
                            if node['tag'] == 'article' and name in node['text']]
                self.assertEqual(len(profiles), 1)
                for year in ('1964', '1987'):
                    self.assertIn(year, profiles[0]['text'])
                target = 'leningrad.html#' + profiles[0]['attrs']['id']
                for page in (overview, moscow):
                    self.assertTrue(any(node['attrs'].get('href') == target and name in node['text']
                                        for node in parse(page)), page)
                for node in parse(moscow):
                    if node['tag'] in {'li', 'tr', 'h3', 'h4'}:
                        self.assertNotIn(name, node['text'])
                for page in (overview, leningrad):
                    self.assertIn('gudi1991.ucoz.ru/', read(page))
                    self.assertIn('/acts/bank/24274', read(page))
                self.assertIn('/staff/artists/Tromboni/pigusov', read(leningrad))


if __name__ == '__main__':
    unittest.main()
