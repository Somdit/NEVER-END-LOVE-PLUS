# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Extract NLPP's real-time home-menu art (and other candidate art) to PNG."""
import os
import struct
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bclim import FMT, morton, darc_files, decode as decode_main


def decode_small(data):
    """L4 / A4 / LA4 / HILO8 bclims (bclim.py raises on these)."""
    w, h, fmt = struct.unpack_from('<HHI', data, len(data) - 0x14 + 8)
    name = FMT.get(fmt, ('?', 0))[0]
    pw = max(8, 1 << (w - 1).bit_length())
    ph = max(8, 1 << (h - 1).bit_length())
    im = Image.new('RGBA', (pw, ph))
    px = im.load()
    p = 0
    for ty in range(ph // 8):
        for tx in range(pw // 8):
            for i in range(64):
                x, y = morton(i)
                if fmt in (12, 13):
                    b = data[p >> 1]
                    v = ((b >> 4) if p & 1 else (b & 15)) * 17
                    p += 1
                    px[tx * 8 + x, ty * 8 + y] = (v, v, v, 255) if fmt == 12 else (255, 255, 255, v)
                elif fmt == 2:
                    b = data[p]
                    p += 1
                    lum, a = (b >> 4) * 17, (b & 15) * 17
                    px[tx * 8 + x, ty * 8 + y] = (lum, lum, lum, a)
                else:
                    r, g = data[p + 1], data[p]
                    p += 2
                    px[tx * 8 + x, ty * 8 + y] = (r, g, 0, 255)
    return im.crop((0, 0, w, h)), name


def decode(data):
    try:
        return decode_main(data)
    except ValueError as e:
        if 'not handled' not in str(e):
            raise
        return decode_small(data)


def main():
    out = sys.argv[1]
    rows = []
    for arc in sys.argv[2:]:
        stem = os.path.splitext(os.path.basename(arc))[0]
        rec = os.path.basename(os.path.dirname(arc))
        sec = os.path.basename(os.path.dirname(os.path.dirname(arc)))
        d = os.path.join(out, stem)
        os.makedirs(d, exist_ok=True)
        for name, blob in darc_files(open(arc, 'rb').read()):
            if not name.endswith('.bclim'):
                continue
            im, fmt = decode(blob)
            if im.size == (1, 1):
                continue
            im.save(os.path.join(d, name[:-6] + '.png'))
            rows.append('\t'.join([sec + '/' + rec + '/' + os.path.basename(arc), name,
                                   str(im.size[0]), str(im.size[1]), fmt, str(len(blob))]))
    with open(os.path.join(out, 'sources.tsv'), 'w', encoding='utf-8') as f:
        f.write('arc\ttexture\tw\th\tformat\tbytes\n' + '\n'.join(rows) + '\n')
    print(len(rows), 'textures')


if __name__ == '__main__':
    main()
