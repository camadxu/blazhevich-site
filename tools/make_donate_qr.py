"""QR-коды адресов из data/donate.json → assets/donate/<id>.svg (запускать после смены адреса или добавления монеты).

    py -X utf8 tools/make_donate_qr.py

Матрицу модулей считает библиотека qrcode (pip install qrcode) — зависимость только этой команды: сборка и CI
берут готовые SVG. Картинку собирает сам скрипт: белое поле, Quiet Zone 4 модуля, модули цветом текста сайта,
без метаданных — файл получается одинаковым при каждой генерации (сборка детерминирована).
В корневой <svg> пишется data-payload="<адрес>": tools/check_site.py сверяет его с data/donate.json,
чтобы картинка не разошлась с текстом."""
import json
import pathlib

import qrcode

ROOT = pathlib.Path(__file__).resolve().parents[1]
INK = '#2b1d10'   # --ink из src/style.css


def svg(address):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0)   # светлые поля добавляет картинка
    qr.add_data(address)
    qr.make(fit=True)
    size = qr.modules_count + 8   # Quiet Zone: по четыре светлых модуля с каждой стороны
    path = ''
    for y, row in enumerate(qr.modules):
        x = 0
        while x < len(row):
            if not row[x]:
                x += 1
                continue
            run = 1
            while x + run < len(row) and row[x + run]:   # горизонтальный ряд тёмных модулей — одним прямоугольником
                run += 1
            path += f'M{x + 4} {y + 4}h{run}v1h-{run}z'
            x += run
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="168" height="168" '
            f'shape-rendering="crispEdges" data-payload="{address}"><rect width="{size}" height="{size}" fill="#fff"/>'
            f'<path fill="{INK}" d="{path}"/></svg>\n')


if __name__ == '__main__':
    coins = json.loads((ROOT / 'data' / 'donate.json').read_text(encoding='utf-8'))['coins']
    (ROOT / 'assets' / 'donate').mkdir(exist_ok=True)
    for coin in coins:
        if coin.get('qr'):
            (ROOT / coin['qr']).write_text(svg(coin['address']), encoding='utf-8', newline='\n')
            print(coin['qr'], coin['address'])
