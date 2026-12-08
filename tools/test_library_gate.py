#!/usr/bin/env python3
"""Закрытая библиотека /library/ — живой тест ворот на реальном PHP (только стандартная библиотека).

Проверяет тот index.php, который уезжает в деплой (site/library/index.php), на стенде:
  domains/<домен>/public_html/library/index.php   <- копия из site/library/
  domains/<домен>/private/allow.txt, private/scores/*.pdf, private/secret.txt

CI этот тест не запускает (на раннере нет PHP), поэтому он — единственная защита ворот:
нет PHP -> выход 1, а не «SKIPPED». Запуск после сборки сайта:

    python build.py
    python tools/test_library_gate.py [S1|S2|S3|подстрока имени]

PHP ищется в env PHP_BIN, затем C:\\Users\\IAI\\Tools\\php\\php.exe, затем в PATH.
Швы: S1 POST /library/ (логика списка), S2 GET /library/?f= (доступ и обход пути),
S3 байты файла, заголовки, cookie и место в сборке.
"""
import hashlib
import datetime
import email.utils
import http.client
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
PHP_FALLBACK = r'C:\Users\IAI\Tools\php\php.exe'
ALLOWED = 'colleague@example.com'
OTHER = 'stranger@example.net'
CANARY = 'canary-9d41-allow-list-content'   # маркер содержимого allow.txt: не должен утечь
KIB = 1024
COMMON = {   # заголовки каждого ответа: имя -> подстрока значения
    'cache-control': 'no-store',
    'x-robots-tag': 'noindex',
    'x-content-type-options': 'nosniff',
    'referrer-policy': 'no-referrer',
}
CASES = []   # (шов, имя, функция)


def case(seam, name):
    def deco(fn):
        CASES.append((seam, name, fn))
        return fn
    return deco


def find_php():
    exe = os.environ.get('PHP_BIN') or (PHP_FALLBACK if os.path.isfile(PHP_FALLBACK) else '')
    if not exe:
        exe = shutil.which('php') or ''
    if not exe or not (os.path.isfile(exe) or shutil.which(exe)):
        sys.exit(f'library gate: НЕТ PHP — тест не пропущен, это провал. '
                 f'Положите php.exe в {PHP_FALLBACK} или задайте PHP_BIN.')
    return exe


def php_version(php):
    out = subprocess.run([php, '-v'], capture_output=True, text=True, timeout=30)
    return (out.stdout.splitlines() or ['?'])[0].split(' ')[1]


class Response:
    def __init__(self, status, headers, body):
        self.status, self.body = status, body
        self.headers = {}   # имя (нижний регистр) -> список значений
        for k, v in headers:
            self.headers.setdefault(k.lower(), []).append(v)
        self.cookies = self.headers.get('set-cookie', [])   # сырые строки Set-Cookie

    def header(self, name):
        vals = self.headers.get(name.lower(), [])
        return vals[0] if vals else None

    def cookie(self, name):
        """(значение, сырая строка) последней cookie с этим именем или (None, None)."""
        prefix = name + '='
        for raw in reversed(self.cookies):
            if raw.startswith(prefix):
                return raw[len(prefix):].split(';', 1)[0], raw
        return None, None

    def text(self):
        return self.body.decode('utf-8', 'replace')


class Stand:
    def __init__(self, php):
        self.php = php
        self.root = Path(tempfile.mkdtemp(prefix='blz-gate-'))
        self.home = self.root / 'domains' / 'blazhevich.tech'
        self.public = self.home / 'public_html'
        self.private = self.home / 'private'
        self.scores = self.private / 'scores'
        self.allow = self.private / 'allow.txt'
        self.log = self.root / 'php-error.log'
        (self.public / 'library').mkdir(parents=True)
        (self.scores / 'sub').mkdir(parents=True)
        self.session_dir = self.root / 'sessions'
        self.session_dir.mkdir()
        self.big = b'%PDF-1.7\n' + bytes(range(256)) * (12 * KIB) + b'%%EOF\n'   # ~3 МБ
        self.files = {
            'concerto-01.pdf': b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n' + b'small score\n' * 40,
            'Big Score.PDF': self.big,
            'Школа для тромбона.pdf': b'%PDF-1.5\n' + 'кириллица\n'.encode() * 30,
        }
        for name, data in self.files.items():
            (self.scores / name).write_bytes(data)
        (self.scores / 'notes.txt').write_text('not a score', encoding='utf-8')
        (self.scores / 'sub' / 'inner.pdf').write_bytes(b'%PDF-1.4\ninner\n')
        (self.private / 'secret.txt').write_text('top secret', encoding='utf-8')
        self.write_allow(f'# {CANARY}\n{ALLOWED}\n')
        self.proc = self.host = self.port = None

    def write_allow(self, text, encoding='utf-8', newline='\n'):
        self.allow.write_bytes(text.replace('\n', newline).encode(encoding))

    def start(self):
        src = SITE / 'library' / 'index.php'
        if not src.is_file():
            sys.exit('library gate: нет site/library/index.php — соберите сайт (python build.py).')
        shutil.copy2(src, self.public / 'library' / 'index.php')
        # Не-loopback адрес: скрипт не делает HTTPS-редирект только для 127.0.0.1/::1,
        # поэтому редирект проверяется настоящим запросом, а не подделкой адреса.
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(('10.255.255.1', 80))
        self.host = probe.getsockname()[0]
        probe.close()
        sock = socket.socket()
        sock.bind((self.host, 0))
        self.port = sock.getsockname()[1]
        sock.close()
        self.log.touch()
        self.proc = subprocess.Popen(
            [self.php, '-S', f'{self.host}:{self.port}', '-t', str(self.public),
             '-d', f'session.save_path={self.session_dir}', '-d', 'log_errors=1',
             '-d', f'error_log={self.log}'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 20
        while time.time() < deadline:
            if self.proc.poll() is not None:
                sys.exit('library gate: php -S упал при старте:\n' + self.log_text())
            try:
                self.request('HEAD', '/')
                return
            except OSError:
                time.sleep(0.2)
        sys.exit('library gate: php -S не ответил за 20 с')

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        shutil.rmtree(self.root, ignore_errors=True)

    def log_text(self):
        return self.log.read_text('utf-8', 'replace') if self.log.exists() else ''

    def request(self, method, path, body=None, cookie=None, headers=None, tls=True):
        """Запрос от «браузера». tls=True — как за TLS-терминатором (X-Forwarded-Proto: https)."""
        conn = http.client.HTTPConnection(self.host, self.port, timeout=60)
        hdrs = {'Host': f'{self.host}:{self.port}', 'Connection': 'close'}
        if tls:
            hdrs['X-Forwarded-Proto'] = 'https'
        if cookie:
            hdrs['Cookie'] = cookie
        if body is not None:
            hdrs['Content-Type'] = 'application/x-www-form-urlencoded'
        hdrs.update(headers or {})
        conn.request(method, path, body=body, headers=hdrs)
        r = conn.getresponse()
        resp = Response(r.status, r.getheaders(), r.read())
        conn.close()
        return resp

    def post_email(self, email, cookie=None, raw_body=None, **kw):
        body = raw_body if raw_body is not None else 'email=' + urllib.parse.quote(email, safe='')
        return self.request('POST', '/library/', body=body, cookie=cookie, **kw)


def login(stand):
    """Вход своим адресом: возвращает cookie для следующих запросов."""
    r = stand.post_email(ALLOWED)
    value, _ = r.cookie('blz_gate')
    assert r.status == 200 and value, f'вход должен давать 200 и cookie, а дал {r.status}'
    return 'blz_gate=' + value


def assert_common(resp, what):
    assert_no_leak(resp, what)
    for name, needle in COMMON.items():
        vals = ' | '.join(resp.headers.get(name, [])).lower()
        assert needle in vals, f'{what}: заголовок {name} должен содержать «{needle}», а там {vals!r}'


def assert_no_leak(resp, what):
    assert b'<?php' not in resp.body, f'{what}: в теле исходник PHP'
    assert not re.search(rb'(Warning|Fatal error|Notice|Deprecated):', resp.body), f'{what}: в теле ошибка PHP'
    assert CANARY.encode() not in resp.body, f'{what}: в теле содержимое allow.txt'
    assert b'top secret' not in resp.body, f'{what}: в теле содержимое secret.txt'


def assert_form(resp, what):
    assert_common(resp, what)
    assert re.search(rb'<form[^>]*method="post"', resp.body, re.I), f'{what}: в теле нет формы входа'
    assert re.search(rb'<input[^>]*name="email"', resp.body, re.I), f'{what}: в форме нет поля email'
    assert b'name="robots" content="noindex,nofollow"' in resp.body, f'{what}: нет meta robots noindex'


# ---------- S1: POST /library/ — логика списка ----------

@case('S1', 'вход по адресу из списка открывает список файлов')
def s1_login(stand):
    r = stand.post_email(ALLOWED)
    assert r.status == 200, f'статус {r.status}, а не 200'
    assert_common(r, 'вход')
    assert 'name="robots" content="noindex,nofollow"' in r.text(), 'нет meta robots noindex'
    assert re.search(r'<html[^>]*lang="ru"', r.text()), 'страница должна быть lang="ru"'
    value, _ = r.cookie('blz_gate')
    assert value, 'после входа нет cookie blz_gate'
    for name in stand.files:
        link = '?f=' + urllib.parse.quote(name, safe='')
        assert link in r.text(), f'в списке нет ссылки {link}'
    assert '?f=notes.txt' not in r.text() and 'inner.pdf' not in r.text(), 'в списке не-PDF или подпапка'

@case('S1', 'регистр и пробелы по краям адреса не мешают входу')
def s1_case_and_spaces(stand):
    r = stand.post_email('  ' + ALLOWED.upper().replace('EXAMPLE', 'Example') + ' \t')
    assert r.status == 200 and r.cookie('blz_gate')[0], f'статус {r.status}, а не 200'


@case('S1', 'BOM и CRLF в списке не мешают входу')
def s1_bom_crlf(stand):
    stand.write_allow('\ufeff# комментарий\r\n' + ALLOWED.upper() + '\r\n', newline='\r\n')
    r = stand.post_email(ALLOWED)
    assert r.status == 200 and r.cookie('blz_gate')[0], f'статус {r.status}, а не 200'


@case('S1', 'одиночный CR как конец строки читается')
def s1_cr_only(stand):
    stand.write_allow(f'{ALLOWED}\r# x\r', newline='\r')
    r = stand.post_email(ALLOWED)
    assert r.status == 200 and r.cookie('blz_gate')[0], f'статус {r.status}, а не 200'


@case('S1', 'комментарий после адреса в той же строке — адрес работает')
def s1_inline_comment(stand):
    stand.write_allow(f'{ALLOWED.upper()}  # Иван Петров\n')
    r = stand.post_email(ALLOWED)
    assert r.status == 200 and r.cookie('blz_gate')[0], f'статус {r.status}, а не 200'


@case('S1', 'адрес из комментария и пустые строки не дают входа')
def s1_comments_are_not_addresses(stand):
    stand.write_allow(f'# {ALLOWED}\n\n   \n#\t{OTHER}\n')
    r = stand.post_email(ALLOWED)
    assert r.status == 403, f'закомментированный адрес дал {r.status}, а не 403'
    assert_form(r, 'закомментированный адрес')


@case('S1', 'чужой адрес: 403, форма без списка, пауза перед отказом')
def s1_stranger(stand):
    t0 = time.time()
    r = stand.post_email(OTHER)
    elapsed = time.time() - t0
    assert r.status == 403, f'чужой адрес дал {r.status}, а не 403'
    assert_form(r, 'чужой адрес')
    for name in stand.files:
        assert name not in r.text(), f'в отказе виден файл {name}'
    assert OTHER not in r.text(), 'отказ не должен повторять введённый адрес'
    assert not r.cookies, 'при отказе cookie не ставится'
    assert elapsed >= 0.35, f'отказ пришёл слишком быстро ({elapsed:.2f} с)'


@case('S1', 'пустой адрес, без @, массив и слишком длинный — 403, а не 500')
def s1_malformed(stand):
    bodies = ['', 'email=', 'email=not-an-address', 'email=a@b', 'email%5B%5D=' + ALLOWED.replace('@', '%40'),
              'email=' + 'a' * 300 + '@example.com', 'nope=' + ALLOWED.replace('@', '%40')]
    for body in bodies:
        r = stand.post_email('', raw_body=body)
        assert r.status == 403, f'тело {body[:40]!r} дало {r.status}, а не 403'
        assert_form(r, f'тело {body[:40]!r}')


@case('S1', 'нет файла списка: 500 «Список доступа недоступен», без путей')
def s1_missing_list(stand):
    stand.allow.unlink()
    r = stand.post_email(ALLOWED)
    assert r.status == 500, f'статус {r.status}, а не 500'
    assert_no_leak(r, 'нет списка')
    assert 'Список доступа недоступен' in r.text(), 'нет сообщения о недоступном списке'
    assert str(stand.root) not in r.text() and 'private' not in r.text(), 'в теле путь'


@case('S1', 'пустой список и список из одних комментариев: 403')
def s1_empty_list(stand):
    for text in ('', '\n\n', f'# {ALLOWED}\n# {OTHER}\n'):
        stand.write_allow(text)
        r = stand.post_email(ALLOWED)
        assert r.status == 403, f'список {text!r} дал {r.status}, а не 403'


@case('S1', 'отзыв: адрес убрали из списка — сессия гасится при следующем запросе')
def s1_revoke(stand):
    cookie = login(stand)
    r = stand.request('GET', '/library/', cookie=cookie)
    assert 'concerto-01.pdf' in r.text(), 'до отзыва список должен открываться'
    stand.write_allow(f'# {ALLOWED} удалён\n')
    r = stand.request('GET', '/library/', cookie=cookie)
    assert_form(r, 'после отзыва')
    for name in stand.files:
        assert name not in r.text(), f'после отзыва виден файл {name}'
    r = stand.request('GET', '/library/?f=concerto-01.pdf', cookie=cookie)
    assert r.status == 403 and b'%PDF' not in r.body, f'после отзыва файл дал {r.status}'
    r = stand.post_email(ALLOWED, cookie=cookie)
    assert r.status == 403, f'повторный вход удалённого адреса дал {r.status}'


@case('S1', 'подложная cookie не открывает доступ и заменяется при входе')
def s1_forged_cookie(stand):
    forged = 'blz_gate=abcdefghijklmnopqrstuvwxyz012345'
    r = stand.request('GET', '/library/?f=concerto-01.pdf', cookie=forged)
    assert r.status == 403 and b'%PDF' not in r.body, f'подложная cookie дала {r.status}'
    r = stand.request('GET', '/library/', cookie=forged)
    assert_form(r, 'подложная cookie')
    value, _ = r.cookie('blz_gate')
    assert value != forged.split('=', 1)[1], 'идентификатор сессии взят из подложной cookie'


@case('S1', 'после входа выдаётся новый идентификатор сессии')
def s1_regenerate(stand):
    old = login(stand)
    r = stand.post_email(ALLOWED, cookie=old)
    assert r.status == 200, r.status
    new = 'blz_gate=' + r.cookie('blz_gate')[0]
    assert new != old, 'идентификатор сессии не обновился при входе'
    assert 'concerto-01.pdf' in stand.request('GET', '/library/', cookie=new).text(), 'новая cookie не работает'


@case('S1', 'в теле после входа нет чужих адресов списка')
def s1_no_list_leak(stand):
    stand.write_allow(f'{ALLOWED}\n{OTHER}\n')
    r = stand.post_email(ALLOWED)
    assert r.status == 200 and OTHER not in r.text(), 'в теле чужой адрес из allow.txt'


# ---------- S2: GET /library/?f= — доступ и обход пути ----------

VALID_NAMES = ['concerto-01.pdf', 'Big%20Score.PDF', '%D0%A8%D0%BA%D0%BE%D0%BB%D0%B0%20%D0%B4%D0%BB%D1%8F%20'
               '%D1%82%D1%80%D0%BE%D0%BC%D0%B1%D0%BE%D0%BD%D0%B0.pdf']   # настоящие файлы
TRAVERSALS = [   # что не должно отдаваться ни при какой сессии
    'notes.txt', 'sub%2Finner.pdf', 'sub/inner.pdf', 'secret.txt', 'allow.txt',
    '../allow.txt', '..%2Fallow.txt', '..%2F..%2Fprivate%2Fallow.txt', '..%5C..%5Cprivate%5Callow.txt',
    '%2Fetc%2Fpasswd', 'C%3A%5CWindows%5Cwin.ini', 'scores', 'sub', '.', '..', '',
    'CONCERTO-01.PDF', '%20concerto-01.pdf', 'concerto-01.pdf%00.txt', 'concerto-01.pdf.',
    'concerto-01.php', 'index.php', '%2e%2e%2f%2e%2e%2f%2e%2e%2fetc%2fpasswd',
]


def assert_refused(stand, cookie, what, names=TRAVERSALS):
    for name in names:
        r = stand.request('GET', '/library/?f=' + name, cookie=cookie)
        tag = f'{what}, f={name!r}'
        assert r.status in (403, 404), f'{tag}: статус {r.status}, а не 403/404'
        assert_no_leak(r, tag)
        assert b'%PDF' not in r.body and b'small score' not in r.body, f'{tag}: в теле PDF'
        assert b'not a score' not in r.body and b'inner' not in r.body, f'{tag}: в теле не-PDF файл'
        assert b'root:' not in r.body and b'[fonts]' not in r.body, f'{tag}: в теле системный файл'
    r = stand.request('GET', '/library/?f%5B%5D=concerto-01.pdf', cookie=cookie)
    assert r.status == 403, f'{what}, f — массив: статус {r.status}, а не 403'
    assert_no_leak(r, f'{what}, f — массив')


@case('S2', 'без сессии файл не отдаётся: 403 на любой ?f=')
def s2_no_session(stand):
    assert_refused(stand, None, 'без сессии', TRAVERSALS + VALID_NAMES)


@case('S2', 'с сессией обход пути, не-PDF, подпапка и чужие имена не отдаются')
def s2_traversal(stand):
    assert_refused(stand, login(stand), 'с сессией')


@case('S2', 'подложная cookie и cookie без входа не открывают файл')
def s2_bad_cookies(stand):
    anon = stand.request('GET', '/library/')
    assert_refused(stand, 'blz_gate=abcdefghijklmnopqrstuvwxyz012345', 'подложная cookie')
    value, _ = anon.cookie('blz_gate')
    if value:
        assert_refused(stand, 'blz_gate=' + value, 'cookie без входа')


@case('S2', 'PUT, DELETE и OPTIONS не поддерживаются: 405 с Allow')
def s2_methods(stand):
    for method in ('PUT', 'DELETE', 'OPTIONS', 'PATCH'):
        r = stand.request(method, '/library/', body='email=x')
        assert r.status == 405, f'{method} дал {r.status}, а не 405'
        assert 'GET' in (r.header('allow') or ''), f'{method}: нет заголовка Allow'
        assert_no_leak(r, method)


@case('S2', 'HTTP без TLS: 301 на тот же адрес по https')
def s2_https_redirect(stand):
    for path in ('/library/', '/library/?f=concerto-01.pdf', '/library/index.php'):
        r = stand.request('GET', path, tls=False)
        assert r.status == 301, f'{path} без TLS дал {r.status}, а не 301'
        assert r.header('location') == f'https://{stand.host}:{stand.port}' + path, \
            f'{path}: Location={r.header("location")!r}'
        assert_common(r, f'{path} без TLS')
    r = stand.post_email(ALLOWED, tls=False)
    assert r.status == 301, f'POST без TLS дал {r.status}, а не 301'
    assert not r.cookies, 'редирект не должен ставить cookie'


# ---------- S3: байты файла, заголовки, cookie, место в сборке ----------


def assert_download(stand, cookie, name, data, what):
    r = stand.request('GET', '/library/?f=' + urllib.parse.quote(name, safe=''), cookie=cookie)
    assert r.status == 200, f'{what}: статус {r.status}'
    assert_common(r, what)
    assert hashlib.sha256(r.body).hexdigest() == hashlib.sha256(data).hexdigest(), \
        f'{what}: байты файла не совпали ({len(r.body)} из {len(data)})'
    assert r.header('content-type').startswith('application/pdf'), \
        f'{what}: Content-Type={r.header("content-type")!r}'
    assert r.header('content-length') == str(len(data)), \
        f'{what}: Content-Length={r.header("content-length")!r}, ожидалось {len(data)}'
    disposition = r.header('content-disposition') or ''
    assert 'attachment' in disposition and "filename*=UTF-8''" in disposition, \
        f'{what}: Content-Disposition={disposition!r}'


@case('S3', 'файл отдаётся целиком и с правильными заголовками')
def s3_small_file(stand):
    assert_download(stand, login(stand), 'concerto-01.pdf', stand.files['concerto-01.pdf'], 'малый файл')


@case('S3', 'файл 3 МБ с пробелом в имени и расширением .PDF отдаётся без обрезания')
def s3_big_file(stand):
    name = 'Big Score.PDF'
    assert len(stand.files[name]) >= 3 * 1024 * KIB, 'файл должен быть не меньше 3 МБ'
    assert_download(stand, login(stand), name, stand.files[name], 'большой файл')


@case('S3', 'файл с кириллическим именем отдаётся целиком')
def s3_cyrillic_file(stand):
    if os.name == 'nt':   # имена в UTF-8 на Windows зависят от кодовой страницы — гоняется вне nt
        print('       (Windows: пропуск кириллического имени)')
        return
    name = 'Школа для тромбона.pdf'
    assert_download(stand, login(stand), name, stand.files[name], 'кириллическое имя')


@case('S3', 'cookie: HttpOnly, Secure, SameSite=Lax, путь /library, 30 дней')
def s3_cookie_flags(stand):
    value, raw = stand.post_email(ALLOWED).cookie('blz_gate')
    low = (raw or '').lower()
    assert value and re.fullmatch(r'[a-z0-9,-]{22,128}', value), f'значение cookie {value!r}'
    for flag in ('secure', 'httponly', 'samesite=lax', 'path=/library'):
        assert flag in low, f'в cookie нет «{flag}»: {raw!r}'
    m = re.search(r'expires=([^;]+)', low)
    assert m, f'у cookie нет срока: {raw!r}'
    days = (email.utils.parsedate_to_datetime(m.group(1)) - datetime.datetime.now(datetime.timezone.utc)).days
    assert 29 <= days <= 30, f'срок cookie {days} дн., а не 30'


@case('S3', 'анонимный GET отдаёт форму без cookie и без сессии')
def s3_anonymous_page(stand):
    for _ in stand.session_dir.iterdir():   # сессии прошлых тестов — не доказательство
        _.unlink()
    r = stand.request('GET', '/library/')
    assert r.status == 200, f'статус {r.status}, а не 200'
    assert_form(r, 'анонимная страница')
    assert not r.cookies, 'анонимному посетителю ставится cookie'
    assert not list(stand.session_dir.iterdir()), 'анонимному посетителю создана сессия'


@case('S3', 'HEAD отдаёт заголовки без тела')
def s3_head(stand):
    r = stand.request('HEAD', '/library/')
    assert r.status == 200 and r.body == b'', f'HEAD: статус {r.status}, тело {len(r.body)} байт'
    assert r.header('content-type').startswith('text/html'), 'HEAD: Content-Type'


@case('S3', 'сборка: site/library/index.php = источнику, /library/ закрыт в robots.txt')
def s3_build(stand):
    src, built = ROOT / 'src' / 'library' / 'index.php', SITE / 'library' / 'index.php'
    assert built.is_file() and built.read_bytes() == src.read_bytes(), 'site/library/index.php отличается от src'
    robots = SITE / 'robots.txt'
    sitemap = SITE / 'sitemap.xml'
    if robots.is_file():   # robots.txt и sitemap.xml появляются только в release-сборке
        assert re.search(r'^Disallow: /library/$', robots.read_text('utf-8'), re.M), \
            f'robots.txt без Disallow: /library/:\n{robots.read_text("utf-8")}'
        assert '/library/' not in sitemap.read_text('utf-8'), '/library/ попал в sitemap'
    else:
        print('       (черновая сборка: robots.txt нет — строка Disallow проверяется на release-сборке)')
    for page in SITE.rglob('*.html'):
        assert not re.search(r'href="[^"]*/library/', page.read_text('utf-8', 'replace')), \
            f'публичная страница ссылается на /library/: {page.name}'
    assert [p.name for p in (SITE / 'library').iterdir()] == ['index.php'], 'в site/library лишние файлы'


def main():
    php = find_php()
    only = sys.argv[1:]
    stand = Stand(php)
    failures = ran = 0
    stand.start()
    try:
        for seam, name, fn in CASES:
            if only and not any(o == seam or o in name for o in only):
                continue
            ran += 1
            try:
                fn(stand)
                print(f'[ok]   {seam} {name}')
            except AssertionError as e:
                failures += 1
                print(f'[FAIL] {seam} {name}\n       {e}')
            except Exception as e:   # noqa: BLE001 — любая поломка стенда считается провалом
                failures += 1
                print(f'[FAIL] {seam} {name}\n       {type(e).__name__}: {e}')
            stand.write_allow(f'# {CANARY}\n{ALLOWED}\n')   # тесты меняют список — вернуть
        log = stand.log_text().strip()
    finally:
        stand.stop()
    print(f'library gate: {ran - failures}/{ran} passed, PHP {php_version(php)}')
    if log:
        print('--- php log (хвост) ---\n' + log[-1500:])
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
