"""HTTP-проверка собранных нот. PHP отправляет письма только в локальную ловушку."""
import http.cookiejar
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
PDFS = sorted((ROOT / 'files').glob('*.pdf'))


def browser():
    return build_opener(ProxyHandler({}), HTTPCookieProcessor(http.cookiejar.CookieJar()))


class ScoreAccess(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        php = os.environ.get('PHP_BIN') or shutil.which('php')
        if not php or not PDFS:
            raise RuntimeError('Нужны PHP и файлы реестра')
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.mail = Path(tmp.name) / 'mail.txt'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            addr = '127.0.0.1:%d' % sock.getsockname()[1]
        cls.base = 'http://' + addr
        # No real SMTP or production settings. Even a missing sendmail fails locally.
        cmd = f'"{sys.executable}" "{Path(__file__).resolve()}" --capture'
        proc = subprocess.Popen([php, '-n', '-d', 'SMTP=127.0.0.1', '-d', 'smtp_port=1',
                                 '-d', f"sendmail_path='{cmd}'", '-d', 'sys_temp_dir=' + tmp.name,
                                 '-d', 'session.save_path=' + tmp.name, '-S', addr, '-t', str(SITE)],
                                cwd=tmp.name, env={**os.environ, 'CAPTURE_DIR': tmp.name}, stderr=subprocess.DEVNULL)
        cls.addClassCleanup(proc.wait, 5)
        cls.addClassCleanup(proc.terminate)
        for _ in range(60):
            try:
                browser().open(cls.base + '/works.html', timeout=2).close()
                return
            except OSError:
                time.sleep(.05)
        raise RuntimeError('Не запустился PHP или нет сборки')

    def request(self, client, path, **form):
        data = urlencode(form).encode() if form else None
        try:
            r = client.open(self.base + '/' + path, data, timeout=10)
        except HTTPError as exc:
            r = exc
        with r:
            return r.status, r.headers, r.read()

    def test_old_direct_urls_never_serve_pdf(self):
        for pdf in PDFS:
            status, _, body = self.request(browser(), 'files/' + pdf.name)
            self.assertEqual(status, 404, pdf.name)
            self.assertNotIn(b'%PDF-', body)

    def form(self, client, path, status=200, **post):
        result, headers, body = self.request(client, path, **post)
        self.assertEqual(result, status)
        self.assertIn('no-store', headers.get('Cache-Control', ''))
        self.assertNotIn(b'%PDF-', body)
        token = re.search(rb'name="csrf" value="([a-f0-9]+)"', body)
        self.assertIsNotNone(token, 'Нет формы подтверждения')
        assert token
        return token[1].decode(), body

    def start(self, client, path, email):
        token, body = self.form(client, path)
        self.assertIn(b'name="email"', body)
        self.mail.unlink(missing_ok=True)
        token, body = self.form(client, path, csrf=token, email=email)
        self.assertIn(b'name="code"', body)
        message = self.mail.read_bytes()
        self.assertIn(email.encode(), message)
        match = re.search(rb'\b[0-9]{6}\b', message)
        assert match, 'Нет кода в письме'
        self.assertFalse(match[0] in body)
        return token, match[0].decode()

    def test_attempt_limit_and_resend_across_browsers(self):
        path = 'files/' + PDFS[-1].name + '.php'
        client = browser()
        token, _ = self.form(client, path)
        self.form(client, path, 422, csrf=token, email='not-an-address')
        token, code = self.start(client, path, 'limit@example.test')
        for _ in range(5):
            _, body = self.form(client, path, 422, csrf=token, code='123456' if code != '123456' else '123457')
        self.assertIn(b'name="email"', body)
        self.form(client, path, 422, csrf=token, code=code)
        other = browser()
        token, _ = self.form(other, path)
        self.mail.unlink()
        self.form(other, path, 429, csrf=token, email='Limit@example.test')
        self.assertFalse(self.mail.exists())

    def test_verified_browser_only(self):
        path = 'files/' + PDFS[0].name + '.php?lang=en'
        client = browser()
        token, code = self.start(client, path, 'reader@example.test')
        other = browser()
        _, body = self.form(other, path)
        self.assertIn(b'lang="en"', body)
        self.form(other, path, 403, csrf=token, code=code)
        self.form(client, path, 422, csrf=token, code='000000' if code != '000000' else '000001')
        for pdf in PDFS:
            link = 'files/' + pdf.name + '.php'
            self.form(other, link)
            status, headers, data = (self.request(client, path, csrf=token, code=code)
                                     if pdf == PDFS[0] else self.request(client, link))
            self.assertEqual(status, 200)
            self.assertEqual(headers['Content-Type'], 'application/pdf')
            self.assertIn('no-store', headers['Cache-Control'])
            self.assertIn(pdf.name, headers['Content-Disposition'])
            self.assertTrue(data == pdf.read_bytes(), pdf.name)
        self.form(other, path)


if __name__ == '__main__':
    if sys.argv[1:] == ['--capture']:
        (Path(os.environ['CAPTURE_DIR']) / 'mail.txt').write_bytes(sys.stdin.buffer.read())
    else:
        unittest.main()
