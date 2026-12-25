# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Run a class's static constructor (arm64, libil2cpp.so) symbolically and print what it leaves in the class's static fields."""
import json
import os
import re
import struct
import sys

import capstone
import numpy as np

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
W = local_paths.WORK
SO = os.path.join(W, 'apk', 'lib_arm64-v8a_libil2cpp.so')
ARRAY_NEW = 0x15423a8


DATA_VA, DATA_SHIFT = 0x43a7078, 0x10000
RELA, RELASZ = 0xa6c8, 0x14d4a88


def relocs(code):
    """R_AARCH64_RELATIVE targets: (sorted addresses, values)."""
    r = np.frombuffer(code[RELA:RELA + RELASZ], dtype='<u8').reshape(-1, 3)
    r = r[(r[:, 1] & 0xffffffff) == 1027]
    o = np.argsort(r[:, 0])
    return r[o, 0], r[o, 2]


class Arr(list):
    pass


class Obj(dict):
    pass


def load():
    j = json.load(open(os.path.join(W, 'dump', 'script.json'), encoding='utf-8'))
    strings = {e['Address']: e['Value'] for e in j['ScriptString']}
    meta = {e['Address']: e['Name'] for e in j['ScriptMetadata']}
    methods = {e['Address']: e['Name'] for e in j['ScriptMethod']}
    return strings, meta, methods


def find_cctor(cls):
    lines = open(os.path.join(W, 'dump', 'dump.cs'), encoding='utf-8').read().split('\n')
    fields, rva, inside = {}, None, False
    for i, line in enumerate(lines):
        if re.match(r'(?:\w+ )*class %s\b' % re.escape(cls), line):
            inside = True
            continue
        if inside:
            m = re.match(r'\t(?:\w+ )*?(?:static )(?:readonly )?(\S+) (\w+); // 0x([0-9A-F]+)', line)
            if m and 'static' in line:
                fields[int(m.group(3), 16)] = (m.group(2), m.group(1))
            m = re.match(r'\t// RVA: 0x([0-9A-F]+)', line)
            if m:
                rva = int(m.group(1), 16)
            if '.cctor()' in line:
                return fields, rva
            if line == '}':
                inside = False
    raise SystemExit('no cctor for ' + cls)


def run(code, rva, strings, meta, methods):
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    ins_at = {}
    for ins in md.disasm(code[rva:rva + 0x400000], rva):
        ins_at[ins.address] = ins
        if ins.mnemonic == 'ret':
            break
    end = max(ins_at)
    throws = set()
    for a, n in methods.items():
        if 'Exception' in n and ('Throw' in n or 'throw' in n):
            throws.add(a)
    R = {}
    statics = {}
    lo, hi = min(meta), max(meta) + 8
    rel_at, rel_val = relocs(code)
    calls = []

    def reg(t):
        t = t.strip()
        if t in ('wzr', 'xzr'):
            return 0
        return R.get(t[1:])

    def setr(t, v):
        t = t.strip()
        if t in ('wzr', 'xzr'):
            return
        if v is None:
            R.pop(t[1:], None)
        else:
            R[t[1:]] = v

    def num(t):
        return int(t.strip().lstrip('#'), 0)

    def read_at(addr):
        if addr in strings:
            return ('S', strings[addr])
        if addr in meta:
            return ('T', meta[addr])
        if lo <= addr < hi:
            return ('T', hex(addr))
        k = np.searchsorted(rel_at, addr)
        if k < len(rel_at) and rel_at[k] == addr:
            return int(rel_val[k])
        off = addr - DATA_SHIFT if addr >= DATA_VA else addr
        if 0 <= off < len(code) - 8:
            return struct.unpack_from('<Q', code, off)[0]
        return None

    def store(base, off, v, size):
        if isinstance(base, Arr):
            k = (off - 0x20) // size
            if k < 0:
                return
            while len(base) <= k:
                base.append(None)
            base[k] = v
        elif isinstance(base, Obj):
            base[off] = v

    def mem(t):
        m = re.match(r'\[(\w+)(?:, #(-?0x[0-9a-f]+|-?\d+))?\](!?)$', t.strip())
        return m.group(1), int(m.group(2), 0) if m.group(2) else 0

    pc = rva
    unknown_calls = {}
    while pc <= end:
        ins = ins_at.get(pc)
        if ins is None:
            break
        pc += 4
        mn = ins.mnemonic
        ops = [o.strip() for o in re.split(r',(?![^\[]*\])', ins.op_str)] if ins.op_str else []
        if mn == 'ret':
            break
        if mn in ('mov', 'movz') and len(ops) == 2:
            setr(ops[0], num(ops[1]) if ops[1].startswith('#') else reg(ops[1]))
        elif mn == 'movn':
            setr(ops[0], ~num(ops[1]))
        elif mn == 'movk':
            v = reg(ops[0])
            sh = num(ops[2].split('#')[1]) if len(ops) > 2 else 0
            if isinstance(v, int):
                setr(ops[0], (v & ~(0xffff << sh)) | (num(ops[1]) << sh))
        elif mn == 'orr' and len(ops) == 3 and ops[1] in ('wzr', 'xzr') and ops[2].startswith('#'):
            setr(ops[0], num(ops[2]))
        elif mn == 'adrp':
            setr(ops[0], num(ops[1]))
        elif mn == 'add' and len(ops) == 3 and ops[2].startswith('#') and isinstance(reg(ops[1]), int):
            setr(ops[0], reg(ops[1]) + num(ops[2]))
        elif mn in ('ldr', 'ldur', 'ldrb', 'ldrsw') and len(ops) == 2 and ops[1].startswith('['):
            b, d = mem(ops[1])
            bv = R.get(b[1:])
            v = None
            if isinstance(bv, int):
                v = read_at(bv + d)
            elif isinstance(bv, tuple) and bv[0] == 'T' and d == 0xb8:
                v = statics.setdefault(bv[1], Obj())
            elif isinstance(bv, Arr) and d == 0x18:
                v = len(bv)
            elif isinstance(bv, (Arr, Obj)) and d >= 0x10:
                v = bv[(d - 0x20) // 8] if isinstance(bv, Arr) and 0 <= (d - 0x20) // 8 < len(bv) else \
                    bv.get(d) if isinstance(bv, Obj) else None
            setr(ops[0], v)
        elif mn in ('str', 'stur', 'strb', 'strh') and len(ops) == 2:
            b, d = mem(ops[1])
            size = {'strb': 1, 'strh': 2}.get(mn, 8 if ops[0][0] == 'x' else 4)
            store(R.get(b[1:]), d, reg(ops[0]), size)
        elif mn == 'stp' and len(ops) == 3:
            b, d = mem(ops[2])
            size = 8 if ops[0][0] == 'x' else 4
            for k in range(2):
                store(R.get(b[1:]), d + size * k, reg(ops[k]), size)
        elif mn == 'bl':
            t = num(ops[0])
            name = methods.get(t, hex(t))
            if t in throws or 'Throw' in name or name.startswith('0x152'):
                continue
            args = [R.get('%d' % i) for i in range(8)]
            if 'InitializeArray' in name and isinstance(args[0], Arr):
                args[0].append(('init', args[1]))
            for i in range(19):
                R.pop('%d' % i, None)
            res = Obj()
            res['call'] = name
            if isinstance(args[0], Obj) and '.ctor' in name:
                args[0]['ctor'] = name
                args[0]['args'] = args[1:4]
            elif t == ARRAY_NEW and isinstance(args[1], int):
                res = Arr()
                res.klass = args[0]
                res.extend([None] * args[1])
            unknown_calls[name] = unknown_calls.get(name, 0) + 1
            R['0'] = res
        elif mn == 'b' and ops:
            t = num(ops[0])
            if t > ins.address:
                pc = t
        elif mn.startswith(('cmp', 'tst', 'cb', 'tb', 'b.', 'nop', 'sub sp')):
            pass
        elif ops and ops[0][:1] in 'wx' and not ops[0].startswith('[') and mn not in ('cmp', 'cmn', 'tst'):
            setr(ops[0], None)
    return statics, unknown_calls


def plain(v):
    if isinstance(v, Arr):
        return [plain(x) for x in v]
    if isinstance(v, Obj):
        return {str(k): ([plain(a) for a in x] if k == 'args' else plain(x)) for k, x in v.items()
                if k not in ('call', 'ctor')}
    if isinstance(v, tuple):
        if v[0] == 'init':
            return {'init': v[1]}
        return v[1] if v[0] == 'S' else '<%s>' % (v[1],)
    return v


def main():
    cls = sys.argv[1]
    code = open(SO, 'rb').read()
    strings, meta, methods = load()
    fields, rva = find_cctor(cls)
    statics, calls = run(code, rva, strings, meta, methods)
    mine = [v for k, v in statics.items() if k.endswith('.' + cls + '_TypeInfo') or k == cls + '_TypeInfo']
    print('static blocks:', {k: len(v) for k, v in statics.items()})
    if not mine and len(statics) == 1:
        mine = list(statics.values())
    mine = mine[0] if mine else Obj()
    out = {}
    for off, (name, typ) in sorted(fields.items()):
        out[name] = plain(mine.get(off))
    p = sys.argv[2] if len(sys.argv) > 2 else os.path.join(W, 'tables', cls + '.json')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    for name, v in out.items():
        print(name, type(v).__name__, (len(v) if isinstance(v, (list, dict)) else v))
    print('calls', sorted(calls.items(), key=lambda x: -x[1])[:8])


if __name__ == '__main__':
    main()
