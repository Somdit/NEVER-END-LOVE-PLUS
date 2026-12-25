# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The scripts' constants, with their values."""
import json
import os
import re
from collections import defaultdict

import capstone
from capstone import arm64_const as A

import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
W = local_paths.WORK
SO = os.path.join(W, 'apk', 'lib_arm64-v8a_libil2cpp.so')
NS = '// Namespace: ScriptPlay.Includes'


def classes():
    """[(class name, {offset: (field name, type)}, cctor rva)]."""
    out, cur = [], None
    rva = None
    ns = None
    for line in open(os.path.join(W, 'dump', 'dump.cs'), encoding='utf-8'):
        if line.startswith('// Namespace:'):
            ns = line.strip()
            continue
        m = re.match(r'(?:public |internal |private )*(?:static |sealed |abstract )*class (\w+)', line)
        if m and not line.startswith('\t'):
            cur = None
            if ns == NS:
                cur = [m.group(1), {}, None]
                out.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r'\t\w[\w ]*static readonly (\S+) (\w+); // 0x([0-9A-F]+)', line)
        if m:
            cur[1][int(m.group(3), 16)] = (m.group(2), m.group(1))
            continue
        m = re.match(r'\t// RVA: 0x([0-9A-F]+)', line)
        if m:
            rva = int(m.group(1), 16)
            continue
        if '.cctor()' in line:
            cur[2] = rva
    return [tuple(c) for c in out]


def run(md, code, rva, fields):
    """{field offset: value} stored by the constructor at rva."""
    regs, statics, out = {}, set(), {}
    num = lambda t: int(t, 0)
    for ins in md.disasm(code[rva:rva + 0x200000], rva):
        mn, ops = ins.mnemonic, [o.strip() for o in re.split(r',(?![^\[]*\])', ins.op_str)]
        if mn == 'ret':
            break
        d = ops[0][1:] if ops and ops[0][:1] in 'wx' else None
        if mn in ('mov', 'movz') and len(ops) == 2 and ops[1].startswith('#'):
            regs[d] = num(ops[1][1:])
        elif mn == 'movn' and len(ops) == 2 and ops[1].startswith('#'):
            regs[d] = ~num(ops[1][1:])
        elif mn == 'movk' and d in regs:
            sh = num(ops[2].split('#')[1]) if len(ops) > 2 else 0
            regs[d] = (regs[d] & ~(0xffff << sh)) | (num(ops[1][1:]) << sh)
        elif mn == 'orr' and len(ops) == 3 and ops[1] in ('wzr', 'xzr') and ops[2].startswith('#'):
            regs[d] = num(ops[2][1:])
        elif mn == 'ldr' and len(ops) == 2 and ops[1].startswith('['):
            regs.pop(d, None)
            m = re.match(r'\[(\w+), #(0x\w+|\d+)\]$', ops[1])
            if m and num(m.group(2)) == 0xb8:
                statics.add(d)
            else:
                statics.discard(d)
        elif mn in ('str', 'stur', 'stp'):
            m = re.match(r'\[(\w+)(?:, #(-?0x\w+|-?\d+))?\]$', ops[-1])
            if not m or m.group(1)[1:] not in statics:
                continue
            off = num(m.group(2)) if m.group(2) else 0
            srcs = ops[:-1]
            size = 8 if srcs[0][0] == 'x' else 4
            for k, r in enumerate(srcs):
                v = 0 if r in ('wzr', 'xzr') else regs.get(r[1:])
                o = off + size * k
                if v is None:
                    out[o] = None
                    if size == 8:
                        out[o + 4] = None
                    continue
                parts = [v & 0xffffffff, (v >> 32) & 0xffffffff] if size == 8 else [v & 0xffffffff]
                for j, x in enumerate(parts):
                    out[o + 4 * j] = x - (1 << 32) if x & 0x80000000 else x
        elif mn in ('bl', 'blr'):
            regs = {r: v for r, v in regs.items() if not (r.isdigit() and int(r) < 19)}
            statics.clear()
        elif d is not None and mn not in ('cmp', 'cmn', 'tst', 'cbz', 'cbnz', 'tbz', 'tbnz'):
            regs.pop(d, None)
            statics.discard(d)
    return out


def main():
    code = open(SO, 'rb').read()
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    md.detail = True
    result, unresolved = {}, defaultdict(int)
    for name, fields, rva in classes():
        if not fields or rva is None:
            continue
        stores = run(md, code, rva, fields)
        vals = {}
        for off, (fname, ftype) in sorted(fields.items()):
            v = stores.get(off)
            if v is None or ftype not in ('int', 'uint', 'short', 'ushort', 'byte', 'long'):
                unresolved[name] += 1
                continue
            vals[fname] = v
        if name.startswith('lp2_flag_'):
            cls_no = sorted(c[0] for c in classes() if c[0].startswith('lp2_flag_')).index(name) + 1
            for k, (off, (fname, ftype)) in enumerate(sorted(fields.items())):
                vals.setdefault(fname, cls_no << 16 | k)
        if name == 'Character':
            for i, g in enumerate(('TKN', 'KBY', 'ANG')):
                for pre in ('GIRL_', 'CHARA_', 'MSG_BY_', 'MSG_'):
                    vals.setdefault(pre + g, i)
                vals.setdefault('CHARA_%d' % i, i)
            vals.setdefault('GIRL_MAX', 3)
        result[name] = vals
        print('%-24s %5d fields, %5d resolved' % (name, len(fields), len(vals)))
    json.dump(result, open(os.path.join(W, 'consts.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('unresolved', dict(unresolved))


if __name__ == '__main__':
    main()
