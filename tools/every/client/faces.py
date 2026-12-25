# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Facial expressions."""
import json
import os
import re
import struct

import capstone

import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
W = local_paths.WORK
SO = os.path.join(W, 'apk', 'lib_arm64-v8a_libil2cpp.so')
CCTOR = 0x295CB90
INFO_CTOR = 0x2AC46F4
FIELDS = ('brow', 'mouth', 'cheek', 'eye', 'attrib', 'dir', 'blink')


def info_rows():
    code = open(SO, 'rb').read()
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    regs, stack0, rows = {}, 0, []
    for ins in md.disasm(code[CCTOR:CCTOR + 0x80000], CCTOR):
        if ins.mnemonic == 'ret':
            break
        ops = [o.strip() for o in ins.op_str.split(',')]
        if ins.mnemonic in ('mov', 'movz', 'orr') and ops[-1].startswith('#') and ops[0][0] == 'w':
            if ins.mnemonic != 'orr' or ops[1] == 'wzr':
                regs[ops[0]] = int(ops[-1][1:], 0)
        elif ins.mnemonic == 'mov' and ops[0][0] == 'w' and ops[1] == 'wzr':
            regs[ops[0]] = 0
        elif ins.mnemonic == 'mov' and ops[0][0] == 'w' and ops[1] in regs:
            regs[ops[0]] = regs[ops[1]]
        elif ins.mnemonic == 'str' and ins.op_str.endswith('[sp]'):
            stack0 = 0 if ops[0] in ('wzr', 'xzr') else regs.get('w' + ops[0][1:], None)
        elif ins.mnemonic == 'bl':
            t = int(ops[0][1:], 0)
            if t == INFO_CTOR:
                rows.append([regs.get('w%d' % i) for i in range(1, 7)] + [stack0])
            regs = {k: v for k, v in regs.items() if int(k[1:]) >= 19}
    return rows


def blob_ints(field, n):
    """an array initialised from <PrivateImplementationDetails>.<field>: its bytes are in global-metadata.dat at the offset dump.cs notes."""
    dump = open(os.path.join(W, 'dump', 'dump.cs'), encoding='utf-8').read()
    off = int(re.search(re.escape(field) + r' /\*Metadata offset 0x([0-9A-F]+)\*/', dump).group(1), 16)
    meta = open(os.path.join(W, 'apk', 'assets_bin_Data_Managed_Metadata_global-metadata.dat'), 'rb').read()
    return list(struct.unpack_from('<%di' % n, meta, off))


def floats(rows):
    """rows of float bits (None = 0) -> floats."""
    out = []
    for r in rows:
        out.append([struct.unpack('<f', struct.pack('<I', v & 0xffffffff))[0] if isinstance(v, int) else 0.0
                    for v in (r or [])])
    return out


def main():
    t = json.load(open(os.path.join(W, 'tables', 'GirlModelTable.json'), encoding='utf-8'))
    rows = info_rows()
    consts = json.load(open(os.path.join(W, 'consts.json'), encoding='utf-8'))['CharacterFaceTypes']
    names = {v: k[21:] for k, v in consts.items() if k.startswith('FACE_EXPRESSION_TYPE_')}
    out = {'info': [dict(zip(FIELDS, r)) for r in rows], 'names': names}
    for part in ('brow', 'mouth', 'eye'):
        for girl in ('Manaka', 'Rinko', 'Nene'):
            out['%s_%s' % (part, girl)] = floats(t['m_%sRaito%s' % (part, girl)])
    for k in ('BROW_TYPE2TABLEINDEX', 'MOUTH_ANIMATION2TABLEINDEX', 'EYE_SHAPE2TABLEINDEX'):
        out[k] = blob_ints(t[k][-1]['init'][1].split('.')[-1], len(t[k]))
    json.dump(out, open(os.path.join(W, 'tables', 'faces.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print(len(rows), 'expressions; e.g.')
    for v in sorted(names)[:8]:
        if v < len(rows):
            print('  %-24s %s' % (names[v], out['info'][v]))
    print('index maps', [(k, t[k][:6]) for k in ('BROW_TYPE2TABLEINDEX', 'MOUTH_ANIMATION2TABLEINDEX', 'EYE_SHAPE2TABLEINDEX')])


if __name__ == '__main__':
    main()
