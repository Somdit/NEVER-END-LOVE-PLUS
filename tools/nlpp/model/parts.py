# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""New Love Plus+ girl part packs."""
import os
import struct
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import bclim
import unpack_img

import local_paths
TEX3DS = local_paths.tex3ds()


class Seri:
    """A parsed SERI blob: members = [(key string-table offset, type, value)]."""

    def __init__(self, members):
        self.members = members

    def get(self, strtab, key):
        for k, t, v in self.members:
            if s_at(strtab, k) == key:
                return v
        raise KeyError(key)

    def set(self, strtab, key, value):
        for i, (k, t, v) in enumerate(self.members):
            if s_at(strtab, k) == key:
                self.members[i] = (k, t, value)
                return
        raise KeyError(key)


def s_at(strtab, o):
    e = strtab.find(b'\0', o)
    return strtab[o:e if e >= 0 else len(strtab)].decode('utf-8', 'replace')


def seri_read(d):
    if d[:4] != b'SERI':
        raise ValueError('not SERI')
    n = struct.unpack_from('<H', d, 8)[0]
    va = 10 + 5 * n

    def value(t, o):
        if t == 'i':
            return struct.unpack_from('<i', d, va + o)[0]
        if t == 'f':
            return struct.unpack_from('<f', d, va + o)[0]
        if t == 'b':
            return ('b', d[va + o])
        if t == 's':
            return ('s', o)
        if t == 'a':
            et, _, cnt = struct.unpack_from('<BBH', d, va + o)
            offs = struct.unpack_from('<%dH' % cnt, d, va + o + 4)
            return ('a', chr(et), [value(chr(et), x) for x in offs])
        if t == 'h':
            return ('h', members(va + o))
        raise ValueError('SERI type %r' % t)

    def members(p):
        m = struct.unpack_from('<H', d, p)[0]
        prs = [struct.unpack_from('<HH', d, p + 2 + 4 * k) for k in range(m)]
        tys = d[p + 2 + 4 * m:p + 2 + 5 * m].decode('latin-1')
        return [(ko, t, value(t, vo)) for (ko, vo), t in zip(prs, tys)]

    return Seri(members(8))


def seri_write(seri):
    area = bytearray()

    def put(t, v):
        """writes v into the area."""
        if t == 'i':
            o = len(area)
            area.extend(struct.pack('<i', v))
            return o
        if t == 'f':
            o = len(area)
            area.extend(struct.pack('<f', v))
            return o
        if t == 'b':
            o = len(area)
            area.append(v[1])
            return o
        if t == 's':
            area.extend(struct.pack('<H', v[1]))
            return v[1]
        if t == 'a':
            _, et, vals = v
            offs = [put(et, x) for x in vals]
            o = len(area)
            area.extend(struct.pack('<BBH', ord(et), 0, len(vals)))
            area.extend(struct.pack('<%dH' % len(offs), *offs))
            return o
        if t == 'h':
            return put_map(v[1])
        raise ValueError(t)

    def put_map(mem):
        offs = [put(t, v) for k, t, v in mem]
        o = len(area)
        area.extend(struct.pack('<H', len(mem)))
        for (k, t, v), vo in zip(mem, offs):
            area.extend(struct.pack('<HH', k, vo))
        area.extend(''.join(t for k, t, v in mem).encode('latin-1'))
        return o

    mem = seri.members
    offs = [put(t, v) for k, t, v in mem]
    head = bytearray(b'SERI' + struct.pack('<IH', 5 * len(mem) + 6, len(mem)))
    for (k, t, v), vo in zip(mem, offs):
        head.extend(struct.pack('<HH', k, vo))
    head.extend(''.join(t for k, t, v in mem).encode('latin-1'))
    return bytes(head + area)


VERTEX = np.dtype([('pos', '<f4', 3), ('nrm', '<f4', 3), ('tan', '<f4', 3), ('uv', '<f4', 2),
                   ('idx', 'u1', 4), ('w', '<f4', 4)])
PAD = 0xC9


class Group:
    def __init__(self, boni, idx, skin=1):
        self.skin = skin
        self.boni = list(boni)
        self.idx = np.asarray(idx, dtype='<u2')


class Mesh:
    def __init__(self, verts, groups, material, box=None):
        self.verts = verts
        self.groups = groups
        self.material = material
        self.box = box


def parse_smes(d):
    magic, bto, n = struct.unpack_from('<4sII', d, 0)
    if magic != b'SMES':
        raise ValueError('not SMES')
    meshes = []
    for i in range(n):
        one, bo, nattr, nv, vbo, primo, zero, mat = struct.unpack_from('<8I', d, 12 + 32 * i)
        verts = np.frombuffer(d, VERTEX, nv, vbo).copy()
        groups = []
        p = primo
        cur = None
        while True:
            tag, size = struct.unpack_from('<4sI', d, p)
            if tag == bytes(4):
                break
            q = p + 8
            if tag == b'SKIN':
                cur = Group([], [], struct.unpack_from('<I', d, q)[0])
            elif tag == b'BONI':
                nb = struct.unpack_from('<H', d, q)[0]
                cur.boni = list(struct.unpack_from('<%dH' % nb, d, q + 2))
            elif tag == b'IDX ':
                cnt = struct.unpack_from('<H', d, q + 2)[0]
                cur.idx = np.frombuffer(d, '<u2', cnt, q + 4).copy()
                groups.append(cur)
            else:
                raise ValueError('SMES chunk %r at %#x' % (tag, p))
            p = q + size
        meshes.append(Mesh(verts, groups, mat, struct.unpack_from('<15f', d, bo)))
    cnt = struct.unpack_from('<I', d, bto)[0]
    bones = list(struct.unpack_from('<%dI' % cnt, d, bto + 4))
    return meshes, bones


def mesh_box(pos):
    """centre, axes (identity) and half sizes of an axis-aligned box (the game's boxes are oriented; an axis-aligned one bounds the mesh too)."""
    lo, hi = pos.min(0), pos.max(0)
    c = (lo + hi) / 2
    return tuple(c) + (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0) + tuple((hi - lo) / 2)


def _pad4(b):
    return b + bytes([PAD]) * (-len(b) % 4)


def write_smes(meshes, bones):
    n = len(meshes)
    out = bytearray(12 + 32 * n)
    descs = []
    for m in meshes:
        box = m.box if m.box is not None else mesh_box(m.verts['pos'])
        bo = len(out)
        out += struct.pack('<15f', *box)
        vbo = len(out)
        out += m.verts.astype(VERTEX).tobytes()
        primo = len(out)
        for g in m.groups:
            out += b'SKIN' + struct.pack('<II', 4, g.skin)
            pay = _pad4(struct.pack('<H%dH' % len(g.boni), len(g.boni), *g.boni))
            out += b'BONI' + struct.pack('<I', len(pay)) + pay
            pay = _pad4(struct.pack('<HH', 0, len(g.idx)) + g.idx.astype('<u2').tobytes())
            out += b'IDX ' + struct.pack('<I', len(pay)) + pay
        out += bytes(8)
        descs.append((1, bo, 7, len(m.verts), vbo, primo, 0, m.material))
    bto = len(out)
    out += struct.pack('<I%dI' % len(bones), len(bones), *bones)
    struct.pack_into('<4sII', out, 0, b'SMES', bto, n)
    for i, dsc in enumerate(descs):
        struct.pack_into('<8I', out, 12 + 32 * i, *dsc)
    return bytes(out)


class Material:
    def __init__(self, chunks):
        self.chunks = chunks

    def chunk(self, tag):
        return next(p for t, p in self.chunks if t == tag)

    def set_chunk(self, tag, payload):
        self.chunks = [(t, payload if t == tag else p) for t, p in self.chunks]

    def texi(self):
        p = self.chunk('TEXU')
        n = struct.unpack_from('<I', p, 0)[0]
        return [struct.unpack_from('<I', p, 4 + 20 * k)[0] for k in range(n)]

    def set_texi(self, unit, texi):
        p = bytearray(self.chunk('TEXU'))
        struct.pack_into('<I', p, 4 + 20 * unit, texi)
        self.set_chunk('TEXU', bytes(p))

    def encode(self):
        return b''.join(t.encode('latin-1') + struct.pack('<I', len(p)) + p for t, p in self.chunks)


def parse_smat(d):
    magic, n = struct.unpack_from('<4sI', d, 0)
    if magic != b'SMAT':
        raise ValueError('not SMAT')
    offs = list(struct.unpack_from('<%dI' % n, d, 8))
    mats = []
    for i, o in enumerate(offs):
        end = offs[i + 1] if i + 1 < n else len(d)
        chunks = []
        p = o
        while p < end:
            tag, size = struct.unpack_from('<4sI', d, p)
            chunks.append((tag.decode('latin-1'), d[p + 8:p + 8 + size]))
            p += 8 + size
        mats.append(Material(chunks))
    return mats


def write_smat(mats):
    body = [m.encode() for m in mats]
    head = 8 + 4 * len(mats)
    offs, pos = [], head
    for b in body:
        offs.append(pos)
        pos += len(b)
    return b'SMAT' + struct.pack('<I%dI' % len(mats), len(mats), *offs) + b''.join(body)


TEXI_FORMATS = {1: (0, 8, 'l8'), 3: (3, 16, 'la8'), 7: (5, 16, 'rgb565'), 9: (8, 16, 'rgba4'), 10: (9, 32, 'rgba8'),
                11: (6, 24, 'rgb8'), 12: (10, 4, 'etc1'), 13: (11, 8, 'etc1a4')}


def tex_size(w, h, mip, fmt):
    bpp = TEXI_FORMATS[fmt][1]
    return sum((w >> k) * (h >> k) * bpp // 8 for k in range(mip))


def decode_tex(data, w, h, fmt):
    """first mip level -> PIL RGBA."""
    from PIL import Image
    pf, bpp, _ = TEXI_FORMATS[fmt]
    if pf in (10, 11):
        return bclim.decode_etc(data, w, h, pf == 11)
    im = Image.new('RGBA', (w, h))
    px = im.load()
    step = bpp // 8
    p = 0
    for ty in range(h // 8):
        for tx in range(w // 8):
            for i in range(64):
                x, y = bclim.morton(i)
                px[tx * 8 + x, ty * 8 + y] = bclim.pixel(pf, data, p)
                p += step
    return im


def encode_tex(im, fmt, mip=2, quality='high'):
    """PIL image (w, h powers of two) -> TEX bytes (all mip levels) via devkitPro tex3ds."""
    name = TEXI_FORMATS[fmt][2]
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, 'in.png')
        dst = os.path.join(td, 'out.bin')
        im.convert('RGBA').save(src)
        cmd = [TEX3DS, '-f', name, '-r', '-z', 'none', '-o', dst, src]
        if fmt in (12, 13):
            cmd[1:1] = ['-q', quality]
        if mip > 1:
            cmd[1:1] = ['-m', 'box']
        subprocess.run(cmd, check=True, capture_output=True)
        data = open(dst, 'rb').read()
    want = tex_size(im.width, im.height, mip, fmt)
    size = struct.unpack('<I', data[:4])[0] >> 8
    if data[0] != 0 or size != len(data) - 4 or size < want:
        raise ValueError('tex3ds output: header %s, %d bytes, expected %d' % (data[:4].hex(), len(data), want))
    return data[4:4 + want]


def read_part(img, rec):
    """-> (pack header dict, [(tag, name, data)])."""
    p = img.pack_header(rec)
    return p, [(e['tag'].decode('latin-1'), e['name'], img.entry_data(p, e)) for e in p['entries']]


def is_girl_part(name):
    import re
    return re.match(r'[mrn]_(\d\d_|face|hand)', name) is not None


def cmd_info(rec):
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    p, ents = read_part(img, rec)
    st = p['strtab']
    for i, (tag, name, data) in enumerate(ents):
        line = '%2d %s %-34s %7d' % (i + 1, tag, name, len(data))
        if tag in ('MDL ', 'TEXI', 'YAML'):
            line += '  ' + fmt_seri(seri_read(data), st)
        print(line)
        if tag == 'SMES':
            meshes, bones = parse_smes(data)
            for k, m in enumerate(meshes):
                pos = m.verts['pos']
                print('      mesh %d: material %d, %d verts, %d tris, groups %s, box y %.1f..%.1f' % (
                    k, m.material, len(pos), sum(len(g.idx) for g in m.groups) // 3,
                    [len(g.boni) for g in m.groups], pos[:, 1].min(), pos[:, 1].max()))
        if tag == 'SMAT':
            for k, m in enumerate(parse_smat(data)):
                print('      material %d: texi %s, STAT %s, COMB %d bytes' % (k, m.texi(), m.chunk('STAT')[:4].hex(), len(m.chunk('COMB'))))


def fmt_seri(s, st):
    def f(t, v):
        if t == 's':
            return repr(s_at(st, v[1]))
        if t == 'a':
            return '[' + ', '.join(f(v[1], x) for x in v[2]) + ']'
        if t == 'h':
            return '{' + ', '.join('%s: %s' % (s_at(st, k), f(tt, vv)) for k, tt, vv in v[1]) + '}'
        return str(v)
    return '{' + ', '.join('%s: %s' % (s_at(st, k), f(t, v)) for k, t, v in s.members) + '}'


def cmd_roundtrip(first=0, last=None):
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    stats = {}
    last = len(img.records) - 1 if last is None else last
    for rec in range(first, last + 1):
        r = img.records[rec]
        if r[0] != b'PAK ' or img.offset(rec) is None:
            continue
        p = img.pack_header(rec)
        if not any(is_girl_part(e['name']) for e in p['entries']):
            continue
        for e in p['entries']:
            tag = e['tag']
            if tag not in (b'MDL ', b'TEXI', b'YAML', b'SMES', b'SMAT'):
                continue
            d = img.entry_data(p, e)
            if tag == b'SMES':
                m, b = parse_smes(d)
                out = write_smes(m, b)
            elif tag == b'SMAT':
                out = write_smat(parse_smat(d))
            else:
                out = seri_write(seri_read(d))
            k = tag.decode().strip()
            ok, bad = stats.get(k, (0, 0))
            if out == d:
                ok += 1
            else:
                bad += 1
                if bad <= 5:
                    n = next((i for i in range(min(len(d), len(out))) if d[i] != out[i]), min(len(d), len(out)))
                    print('MISMATCH record %d %s: len %d vs %d, first diff at %#x' % (rec, e['name'], len(d), len(out), n))
            stats[k] = (ok, bad)
    for k, (ok, bad) in sorted(stats.items()):
        print('%-5s identical %d / %d' % (k, ok, ok + bad))


def cmd_tex(rec, out):
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    p, ents = read_part(img, rec)
    os.makedirs(out, exist_ok=True)
    for tag, name, data in ents:
        if tag != 'TEXI':
            continue
        s = seri_read(data)
        st = p['strtab']
        w, h, mip, fmt, tex = (s.get(st, k) for k in ('w', 'h', 'mipmap', 'format', 'tex'))
        if fmt not in TEXI_FORMATS:
            print(name, 'format', fmt, 'not handled')
            continue
        im = decode_tex(ents[tex - 1][2], w, h, fmt)
        im.save(os.path.join(out, name.replace('.texi', '.png')))
        print(name, w, h, mip, fmt)


import local_paths
CODE_BIN = local_paths.CODE_BIN
CODE_BASE = 0x100000
PART_TABLE, PART_COUNT = 0x7a66b0, 996
FACE_TABLE, FACE_COUNT = 0x890fd8, 64
LIP_TABLE = 0x8913d8
FACE_MOTS = 0x79e0f4
FACE_MOT_RECORD = 3564
GIRLS = ('m', 'r', 'n')


def _code():
    return open(CODE_BIN, 'rb').read()


def record_names():
    """img.bin record -> its folder name (`r_02_021`, `r_02_021_ar`, ...) from index.tsv."""
    out = {}
    path = os.path.join(os.path.dirname(unpack_img.DEFAULT_IMG), '..', 'img', 'index.tsv')
    for line in open(os.path.normpath(path), encoding='utf-8'):
        f = line.rstrip('\n').split('\t')
        if len(f) > 7 and f[0].isdigit() and int(f[0]) not in out:
            folder = f[7].split('\\')[1]
            out[int(f[0])] = folder[6:]
    return out


def part_table():
    """part id -> img.bin record of the part's MDL (entry 1), for ids 0..995 with an entry."""
    code = _code()
    out = {}
    for i in range(PART_COUNT):
        v = struct.unpack_from('<I', code, PART_TABLE - CODE_BASE + 4 * i)[0]
        if v:
            out[i] = v >> 16
    for pid, lit in ((997, 0x4132f8), (998, 0x4132fc), (999, 0x413300)):
        out[pid] = struct.unpack_from('<I', code, lit - CODE_BASE)[0] >> 16
    return out


def face_tables():
    """-> (expressions [(brow, mouth, cheek, eye, look)], lip [[pose] * 6] per mouth type, mots {('mouth'|'brow'|'eye', girl): [record 3564 entry]})."""
    code = _code()
    rows = []
    for i in range(FACE_COUNT):
        o = FACE_TABLE - CODE_BASE + 16 * i
        b, m, c, e = struct.unpack_from('<4b', code, o)
        rows.append((b, m, c, e, struct.unpack_from('<I', code, o + 8)[0]))
    nmouth = max(r[1] for r in rows) + 1
    lip = [list(code[LIP_TABLE - CODE_BASE + 6 * k:LIP_TABLE - CODE_BASE + 6 * k + 6]) for k in range(nmouth)]
    ents = struct.unpack_from('<144I', code, FACE_MOTS - CODE_BASE)
    ents = [v & 0xffff for v in ents]
    mots = {}
    for g in range(3):
        mots['mouth', GIRLS[g]] = ents[25 * g:25 * g + 25]
        mots['brow', GIRLS[g]] = ents[75 + 7 * g:75 + 7 * g + 7]
        mots['eye', GIRLS[g]] = ents[96 + 16 * g:96 + 16 * g + 16]
    return rows, lip, mots


def cmd_partids(which=None):
    names = record_names()
    for pid, rec in sorted(part_table().items()):
        n = names.get(rec, '?')
        if which is None or which in (str(pid), n, str(rec)):
            print('%4d  record %5d  %s' % (pid, rec, n))


def cmd_faces():
    import json
    rows, lip, mots = face_tables()
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    p = img.pack_header(FACE_MOT_RECORD)
    ent = [e['name'].split('__')[-1].rsplit('.', 1)[0] for e in p['entries']]
    consts = json.load(open(os.path.join(os.path.dirname(unpack_img.DEFAULT_IMG), '..', '..', 'consts.json'),
                            encoding='utf-8'))['CharacterFaceTypes']
    fname = {v: k[len('FACE_EXPRESSION_TYPE_'):] for k, v in consts.items() if k.startswith('FACE_EXPRESSION_TYPE_')}
    r = lambda kind, idx: ent[mots[kind, 'r'][idx] - 1]
    print('type name                    brow mouth cheek eye look | Rinko: brow, eye (open/blink), lip-sync mouths 0..5')
    for i, (b, m, c, e, look) in enumerate(rows):
        print('%3d  %-24s %3d %4d %5d %4d %4d | %s %s/%s %s' % (
            i, fname.get(i, '?'), b, m, c, e, look, r('brow', b), r('eye', 2 * e), r('eye', 2 * e + 1),
            ' '.join(r('mouth', x) for x in lip[m])))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return
    cmd, args = argv[1], argv[2:]
    if cmd == 'info':
        cmd_info(int(args[0]))
    elif cmd == 'roundtrip':
        cmd_roundtrip(*[int(x) for x in args])
    elif cmd == 'tex':
        cmd_tex(int(args[0]), args[1])
    elif cmd == 'partids':
        cmd_partids(args[0] if args else None)
    elif cmd == 'faces':
        cmd_faces()
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv)
