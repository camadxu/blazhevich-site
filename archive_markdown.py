"""Text alternatives for an explicit allowlist of public archive pages."""
import re
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from archive_info import EMAIL


class Reader(HTMLParser):
    blocks = {'section', 'p', 'article', 'div', 'blockquote', 'figure', 'li', 'tr', 'br', 'dt', 'dd'}

    def __init__(self, url):
        super().__init__()
        self.url = url
        self.parts = []
        self.link = ''
        self.skip = ''

    def handle_starttag(self, tag, attrs):
        if self.skip:
            return
        attr = dict(attrs)
        if tag == 'span' and attr.get('class') == 'sr':
            self.parts.append(' ')
        elif tag in ('nav', 'script', 'style', 'button', 'svg', 'template'):
            self.skip = tag
        elif tag in self.blocks:
            self.parts.append('\n- ' if tag == 'li' else '\n')
        elif tag in ('td', 'th'):
            self.parts.append(' | ')
        elif tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            level = int(attr.get('aria-level') or tag[1])
            self.parts.append('\n' + '#' * max(2, level) + ' ')
        elif tag == 'a' and attr.get('href'):
            url = urljoin(self.url, attr['href'])
            if urlsplit(url).scheme in ('http', 'https', 'mailto') and '/library/' not in url:
                self.link = url.replace('(', '%28').replace(')', '%29').replace(' ', '%20')
                self.parts.append('[')
        elif tag == 'img' and self.link and attr.get('alt'):
            self.parts.append(attr['alt'])

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip:
                self.skip = ''
        elif tag == 'a' and self.link:
            self.parts.append(f']({self.link})')
            self.link = ''
        elif tag in self.blocks or tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(re.sub(r'\s+', ' ', data).replace('<', '&lt;'))

    def render(self):
        rows = (' '.join(row.split()) for row in ''.join(self.parts).splitlines())
        return '\n\n'.join(row for row in rows if row and row != '-')


def export(out, domain, twins):
    guide = ['# Blazhevich', '', '> Independent bilingual archive about Vladislav Blazhevich (1881–1942), '
             'trombonist, teacher and composer. Biography, scores, recordings and sources.', '',
             f'Corrections and rights inquiries: {EMAIL}']
    for folder, language in [('', 'Русский'), ('en/', 'English')]:
        guide.extend(['', '## ' + language, ''])
        for name in ['index.html', *sorted(twins)]:
            path = out / folder / name
            html = path.read_text(encoding='utf-8')
            title = unescape(html.split('<title>', 1)[1].split('</title>', 1)[0])
            url = domain + '/' + folder + name
            reader = Reader(url)
            reader.feed(html.split('<main id="main">', 1)[1].split('</main>', 1)[0])
            reader.close()
            text = reader.render()
            if EMAIL not in text:
                text += f'\n\n[{EMAIL}](mailto:{EMAIL})'
            target = path.with_suffix('.md')
            target.write_text(f'# {title}\n\n<{url}>\n\n{text}\n', encoding='utf-8')
            guide.append(f'- [{title}]({domain}/{target.relative_to(out).as_posix()})')
    (out / 'llms.txt').write_text('\n'.join(guide) + '\n', encoding='utf-8')
