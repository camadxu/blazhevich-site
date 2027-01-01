"""Run after build.py. Check the public search surface, not the source templates."""
import hashlib
import json
from pathlib import Path
import re
import unittest


SITE = Path(__file__).resolve().parents[1] / 'site'


class SiteSearch(unittest.TestCase):
    def test_versioned_assets_match_their_contents(self):
        for name in ('search', 'search-data'):
            bundle, = (SITE / 'assets').glob(name + '.*.js')
            digest = hashlib.sha256(bundle.read_bytes()).hexdigest()[:10]
            self.assertEqual(bundle.name, f'{name}.{digest}.js')

    def test_global_entry_on_both_languages_and_nested_pages(self):
        for path in ('index.html', 'en/moscow.html', 'works.html', 'en/memoirs/scherbinin.html',
                     'news/2026-11-20.html', 'en/almanac/skobelev-profile.html'):
            with self.subTest(path=path):
                page = SITE / path
                html = page.read_text(encoding='utf-8')
                header = html.split('<header id="top-bar"', 1)[1].split('</header>', 1)[0]
                label = 'Search the site' if path.startswith('en/') else 'Поиск по сайту'
                self.assertIn(f'aria-label="{label}"', header)
                script = re.search(r'<script defer src="([^"]*/search\.[a-f0-9]+\.js)" '
                                   r'data-index="(search-data\.[a-f0-9]+\.js)"', html)
                self.assertIsNotNone(script)
                client = page.parent / script[1]
                self.assertTrue(client.is_file())
                self.assertTrue((client.parent / script[2]).is_file())

    def test_public_fragments_not_controls_or_private_files(self):
        bundles = list((SITE / 'assets').glob('search-data.*.js'))
        self.assertEqual(len(bundles), 1)
        raw = bundles[0].read_text(encoding='utf-8')
        rows = json.loads(raw.split('=', 1)[1].strip().removesuffix(';'))
        anchors = {url for url, *_ in rows}
        self.assertEqual(len(anchors), len(rows))
        for prefix in ('', 'en/'):
            for link in ('moscow.html#filippov', 'index.html#biography', 'works.html#score-concerto-2',
                         'memoirs/scherbinin.html#about', 'leningrad.html#l-piguzov'):
                self.assertTrue(prefix + link in anchors, prefix + link)
        self.assertTrue('news/2026-11-20.html#news-2026-11-20-01' in anchors)
        entries = {url: (heading, body) for url, page, heading, body in rows}
        self.assertNotIn('Голикова', entries['moscow.html#filippov-memorial'][1])
        self.assertNotIn('Added 27 November', entries['en/us-schools.html#us37'][0])
        self.assertNotIn('тромбонаКлавир', entries['works.html#score-concerto-2'][1])
        self.assertNotIn('2011Skobelev', entries['en/moscow.html#m-skobelev'][1])
        for text in ('/library/', '.php?', 'Поиск по сайту', 'Skip to content', 'not published'):
            self.assertFalse(text in raw, text)
        pages = {}
        for url in anchors:
            path, anchor = url.split('#')
            if path not in pages:
                html = (SITE / path).read_text(encoding='utf-8')
                self.assertIn('class="search-open"', html, path)
                pages[path] = re.findall(r'\bid="([^"]+)"', html)
            self.assertEqual(pages[path].count(anchor), 1, url)


if __name__ == '__main__':
    unittest.main()
