# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Make an IPS patch for New Love Plus+'s code.bin that lets the game play added voices."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
CODE = local_paths.CODE_BIN
BASE = 0x100000

EX_SITES = {
    0x6d7c24: 'voice play request (0x6d7c04): bhs reject',
    0x6d8724: 'voice loader, index read (0x6d854c): bge reject',
    0x6f3bd8: 'lipsync start (0x6f3b..): bhs reject',
    0x6f4160: 'lipsync request (0x6f4140): bhs reject',
}
EX_LIP_DEVICE = (0x6f4898, 0xe3a00002, 0xe3a00000, 'lip manager ctor: Ex lip file device 2 -> 0')
COUNT_LITERALS = {
    0x6d7d14: 'voice play request bound',
    0x6d879c: 'voice loader bound',
    0x6f3d98: 'lipsync start bound',
    0x6f42dc: 'lipsync request bound',
}


def u32(code, addr):
    return struct.unpack_from('<I', code, addr - BASE)[0]


def ips(records):
    out = bytearray(b'PATCH')
    for off, data in sorted(records):
        if off >= 1 << 24 or off == 0x454f46:
            raise ValueError('offset %#x not representable in IPS' % off)
        out += struct.pack('>I', off)[1:] + struct.pack('>H', len(data)) + data
    out += b'EOF'
    return bytes(out)


def make(mode='ex', count=None):
    code = open(CODE, 'rb').read()
    recs = []
    if mode == 'ex':
        for a, why in sorted(EX_SITES.items()):
            w = u32(code, a)
            if (w & 0x0ff0ffff) not in (0x03500211, 0x03700211):
                raise SystemExit('unexpected instruction %#010x at %#x (%s) - wrong code.bin?' % (w, a, why))
            nw = (w & 0xfffff000) | 0x412
            recs.append((a - BASE, struct.pack('<I', nw)))
            print('%#x  %#010x -> %#010x  %s' % (a, w, nw, why))
        a, old, new, why = EX_LIP_DEVICE
        w = u32(code, a)
        if w != old:
            raise SystemExit('unexpected instruction %#010x at %#x (%s) - wrong code.bin?' % (w, a, why))
        recs.append((a - BASE, struct.pack('<I', new)))
        print('%#x  %#010x -> %#010x  %s' % (a, w, new, why))
    elif mode == 'base':
        if not count or count <= 0x169ee:
            raise SystemExit('base mode needs a clip count above 92654')
        for a, why in sorted(COUNT_LITERALS.items()):
            w = u32(code, a)
            if w != 0x169ee:
                raise SystemExit('literal at %#x is %#x, expected 0x169ee (%s)' % (a, w, why))
            recs.append((a - BASE, struct.pack('<I', count)))
            print('%#x  0x169ee -> %#x  %s' % (a, count, why))
    else:
        raise SystemExit('mode must be ex or base')
    return ips(recs)


def main(argv):
    if argv and argv[0] in ('-h', '--help'):
        print(__doc__)
        return
    mode = argv[0] if argv else 'ex'
    count = None
    rest = argv[1:]
    if mode == 'base':
        if not rest:
            raise SystemExit('base N [out.ips]')
        count = int(rest[0], 0)
        rest = rest[1:]
    out = rest[0] if rest else os.path.join(local_paths.WORK, 'nlpp', 'dlc',
                                            'code_exvoice.ips' if mode == 'ex' else 'code_basevoice.ips')
    data = make(mode, count)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, 'wb') as f:
        f.write(data)
    print('wrote %s (%d bytes)' % (out, len(data)))


if __name__ == '__main__':
    main(sys.argv[1:])
