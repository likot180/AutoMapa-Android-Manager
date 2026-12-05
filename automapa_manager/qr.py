"""Minimalny generator kodów QR (tryb bajtowy, korekcja błędów M, wersje 1-6) – bez zależności zewnętrznych.

Wystarcza dla kodu parowania Wi-Fi (``WIFI:T:ADB;S:...;P:...;;``, ok. 50 znaków).
``make_matrix(text)`` zwraca listę wierszy z wartościami True (ciemny moduł) / False.
"""
from __future__ import annotations

# wersja -> (bajty korekcji na blok, liczba bloków, bajty danych na blok) dla poziomu M
_EC_M = {1: (10, 1, 16), 2: (16, 1, 28), 3: (26, 1, 44), 4: (18, 2, 32), 5: (24, 2, 43), 6: (16, 4, 27)}
_ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34]}

# tablice GF(256), wielomian 0x11D
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = [1]
    for i in range(ec_len):
        nxt = [0] * (len(gen) + 1)
        for j, g in enumerate(gen):
            nxt[j] ^= g
            nxt[j + 1] ^= _EXP[_LOG[g] + i] if g else 0
        gen = nxt
    rem = [0] * ec_len
    for b in data:
        factor = b ^ rem[0]
        rem = rem[1:] + [0]
        if factor:
            for i in range(ec_len):
                if gen[i + 1]:
                    rem[i] ^= _EXP[_LOG[gen[i + 1]] + _LOG[factor]]
    return rem


def _encode_codewords(data: bytes, version: int) -> list[int]:
    ec_len, blocks, per_block = _EC_M[version]
    capacity = blocks * per_block
    bits = "0100" + format(len(data), "08b") + "".join(format(b, "08b") for b in data)
    if len(bits) > capacity * 8:
        raise ValueError("too long")
    bits += "0" * min(4, capacity * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    cw = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    pad = (0xEC, 0x11)
    while len(cw) < capacity:
        cw.append(pad[(len(cw) - len(bits) // 8) % 2])
    chunks = [cw[i * per_block:(i + 1) * per_block] for i in range(blocks)]
    ecs = [_rs_remainder(c, ec_len) for c in chunks]
    out = [chunks[b][i] for i in range(per_block) for b in range(blocks)]
    out += [ecs[b][i] for i in range(ec_len) for b in range(blocks)]
    return out


def _format_bits(mask: int) -> int:
    data = (0b00 << 3) | mask  # poziom M = 00
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    return ((data << 10) | rem) ^ 0x5412


_MASKS = [
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
]


def _penalty(m: list[list[bool]]) -> int:
    n = len(m)
    score = 0
    for grid in (m, [list(col) for col in zip(*m)]):
        for row in grid:
            run, prev = 1, row[0]
            for v in row[1:]:
                if v == prev:
                    run += 1
                else:
                    score += run - 2 if run >= 5 else 0
                    run, prev = 1, v
            score += run - 2 if run >= 5 else 0
            s = "".join("1" if v else "0" for v in row)
            score += 40 * (s.count("10111010000") + s.count("00001011101"))
    for r in range(n - 1):
        for c in range(n - 1):
            if m[r][c] == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1]:
                score += 3
    dark = sum(v for row in m for v in row)
    score += 10 * (abs(dark * 20 - n * n * 10) // (n * n))
    return score


def make_matrix(text: str) -> list[list[bool]]:
    data = text.encode("utf-8")
    version = next((v for v in sorted(_EC_M) if len(data) <= _EC_M[v][1] * _EC_M[v][2] - 2), None)
    if version is None:
        raise ValueError("text too long for the built-in QR encoder")
    n = 17 + 4 * version
    mod = [[False] * n for _ in range(n)]
    func = [[False] * n for _ in range(n)]  # moduły funkcyjne – nie podlegają maskowaniu

    def put(r: int, c: int, v: bool) -> None:
        if 0 <= r < n and 0 <= c < n:
            mod[r][c] = v
            func[r][c] = True

    def finder(r0: int, c0: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                inside = 0 <= dr <= 6 and 0 <= dc <= 6
                dark = inside and (dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4))
                put(r0 + dr, c0 + dc, dark)

    finder(0, 0)
    finder(0, n - 7)
    finder(n - 7, 0)
    for i in range(8, n - 8):  # linie synchronizacji
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    pos = _ALIGN[version]
    for r in pos:
        for c in pos:
            if func[r][c]:
                continue  # koliduje z wzorcem wyszukiwania
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    put(r + dr, c + dc, max(abs(dr), abs(dc)) != 1)
    put(n - 8, 8, True)  # ciemny moduł
    for i in range(9):  # zarezerwuj pola informacji o formacie
        func[8][i] = func[i][8] = True
    for i in range(8):
        func[8][n - 1 - i] = func[n - 1 - i][8] = True

    # dane: zygzak od prawego dolnego rogu
    bits = [(cw >> (7 - i)) & 1 for cw in _encode_codewords(data, version) for i in range(8)]
    coords = []
    col, up = n - 1, True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(n - 1, -1, -1) if up else range(n)
        for r in rows:
            for c in (col, col - 1):
                if not func[r][c]:
                    coords.append((r, c))
        up = not up
        col -= 2
    for i, (r, c) in enumerate(coords):
        mod[r][c] = bool(bits[i]) if i < len(bits) else False

    best = None
    for mask, fn in enumerate(_MASKS):
        cand = [row[:] for row in mod]
        for r, c in coords:
            if fn(r, c):
                cand[r][c] = not cand[r][c]
        f = _format_bits(mask)
        for i in range(15):
            bit = bool((f >> i) & 1)
            if i < 6:
                cand[i][8] = bit
            elif i == 6:
                cand[7][8] = bit
            elif i == 7:
                cand[8][8] = bit
            elif i == 8:
                cand[8][7] = bit
            else:
                cand[8][14 - i] = bit
            if i < 8:
                cand[8][n - 1 - i] = bit
            else:
                cand[n - 15 + i][8] = bit
        score = _penalty(cand)
        if best is None or score < best[0]:
            best = (score, cand)
    return best[1]
