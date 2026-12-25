"""Проверка публичных адресов кошельков для страницы «Поддержать проект» (data/donate.json).

Сборка останавливается на адресе с опечаткой: перевод по неверному адресу не вернуть. Проверяются формат
и контрольная сумма там, где она есть в самом адресе: Base58Check (Bitcoin, Tron), Bech32/Bech32m (Bitcoin bc1…),
CRC-16 (TON). Для Ethereum-адресов проверяется только формат: их контрольная сумма считается Keccak-256,
которого нет в стандартной библиотеке. Только стандартная библиотека; приватные ключи не нужны.
Адреса — строчными буквами (так их показывают кошельки); Monero не поддержан: у него другая кодировка Base58.

  python wallet_address.py <chain> <address>   → «ок» или сообщение об ошибке
"""
import base64, binascii, hashlib, re, sys

CHAINS = ('btc', 'tron', 'eth', 'ton')
B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'


def _b58decode(text, size):
    """Base58 → ровно size байт; None, если есть посторонний знак или длина не сходится."""
    if not text or any(ch not in B58 for ch in text):
        return None
    number = 0
    for ch in text:
        number = number * 58 + B58.index(ch)
    body = (b'\x00' * (len(text) - len(text.lstrip('1')))
            + number.to_bytes((number.bit_length() + 7) // 8, 'big'))
    return body if len(body) == size else None


def _b58check(address, version):
    """Адрес с контрольной суммой sha256(sha256(payload))[:4]: 20 байт данных или None."""
    body = _b58decode(address, 25)
    if body is None or body[0] != version:
        return None
    return body[1:-4] if hashlib.sha256(hashlib.sha256(body[:-4]).digest()).digest()[:4] == body[-4:] else None


_BECH32 = 'qpzry9x8gf2tvdw0s3jn54khce6mua7l'


def _bech32(address):
    """Bitcoin bc1…: Bech32 для версии 0 (BIP-173), Bech32m для Taproot (BIP-350). True или False."""
    if address != address.lower() or len(address) > 90:
        return False
    data = address[3:]
    if len(data) < 7 or any(ch not in _BECH32 for ch in data):
        return False
    values = [3, 3, 0, 2, 3] + [_BECH32.index(ch) for ch in data]   # первые пять — hrp_expand('bc')
    version = values[5]
    checksum = 1
    for value in values:
        top = checksum >> 25
        checksum = (checksum & 0x1ffffff) << 5 ^ value
        for i, generator in enumerate((0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3)):
            checksum ^= generator if (top >> i) & 1 else 0
    if checksum != (1 if version == 0 else 0x2bc830a3) or version > 1:   # Bech32 для версии 0, Bech32m для Taproot
        return False
    accumulator = bits = size = 0
    for value in values[6:-6]:
        accumulator = (accumulator << 5) | value
        bits += 5
        while bits >= 8:
            bits -= 8
            size += 1
    if bits >= 5 or accumulator & ((1 << bits) - 1):
        return False
    return size == 32 or version == 0 and size == 20


_ETH = re.compile(r'0x[0-9a-fA-F]{40}')
_TON_RAW = re.compile(r'(?:0|-1):[0-9a-fA-F]{64}')
_TON_FRIENDLY = re.compile(r'[EU][Qf][A-Za-z0-9+/]{46}')


def check(chain, address):
    """Сообщение об ошибке для неверного адреса или None, если адрес верный."""
    if not isinstance(address, str) or not address or address != address.strip() or any(ch.isspace() for ch in address):
        return 'адрес — строка без пробелов по краям и внутри'
    if chain == 'btc':
        if address.startswith('bc1'):
            return None if _bech32(address) else 'контрольная сумма Bech32 не сходится или неверна длина программы'
        if address[0] == '1':
            return None if _b58check(address, 0x00) else 'контрольная сумма не сходится (это не адрес P2PKH)'
        if address[0] == '3':
            return None if _b58check(address, 0x05) else 'контрольная сумма не сходится (это не адрес P2SH)'
        return 'Bitcoin: адрес начинается с 1, 3 или bc1 (основная сеть)'
    if chain == 'tron':
        if address[0] == 'T':
            return None if _b58check(address, 0x41) else 'контрольная сумма не сходится (это не адрес Tron)'
        return 'Tron: адрес начинается с T'
    if chain == 'eth':
        return None if _ETH.fullmatch(address) else 'Ethereum: 0x и 40 шестнадцатеричных знаков'
    if chain == 'ton':
        if _TON_RAW.fullmatch(address):
            return None
        if _TON_FRIENDLY.fullmatch(address):
            body = base64.b64decode(address, validate=True)
            if binascii.crc_hqx(body[:34], 0) == int.from_bytes(body[34:], 'big') and body[:2] == b'\x11\x00':
                return None
            return 'контрольная сумма CRC-16 не сходится или это не адрес основной сети'
        return 'TON: 0: и 64 шестнадцатеричных знака либо адрес из 48 знаков на E… или U…'
    return f'неизвестная сеть {chain!r}; допустимы: {", ".join(CHAINS)}'


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] not in CHAINS:
        raise SystemExit(__doc__)
    problem = check(sys.argv[1], sys.argv[2])
    print(problem or 'ок')
    sys.exit(1 if problem else 0)
