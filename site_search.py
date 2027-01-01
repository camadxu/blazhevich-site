"""Search assets for the public, rendered archive. No access to the library or source data."""
import hashlib
import json
from html import unescape
from html.parser import HTMLParser


class Fragments(HTMLParser):
    """Index the reader's text by existing link targets, never attributes or markup."""
    void = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
    ignore = {'nav', 'button', 'script', 'style', 'dialog', 'form', 'svg', 'template', 'summary'}
    headings = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}

    def __init__(self, path):
        super().__init__()
        self.home = path in ('index.html', 'en/index.html')
        self.skip = 0
        self.caption = False
        self.heading = None
        self.anchor = 'main'
        self.parents = []
        self.sections = {}

    def handle_starttag(self, tag, attrs):
        if tag in self.void:
            if tag == 'br':
                self.handle_data(' ')
            return
        attr = dict(attrs)
        anchor = attr.get('id')
        classes = set(attr.get('class', '').split())
        # News on the home page repeats the dated issues in a collapsed, filtered list.
        if (self.skip or tag in self.ignore or 'hidden' in attr or attr.get('aria-hidden') == 'true'
                or classes & {'crumb', 'sr', 'pager', 'dossier-toc', 'hero', 'bio-start', 'ref'}
                or anchor in ('contents', 'archive') or (self.home and anchor == 'news')):
            self.skip += 1
            return
        # A heading labels its following siblings. Other IDs (e.g. a portrait or a
        # reference) only label their own contents, never the rest of the page.
        self.parents.append(None if tag in self.headings else self.anchor)
        if anchor and tag not in ('span', 'a', 'strong') and not anchor.endswith('-title'):
            self.anchor = anchor
        if tag == 'figcaption':
            self.caption = True
        if tag in self.headings or (self.caption and tag == 'b'):
            if self.anchor not in self.sections or not self.sections[self.anchor][0]:
                self.heading = tag
            else:
                self.handle_data(' ')
        if tag in {'p', 'li', 'tr', 'td', 'th', 'div', 'section', 'article', 'figure', 'blockquote'}:
            self.handle_data(' ')

    def handle_endtag(self, tag):
        if tag in self.void:
            return
        if self.skip:
            self.skip -= 1
            return
        if tag == self.heading:
            self.heading = None
        if tag == 'figcaption':
            self.caption = False
        if tag in self.headings or tag in {'p', 'div', 'li', 'figcaption'}:
            self.handle_data(' ')
        previous = self.parents.pop()
        if previous is not None:
            self.anchor = previous

    def handle_data(self, data):
        if self.skip:
            return
        title, body = self.sections.setdefault(self.anchor, ([], []))
        parts = title if self.heading else body
        if parts and parts[-1][-1:].isalnum() and data[:1].isalnum():
            parts.append(' ')
        parts.append(data)


def fragments(path, html):
    page = unescape(html.split('<title>', 1)[1].split('</title>', 1)[0]).removesuffix(' — Blazhevich')
    reader = Fragments(path)
    reader.feed(html.split('<main id="main">', 1)[1].split('</main>', 1)[0])
    reader.close()
    for anchor, parts in reader.sections.items():
        heading, text = (' '.join(''.join(part).split()) for part in parts)
        if heading or text:
            yield (path + '#' + anchor, page, heading, text)


def asset(out, name, source):
    data = source.encode('utf-8')
    digest = hashlib.sha256(data).hexdigest()[:10]
    filename = f'{name}.{digest}.js'
    (out / 'assets' / filename).write_bytes(data)
    return filename


def install(out, pages, script):
    rows = []
    for path in sorted(pages):
        if path not in ('news/index.html', 'en/news/index.html'):
            rows.extend(fragments(path, (out / path).read_text(encoding='utf-8')))
    # Loaded only on demand. A classic local script also works in file:// previews.
    data = json.dumps(rows, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    index = asset(out, 'search-data', 'document.currentScript.rows=' + data + ';\n')
    client = asset(out, 'search', script)
    for path, prefix in pages.items():
        page = out / path
        html = page.read_text(encoding='utf-8')
        tag = f'<script defer src="{prefix}assets/{client}" data-index="{index}"></script>'
        page.write_text(html.replace('</head>', tag + '\n</head>', 1), encoding='utf-8')
