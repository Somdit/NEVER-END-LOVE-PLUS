# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Dump the key frames of BCLAN layout animations (in a darc), to cite NLPP's own timings."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bclim import darc_files

FLPA = ['transX', 'transY', 'transZ', 'rotX', 'rotY', 'rotZ', 'scaleX', 'scaleY', 'sizeW', 'sizeH']
FLVC = ['LT.r', 'LT.g', 'LT.b', 'LT.a', 'RT.r', 'RT.g', 'RT.b', 'RT.a', 'LB.r', 'LB.g', 'LB.b', 'LB.a',
        'RB.r', 'RB.g', 'RB.b', 'RB.a', 'alpha']


def parse(b):
    p = b.find(b'pai1')
    frames, loop = struct.unpack_from('<HB', b, p + 8)
    ntex, nent, eoff = struct.unpack_from('<HHI', b, p + 12)
    tex = []
    for i in range(ntex):
        s = p + 20 + struct.unpack_from('<I', b, p + 20 + 4 * i)[0]
        tex.append(b[s:b.find(b'\0', s)].decode('ascii', 'replace'))
    out = {'frames': frames, 'loop': loop, 'textures': tex, 'entries': []}
    for k in range(nent):
        e = p + struct.unpack_from('<I', b, p + eoff + 4 * k)[0]
        name = b[e:e + 20].split(b'\0')[0].decode('ascii', 'replace')
        ntag = b[e + 20]
        tags = []
        for t in range(ntag):
            tg = e + struct.unpack_from('<I', b, e + 24 + 4 * t)[0]
            magic = b[tg:tg + 4].decode('ascii', 'replace')
            n = b[tg + 4]
            for c in range(n):
                cv = tg + struct.unpack_from('<I', b, tg + 8 + 4 * c)[0]
                idx, target, typ = b[cv], b[cv + 1], b[cv + 2]
                nkeys = struct.unpack_from('<H', b, cv + 4)[0]
                koff = cv + struct.unpack_from('<I', b, cv + 8)[0]
                keys = []
                for i in range(nkeys):
                    if typ == 2:
                        keys.append(struct.unpack_from('<fff', b, koff + 12 * i))
                    else:
                        f, v = struct.unpack_from('<fH', b, koff + 8 * i)
                        keys.append((f, v))
                names = FLPA if magic in ('FLPA', 'CLPA') else FLVC if magic in ('FLVC', 'CLVC') else None
                tname = names[target] if names and target < len(names) else str(target)
                tags.append((magic, tname, typ, keys))
        out['entries'].append((name, tags))
    return out


def main():
    arc = sys.argv[1]
    subs = sys.argv[2:]
    for name, b in darc_files(open(arc, 'rb').read()):
        if not name.endswith('.bclan') or (subs and not any(s in name for s in subs)):
            continue
        a = parse(b)
        print('%s  frames %d loop %d' % (name, a['frames'], a['loop']))
        for ent, tags in a['entries']:
            for magic, tname, typ, keys in tags:
                ks = ' '.join('(%g:%g)' % (k[0], round(k[1], 2)) for k in keys)
                print('   %-24s %s %-7s %s' % (ent, magic, tname, ks))


if __name__ == '__main__':
    main()
