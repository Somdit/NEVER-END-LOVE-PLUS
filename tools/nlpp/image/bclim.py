# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""BCLIM (and darc holding them) -> PNG, for looking at NLPP's UI art."""
import os
import struct
import sys

from PIL import Image

FMT = {0: ('L8', 8), 1: ('A8', 8), 2: ('LA4', 8), 3: ('LA8', 16), 4: ('HILO8', 16), 5: ('RGB565', 16),
       6: ('RGB8', 24), 7: ('RGBA5551', 16), 8: ('RGBA4', 16), 9: ('RGBA8', 32), 10: ('ETC1', 4),
       11: ('ETC1A4', 8), 12: ('L4', 4), 13: ('A4', 4)}


def morton(i):
    """index inside an 8x8 tile -> (x, y)."""
    x = (i & 1) | ((i >> 1) & 2) | ((i >> 2) & 4)
    y = ((i >> 1) & 1) | ((i >> 2) & 2) | ((i >> 3) & 4)
    return x, y


def pixel(fmt, d, p):
    if fmt == 5:
        v = struct.unpack_from('<H', d, p)[0]
        return ((v >> 11) * 255 // 31, ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31, 255)
    if fmt == 6:
        b, g, r = d[p], d[p + 1], d[p + 2]
        return (r, g, b, 255)
    if fmt == 7:
        v = struct.unpack_from('<H', d, p)[0]
        return ((v >> 11) * 255 // 31, ((v >> 6) & 31) * 255 // 31, ((v >> 1) & 31) * 255 // 31, 255 * (v & 1))
    if fmt == 8:
        v = struct.unpack_from('<H', d, p)[0]
        return ((v >> 12) * 17, ((v >> 8) & 15) * 17, ((v >> 4) & 15) * 17, (v & 15) * 17)
    if fmt == 9:
        a, b, g, r = d[p], d[p + 1], d[p + 2], d[p + 3]
        return (r, g, b, a)
    if fmt == 3:
        a, l = d[p], d[p + 1]
        return (l, l, l, a)
    if fmt in (0, 1):
        v = d[p]
        return (v, v, v, 255) if fmt == 0 else (255, 255, 255, v)
    return (255, 0, 255, 255)


ETC_MOD = [(2, 8), (5, 17), (9, 29), (13, 42), (18, 60), (24, 80), (33, 106), (47, 183)]


def etc1_block(word):
    """one ETC1 4x4 block (u64) -> 16 (r, g, b), index = x * 4 + y."""
    hi, lo = word >> 32, word & 0xffffffff
    flip, diff = hi & 1, (hi >> 1) & 1
    t1, t2 = (hi >> 5) & 7, (hi >> 2) & 7
    if diff:
        def c5(v, d):
            d = d - 8 if d & 4 else d
            return (v + d) & 31
        r1, g1, b1 = (hi >> 27) & 31, (hi >> 19) & 31, (hi >> 11) & 31
        r2, g2, b2 = c5(r1, (hi >> 24) & 7), c5(g1, (hi >> 16) & 7), c5(b1, (hi >> 8) & 7)
        ex = lambda v: (v << 3) | (v >> 2)
        base = [(ex(r1), ex(g1), ex(b1)), (ex(r2), ex(g2), ex(b2))]
    else:
        ex = lambda v: v * 17
        base = [(ex((hi >> 28) & 15), ex((hi >> 20) & 15), ex((hi >> 12) & 15)),
                (ex((hi >> 24) & 15), ex((hi >> 16) & 15), ex((hi >> 8) & 15))]
    out = []
    for x in range(4):
        for y in range(4):
            i = x * 4 + y
            sub = (y >= 2) if flip else (x >= 2)
            tbl = ETC_MOD[t1 if sub == 0 else t2]
            msb, lsb = (lo >> (16 + i)) & 1, (lo >> i) & 1
            mod = [tbl[0], tbl[1], -tbl[0], -tbl[1]][lsb | (msb << 1)]
            out.append(tuple(max(0, min(255, c + mod)) for c in base[sub]))
    return out


def decode_etc(data, w, h, alpha):
    pw = 1 << (w - 1).bit_length()
    ph = 1 << (h - 1).bit_length()
    im = Image.new('RGBA', (pw, ph))
    px = im.load()
    p = 0
    for ty in range(ph // 8):
        for tx in range(pw // 8):
            for bx, by in ((0, 0), (4, 0), (0, 4), (4, 4)):
                a = struct.unpack_from('<Q', data, p)[0] if alpha else None
                if alpha:
                    p += 8
                cols = etc1_block(struct.unpack_from('<Q', data, p)[0])
                p += 8
                for x in range(4):
                    for y in range(4):
                        av = ((a >> ((x * 4 + y) * 4)) & 15) * 17 if alpha else 255
                        px[tx * 8 + bx + x, ty * 8 + by + y] = cols[x * 4 + y] + (av,)
    return im.crop((0, 0, w, h))


def decode(data):
    if data[-0x28:-0x24] != b'CLIM':
        raise ValueError('not a BCLIM')
    w, h, fmt = struct.unpack_from('<HHI', data, len(data) - 0x14 + 8)
    name, bpp = FMT.get(fmt, ('?', 0))
    if fmt in (10, 11):
        return decode_etc(data, w, h, fmt == 11), name
    if fmt in (12, 13, 2, 4):
        raise ValueError('format %s not handled' % name)
    pw = 1 << (w - 1).bit_length()
    ph = 1 << (h - 1).bit_length()
    im = Image.new('RGBA', (pw, ph))
    px = im.load()
    step = bpp // 8
    p = 0
    for ty in range(ph // 8):
        for tx in range(pw // 8):
            for i in range(64):
                x, y = morton(i)
                px[tx * 8 + x, ty * 8 + y] = pixel(fmt, data, p)
                p += step
    return im.crop((0, 0, w, h)), name


def darc_files(data):
    """(name, bytes) of each file in a darc."""
    to, tl = struct.unpack_from('<II', data, 0x10)
    n = struct.unpack_from('<I', data, to + 8)[0]
    names_at = to + 12 * n
    out = []
    for k in range(n):
        noff, off, size = struct.unpack_from('<III', data, to + 12 * k)
        is_dir = noff & 0x01000000
        noff &= 0xFFFFFF
        end = data.find(b'\0\0', names_at + noff)
        while (end - names_at - noff) % 2:
            end = data.find(b'\0\0', end + 1)
        name = data[names_at + noff:end].decode('utf-16le', 'replace')
        if not is_dir:
            out.append((name, data[off:off + size]))
    return out


def main():
    src, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    data = open(src, 'rb').read()
    files = darc_files(data) if data[:4] == b'darc' else [(os.path.basename(src), data)]
    for name, blob in files:
        if not name.endswith('.bclim'):
            continue
        im, fmt = decode(blob)
        p = os.path.join(out, name[:-6] + '.png')
        im.save(p)
        print(p, im.size, fmt)


if __name__ == '__main__':
    main()
