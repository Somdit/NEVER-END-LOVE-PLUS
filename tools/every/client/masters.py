# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Decrypt LovePlus EVERY's master data tables."""
import hashlib
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from faces import blob_ints

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
W = local_paths.WORK
SRC = os.path.join(W, 'master')
OUT = os.path.join(SRC, 'json')

KEY_FIELDS = {
    'CardMaster': '2EDBACB31483A8926BB92F2B0B1C0C4BCF0B2F6D',
    'SfxMaster': '43699A87DD04579B0FDF0883E9B4E2A542779A9A',
    'AssetMaster': '6A8C24C4E8EF9AEECF2749DB94C2A117937ED4F1',
    'BlackWordMaster': '674DA6BFEE75002AEF3698EA9B0FBEB7D67E2661',
    'DateCommandMaster': 'D9E5610029C066DFA8DA801DEAFCBCA04488BD34',
    'MapMaster': 'AC2890A55214569F8537E8860BD83325491A9E63',
    'ModelMaster': 'BDEDF6ED439FA8C56AE4CC12FA7951D16A6D5A71',
    'SchoolCommandKindMaster': '8BFB8E702212048E541AB7862040724A4529B514',
    'SchoolDeckRestrictMaster': '0DC64D346C39DF33D9F720E04CA77538EDB673A0',
    'SeasonMaster': '112616F61B2E2C9140C57FE79F91D253CED1A943',
    'StillMaster': '8216F0F3EE854FB346E4A8358F10F61F204A9BDF',
    'TipsMaster': '9DAC575AECB36E35BF8F5AD7B725384472FB7026',
    'WhiteWordMaster': '006BAB66149745B676E15202D40EE677BB369BD3',
}


PLAIN = ('MasterSettings', 'MstLovePlusTimeTable', 'cloth_master_data')


def extract_raw(bindata, out):
    """the masters' TextAssets of bindata -> out/<Name>.raw (only files holding a master's name are loaded)."""
    import UnityPy
    from lpe import script_bytes
    names = sorted(set(KEY_FIELDS) | set(PLAIN))
    keys = [n.encode('ascii') for n in names]
    found = {}
    for fn in sorted(os.listdir(bindata)):
        path = os.path.join(bindata, fn)
        with open(path, 'rb') as f:
            data = f.read()
        if not any(k in data for k in keys):
            continue
        for ob in UnityPy.load(data).objects:
            if ob.type.name != 'TextAsset':
                continue
            ta = ob.read()
            stem = ta.m_Name[:-4] if ta.m_Name.endswith('.bin') else ta.m_Name
            if stem not in names:
                continue
            raw = script_bytes(ta)
            if stem in found and found[stem][1] != raw:
                raise SystemExit('%s: two different TextAssets (%s, %s)' % (stem, found[stem][0], fn))
            found[stem] = (fn, raw)
    missing = [n for n in names if n not in found]
    if missing:
        raise SystemExit('masters not found in %s: %s' % (bindata, ', '.join(missing)))
    os.makedirs(out, exist_ok=True)
    for stem, (fn, raw) in sorted(found.items()):
        with open(os.path.join(out, stem + '.raw'), 'wb') as f:
            f.write(raw)
        print('%-26s %8d  %s' % (stem, len(raw), fn))


def _gmul(a, b):
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        hi = a & 0x80
        a = (a << 1) & 0xff
        if hi:
            a ^= 0x1b
        b >>= 1
    return p


def _sboxes():
    inv_of = [0] * 256
    for x in range(1, 256):
        for c in range(1, 256):
            if _gmul(x, c) == 1:
                inv_of[x] = c
                break
    s = []
    for x in range(256):
        b = inv_of[x]
        r = b
        for k in range(1, 5):
            r ^= ((b << k) | (b >> (8 - k))) & 0xff
        s.append(r ^ 0x63)
    si = [0] * 256
    for x in range(256):
        si[s[x]] = x
    return s, si


SBOX, INV_SBOX = _sboxes()
_SI = np.array(INV_SBOX, dtype=np.uint8)
_MUL = {k: np.array([_gmul(x, k) for x in range(256)], dtype=np.uint8) for k in (9, 11, 13, 14)}
NB = 8
SHIFTS = (0, 1, 3, 4)


def _expand_key(key):
    """round keys as an array (Nr+1, 4 rows, NB columns)."""
    nk = len(key) // 4
    nr = max(nk, NB) + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, NB * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = [SBOX[b] for b in t[1:] + t[:1]]
            t[0] ^= rcon
            rcon = _gmul(rcon, 2)
        elif nk > 6 and i % nk == 4:
            t = [SBOX[b] for b in t]
        w.append([a ^ b for a, b in zip(w[i - nk], t)])
    return np.array(w, dtype=np.uint8).reshape(nr + 1, NB, 4).transpose(0, 2, 1), nr


def rijndael256_cbc_decrypt(ct, key, iv):
    """Rijndael (block 256, key 128/192/256) CBC decryption, PKCS7 removed."""
    rk, nr = _expand_key(key)
    st = np.frombuffer(ct, dtype=np.uint8).reshape(-1, NB, 4).transpose(0, 2, 1).copy()
    st ^= rk[nr]
    for rnd in range(nr - 1, -1, -1):
        for r in range(1, 4):
            st[:, r, :] = np.roll(st[:, r, :], SHIFTS[r], axis=1)
        st = _SI[st]
        st ^= rk[rnd]
        if rnd:
            a0, a1, a2, a3 = st[:, 0], st[:, 1], st[:, 2], st[:, 3]
            m9, m11, m13, m14 = _MUL[9], _MUL[11], _MUL[13], _MUL[14]
            st = np.stack([m14[a0] ^ m11[a1] ^ m13[a2] ^ m9[a3],
                           m9[a0] ^ m14[a1] ^ m11[a2] ^ m13[a3],
                           m13[a0] ^ m9[a1] ^ m14[a2] ^ m11[a3],
                           m11[a0] ^ m13[a1] ^ m9[a2] ^ m14[a3]], axis=1)
    pt = st.transpose(0, 2, 1).reshape(-1)
    prev = np.frombuffer(iv + ct[:-32], dtype=np.uint8)
    pt = (pt ^ prev).tobytes()
    pad = pt[-1]
    if not 1 <= pad <= 32 or pt[-pad:] != bytes([pad]) * pad:
        raise ValueError('bad PKCS7 padding (wrong password?)')
    return pt[:-pad]


def password(name):
    """Network.Helper.toHexStr(uint[]): each element as '{0,0:x8}', concatenated."""
    words = [v & 0xffffffff for v in blob_ints(KEY_FIELDS[name], 4)]
    return ''.join('%08x' % v for v in words)


def decrypt(raw, pw):
    salt, iv, ct = raw[:32], raw[32:64], raw[64:]
    key = hashlib.pbkdf2_hmac('sha1', pw.encode('utf-8'), salt, 1000, 32)
    return rijndael256_cbc_decrypt(ct, key, iv)


def master_settings(raw):
    """MasterSettings: 'ver ' int32 x2, then name, then 'mstr' + records of (int32 length, ascii name, float32 value) - the default volume settings."""
    out, p = {}, 0
    assert raw[:4] == b'ver '
    out['ver'] = struct.unpack_from('<ii', raw, 4)
    p = 12
    n = struct.unpack_from('<i', raw, p)[0]
    out['name'] = raw[p + 4:p + 4 + n].decode('ascii')
    p += 4 + n
    assert raw[p:p + 4] == b'mstr'
    p += 4
    count = struct.unpack_from('<i', raw, p)[0]
    p += 4
    items = {}
    for _ in range(count):
        n = struct.unpack_from('<i', raw, p)[0]
        key = raw[p + 4:p + 4 + n].decode('ascii')
        p += 4 + n
        items[key] = struct.unpack_from('<f', raw, p)[0]
        p += 4
    out['values'] = items
    return out


CODE_TABLES = {
    'MstLovePlusTimeTable': ('MstLovePlusTimeTable', 'MstLovePlusTimeTableData'),
    'MstLovePlusLocation': ('MstLovePlusLocation', 'MstLovePlusLocationData'),
    'MstKanojoPlusVoiceChangeClothManaka': ('MstKanojoPlusVoiceChangeClothManaka', 'MstKanojoPlusVoiceData'),
    'MstKanojoPlusVoiceChangeClothRinko': ('MstKanojoPlusVoiceChangeClothRinko', 'MstKanojoPlusVoiceData'),
    'MstKanojoPlusVoiceChangeClothNene': ('MstKanojoPlusVoiceChangeClothNene', 'MstKanojoPlusVoiceData'),
}
OBJECT_NEW = 0x153bb14


def _class_info(lines, cls):
    """(cctor RVA, [(field name, offset)]) of a class in dump.cs."""
    import re
    rva, fields, inside, cctor_rva = None, [], False, None
    for line in lines:
        if re.match(r'(?:public |private |internal )*(?:static |sealed )*class %s\b' % re.escape(cls), line):
            inside = True
            continue
        if not inside:
            continue
        m = re.match(r'\tpublic (?:readonly )?(\w+) (\w+); // 0x([0-9A-F]+)$', line)
        if m and 'static' not in line:
            fields.append((m.group(2), int(m.group(3), 16)))
        m = re.match(r'\t// RVA: 0x([0-9A-F]+)', line)
        if m:
            rva = int(m.group(1), 16)
        if '.cctor()' in line:
            cctor_rva = rva
        if line == '}':
            break
    return cctor_rva, fields


def _run_array_cctor(code, rva, strings, rel_at, rel_val, data_va, data_shift, array_new):
    """interpret a static constructor."""
    import re
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    R, stack, out = {}, {}, None
    i32 = lambda v: struct.unpack('<i', struct.pack('<I', v & 0xffffffff))[0]

    def got(addr):
        k = np.searchsorted(rel_at, addr)
        if k < len(rel_at) and rel_at[k] == addr:
            return int(rel_val[k])
        return None

    def rodata(addr, n):
        off = addr - data_shift if addr >= data_va else addr
        return code[off:off + n]

    def key(r):
        return None if r in ('wzr', 'xzr') else (r if r[0] in 'qds' else 'x' + r[1:])

    def get(r):
        return 0 if r in ('wzr', 'xzr') else R.get(key(r))

    def put(r, v):
        k = key(r)
        if k is None:
            return
        if v is None:
            R.pop(k, None)
        else:
            R[k] = v

    def mem(t):
        m = re.match(r'\[(\w+)(?:, #(-?0x[0-9a-f]+|-?\d+))?\]', t)
        return m.group(1), (int(m.group(2), 0) if m.group(2) else 0)

    def store(obj, off, v, size):
        if isinstance(v, bytes):
            for j in range(0, size, 4):
                obj[off + j] = struct.unpack_from('<i', v, j)[0]
        elif isinstance(v, tuple) and v[0] == 'str':
            obj[off] = v[1]
        elif isinstance(v, int):
            obj[off] = i32(v)
            if size == 8:
                obj[off + 4] = i32(v >> 32)

    for ins in md.disasm(code[rva:rva + 0x200000], rva):
        mn = ins.mnemonic
        ops = [o.strip() for o in re.split(r',(?![^\[]*\])', ins.op_str)] if ins.op_str else []
        if mn == 'ret':
            break
        size = {'q': 16, 'd': 8, 'x': 8, 'w': 4}.get(ops[0][0] if ops else '', 0)
        if mn in ('mov', 'movz') and len(ops) == 2:
            put(ops[0], int(ops[1][1:], 0) & ((1 << (8 * size)) - 1) if ops[1].startswith('#') else get(ops[1]))
        elif mn == 'movn':
            put(ops[0], ~int(ops[1][1:], 0) & ((1 << (8 * size)) - 1))
        elif mn == 'movk':
            v = get(ops[0])
            sh = int(ops[2].split('#')[1], 0) if len(ops) > 2 else 0
            if isinstance(v, int):
                put(ops[0], (v & ~(0xffff << sh)) | (int(ops[1][1:], 0) << sh))
        elif mn == 'orr' and len(ops) == 3 and ops[1] in ('wzr', 'xzr') and ops[2].startswith('#'):
            put(ops[0], int(ops[2][1:], 0))
        elif mn == 'adrp':
            put(ops[0], int(ops[1][1:], 0))
        elif mn == 'add' and len(ops) == 3 and ops[2].startswith('#') and isinstance(get(ops[1]), int):
            put(ops[0], get(ops[1]) + int(ops[2][1:], 0))
        elif mn in ('ldr', 'ldur') and len(ops) == 2 and ops[1].startswith('['):
            b, d = mem(ops[1])
            bv = get(b)
            v = None
            if b in ('x29', 'sp'):
                v = stack.get((b, d))
            elif ops[0][0] in 'qd' and isinstance(bv, int):
                v = rodata(bv + d, size)
            elif isinstance(bv, tuple) and bv[0] == 'str' and d == 0:
                v = bv
            elif isinstance(bv, int):
                g = got(bv + d)
                v = ('str', strings[g]) if g in strings else g
            put(ops[0], v)
        elif mn in ('str', 'stur') and len(ops) == 2:
            b, d = mem(ops[1])
            v, base = get(ops[0]), get(b)
            if b in ('x29', 'sp'):
                stack[(b, d)] = v
            elif isinstance(base, tuple) and base[0] == 'obj':
                store(base[1], d, v, size)
            elif isinstance(base, tuple) and base[0] == 'arr' and isinstance(v, tuple) and v[0] == 'obj':
                k = (d - 0x20) // 8
                base[1].extend([None] * (k + 1 - len(base[1])))
                base[1][k] = v[1]
        elif mn == 'stp' and len(ops) == 3:
            b, d = mem(ops[2])
            base = get(b)
            for j in range(2):
                v = get(ops[j])
                if b in ('x29', 'sp'):
                    stack[(b, d + size * j)] = v
                elif isinstance(base, tuple) and base[0] == 'obj':
                    store(base[1], d + size * j, v, size)
        elif mn == 'bl':
            t = int(ops[0][1:], 0)
            for j in range(19):
                R.pop('x%d' % j, None)
            if t == array_new and out is None:
                out = R['x0'] = ('arr', [])
            elif t == OBJECT_NEW:
                R['x0'] = ('obj', {})
        elif ops and ops[0][:1] in 'wxqds' and not mn.startswith(('cmp', 'cmn', 'tst', 'cb', 'tb', 'b')):
            put(ops[0], None)
    return out[1] if out else []


def code_tables():
    import cctor
    code = open(cctor.SO, 'rb').read()
    strings, _, _ = cctor.load()
    rel_at, rel_val = cctor.relocs(code)
    lines = open(os.path.join(W, 'dump', 'dump.cs'), encoding='utf-8').read().split('\n')
    out = {}
    for name, (holder, elem) in CODE_TABLES.items():
        rva, _ = _class_info(lines, holder)
        _, fields = _class_info(lines, elem)
        rows = _run_array_cctor(code, rva, strings, rel_at, rel_val,
                                cctor.DATA_VA, cctor.DATA_SHIFT, cctor.ARRAY_NEW)
        out[name] = [{f: (r or {}).get(off) for f, off in fields} for r in rows]
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    for name in sorted(KEY_FIELDS):
        path = os.path.join(SRC, name + '.raw')
        if not os.path.exists(path):
            print('missing', path)
            continue
        pw = password(name)
        js = decrypt(open(path, 'rb').read(), pw).decode('utf-8')
        data = json.loads(js)
        with open(os.path.join(OUT, name + '.json'), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        top = {k: (len(v) if isinstance(v, (list, dict)) else v) for k, v in data.items()}
        print('%-26s %s  %s' % (name, pw, top))

    p = os.path.join(SRC, 'MasterSettings.raw')
    if os.path.exists(p):
        with open(os.path.join(OUT, 'MasterSettings.json'), 'w', encoding='utf-8') as f:
            json.dump(master_settings(open(p, 'rb').read()), f, ensure_ascii=False, indent=1)
    p = os.path.join(SRC, 'MstLovePlusTimeTable.raw')
    if os.path.exists(p):
        cols = ('mlpt_id', 'mlpt_gid', 'mlpt_week', 'mlpt_hour', 'mlpt_group', 'mlpt_mlplid',
                'mlpt_cloth_type', 'mlpt_cloth_value', 'mlpt_hair_natural')
        rows = [dict(zip(cols, map(int, r.split('\t'))))
                for r in open(p, encoding='utf-8').read().splitlines() if r]
        with open(os.path.join(OUT, 'MstLovePlusTimeTable_tsv.json'), 'w', encoding='utf-8') as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)
    p = os.path.join(SRC, 'cloth_master_data.raw')
    if os.path.exists(p):
        import csv
        import io
        rows = list(csv.reader(io.StringIO(open(p, 'rb').read().decode('cp932'))))
        with open(os.path.join(OUT, 'cloth_master_data.json'), 'w', encoding='utf-8') as f:
            json.dump(rows, f, ensure_ascii=False)

    if '--no-code' not in sys.argv:
        for name, rows in code_tables().items():
            with open(os.path.join(OUT, name + '.json'), 'w', encoding='utf-8') as f:
                json.dump(rows, f, ensure_ascii=False, indent=1)
            print('%-26s %d rows (from code)' % (name, len(rows)))


if __name__ == '__main__':
    if sys.argv[1:2] == ['raw']:
        extract_raw(sys.argv[2] if len(sys.argv) > 2 else os.path.join(W, 'bindata'),
                    sys.argv[3] if len(sys.argv) > 3 else SRC)
    else:
        main()
