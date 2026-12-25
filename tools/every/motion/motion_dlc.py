# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Make EVERY motions playable in New Love Plus+."""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import mot
import repack_img
import unpack_img

ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
W = local_paths.WORK
TABLE_RECORD = 4075
N_IDS = 1370
GIRLS = ('Manaka (vm)', 'Rinko (vr)', 'Nene (vn)')
WARES = ('default', 'swimsuit', 'kimono')


class Tables:
    def __init__(self, motion_list, script2motion, n_ids=N_IDS):
        self.files = [list(struct.unpack_from('<2h', motion_list, 4 * i)) for i in range(len(motion_list) // 4)]
        self.n = n_ids
        self.map = [[list(struct.unpack_from('<2h', script2motion, 4 * (b * n_ids + i))) for i in range(n_ids)]
                    for b in range(9)]

    def encode(self):
        ml = b''.join(struct.pack('<2h', *f) for f in self.files)
        s2m = b''.join(struct.pack('<2h', *self.map[b][i]) for b in range(9) for i in range(self.n))
        return ml, s2m

    def extend(self, n):
        """grow every block to n ids."""
        if n % 2 or n < self.n:
            raise ValueError('id count %d: must be even and >= %d' % (n, self.n))
        for b in range(9):
            self.map[b] += [[-1, 0] for _ in range(n - self.n)]
        self.n = n

    def set_id(self, mid, file_index):
        for b in range(9):
            self.map[b][mid][0] = file_index


def load_tables(img):
    pk = repack_img.read_pack(img, TABLE_RECORD)
    ml = next(e for e in pk.entries if e.name == 'MotionList.mobin')
    s2m = next(e for e in pk.entries if e.name == 'Script2Motion.mobin')
    return pk, Tables(ml.data, s2m.data, len(s2m.data) // (4 * 9))


def table_pack(pk, t):
    """record 4075 PACK bytes with both tables re-encoded from `t`."""
    ml, s2m = t.encode()
    for e in pk.entries:
        if e.name == 'MotionList.mobin':
            e.data = ml
        elif e.name == 'Script2Motion.mobin':
            e.data = s2m
        e.layout = None
    return repack_img.build_pack(pk)[0]


def motion_names():
    c = json.load(open(os.path.join(W, 'consts.json'), encoding='utf-8'))['ScriptMotionList']
    return {v: k for k, v in c.items()}


def cmd_tables(img):
    pk, t = load_tables(img)
    names = motion_names()
    print('MotionList: %d files; Script2Motion: 9 blocks x %d ids' % (len(t.files), t.n))
    for mid in range(t.n):
        row = ['%d/%d' % (t.map[b][mid][0], t.map[b][mid][1]) for b in range(9)]
        f = t.map[0][mid][0]
        rec = t.files[f] if 0 <= f < len(t.files) else None
        print('%4d %-28s %s  file0 -> record %s' % (mid, names.get(mid, ''), ' '.join(row), rec))


SUFFIXES = {0: ('00',), 1: ('10',), 2: ('20', '21'), 3: ('30', '31', '32'), 4: ('40', '41', '42', '43')}


def mot_pack(name, data, category=0, skirts=None):
    """PACK (kind 0x20) of one motion: `data` is one .mot (bytes) or a list of the parts in play order."""
    parts = [data] if isinstance(data, (bytes, bytearray)) else list(data)
    suf = SUFFIXES[category]
    if len(parts) != len(suf):
        raise ValueError('category %d needs %d parts, got %d' % (category, len(suf), len(parts)))
    es = [repack_img.Entry('MOT ', '%s_%s.mot' % (name, x), d, 0, False) for x, d in zip(suf, parts)]
    if skirts:
        if len(skirts) != len(parts):
            raise ValueError('%s: %d skirt parts for %d parts' % (name, len(skirts), len(parts)))
        es += [repack_img.Entry('MOT ', '%s_%s_skirt.mot' % (name, x), d, 0, False) for x, d in zip(suf, skirts)]
    return repack_img.build_pack(repack_img.Pack(0x20, es))[0]


def replace_parts(t, specs, names=None):
    """Point unused motion ids at new (multi-part) motions, replace path."""
    names = names or {}
    rep, notes = {}, []
    for spec in specs:
        mid, name, cat, parts = spec[:4]
        skirts = spec[4] if len(spec) > 4 else None
        files = {t.map[b][mid][0] for b in range(9)}
        if len(files) != 1:
            raise SystemExit('id %d has per-block files %s; not handled' % (mid, sorted(files)))
        f = files.pop()
        users = {i for b in range(9) for i in range(t.n) if t.map[b][i][0] == f}
        if users - {mid}:
            raise SystemExit('file %d of id %d is also used by ids %s' % (f, mid, sorted(users - {mid})))
        data = [p if isinstance(p, (bytes, bytearray)) else open(p, 'rb').read() for p in parts]
        sdata = [p if isinstance(p, (bytes, bytearray)) else open(p, 'rb').read() for p in skirts or ()]
        rec = t.files[f][0]
        rep[rec] = mot_pack(name, data, cat, sdata)
        old_cat = t.files[f][1]
        t.files[f][1] = cat
        notes.append('replace: motion id %d (%s) -> file %d -> record %d (category %d -> %d), %s, frames %s%s' % (
            mid, names.get(mid, '?'), f, rec, old_cat, cat, name,
            '+'.join(str(mot.parse(d).last_frame) for d in data), ', skirt' if sdata else ''))
    return rep, notes


N_IDS_EXT = 1500
FIRST_NEW_ID = N_IDS
N_FILES = 1041
MAX_FILE = 0xff0
CODE_PATCHES = ((0x66e8c4, N_IDS, N_IDS_EXT), (0x66e8d0, N_IDS // 2, N_IDS_EXT // 2),
                (0x2221bc, 0xe3550e41, 0xe3550eff))


def append_parts(t, specs, first_record, names=None):
    """New motions on NEW ids (>= FIRST_NEW_ID): each gets a new img.bin record (numbered from first_record) and a new MotionList file."""
    rep, notes = {}, []
    rec = first_record
    for spec in specs:
        mid, name, cat, parts = spec[:4]
        skirts = spec[4] if len(spec) > 4 else None
        if not FIRST_NEW_ID <= mid < t.n:
            raise SystemExit('motion id %d is not a new id (%d..%d)' % (mid, FIRST_NEW_ID, t.n - 1))
        if any(t.map[b][mid][0] != -1 for b in range(9)):
            raise SystemExit('motion id %d is given twice' % mid)
        data = [p if isinstance(p, (bytes, bytearray)) else open(p, 'rb').read() for p in parts]
        sdata = [p if isinstance(p, (bytes, bytearray)) else open(p, 'rb').read() for p in skirts or ()]
        f = len(t.files)
        if f > MAX_FILE:
            raise SystemExit('motion file %d is past the patched player bound %d (CODE_PATCHES 0x2221bc)'
                             % (f, MAX_FILE))
        t.files.append([rec, cat])
        t.set_id(mid, f)
        rep[rec] = mot_pack(name, data, cat, sdata)
        notes.append('new: motion id %d -> new file %d -> new record %d (category %d), %s%s' % (
            mid, f, rec, cat, name, ', skirt' if sdata else ''))
        rec += 1
    return rep, notes


def ips_with_code_patches(src_ips, dst_ips, code=None):
    """dst = src IPS + the id-range patches."""
    import struct as st
    data = open(src_ips, 'rb').read()
    if data[:5] != b'PATCH' or data[-3:] != b'EOF':
        raise SystemExit('%s is not an IPS file' % src_ips)
    body = data[5:-3]
    add = b''
    for addr, stock, new in CODE_PATCHES:
        off = addr - 0x100000
        if code is not None and st.unpack_from('<I', code, off)[0] != stock:
            raise SystemExit('code.bin 0x%x is not %d' % (addr, stock))
        add += off.to_bytes(3, 'big') + (4).to_bytes(2, 'big') + st.pack('<I', new)
    open(dst_ips, 'wb').write(b'PATCH' + body + add + b'EOF')


def convert_clip(clip_name, cache={}):
    import every_mot as em
    if 'nsk' not in cache:
        cache['nsk'] = em.NlppSkeleton()
        cache['esk'] = em.EverySkeleton('vm')
        cache['tmpl'] = em.load_template('m_00000_41')[0]
        cache['cal'] = em.Calibration(cache['esk'], cache['nsk'], em.CALIB)
    clip = em.load_clip(clip_name)
    m = em.convert(clip, cache['esk'], cache['nsk'], cache['tmpl'], cache['cal'])
    return m.encode()


def cmd_build(outdir, replace, append, mots, src=unpack_img.DEFAULT_IMG, parts=()):
    img = unpack_img.Img(src)
    names = motion_names()
    pk, t = load_tables(img)
    rep, add, notes = {}, [], []
    nrec = img.hdr[4]

    def data_of(clip):
        if clip in mots:
            return open(mots[clip], 'rb').read()
        d = convert_clip(clip)
        os.makedirs(os.path.join(outdir, 'mot'), exist_ok=True)
        open(os.path.join(outdir, 'mot', clip + '.mot'), 'wb').write(d)
        return d

    for mid, clip in replace:
        f = t.map[0][mid][0]
        users = {i for b in range(9) for i in range(t.n) if t.map[b][i][0] == f}
        if users - {mid}:
            raise SystemExit('file %d of id %d is also used by ids %s' % (f, mid, sorted(users - {mid})))
        rec = t.files[f][0]
        d = data_of(clip)
        rep[rec] = mot_pack(clip, d)
        old_cat = t.files[f][1]
        t.files[f][1] = 0
        t.set_id(mid, f)
        notes.append('replace: motion id %d (%s) -> file %d -> record %d (category %d -> 0), %s, %d frames' % (
            mid, names.get(mid, '?'), f, rec, old_cat, clip, mot.parse(d).last_frame))
    for mid, clip in append:
        users = {i for b in range(9) for i in range(t.n) if t.map[b][i][0] == t.map[0][mid][0]}
        rec = nrec + len(add)
        f = len(t.files)
        d = data_of(clip)
        add.append(mot_pack(clip, d))
        t.files.append([rec, 0])
        t.set_id(mid, f)
        notes.append('append: motion id %d (%s) -> new file %d -> new record %d, %s, %d frames' % (
            mid, names.get(mid, '?'), f, rec, clip, mot.parse(d).last_frame))
    r2, n2 = replace_parts(t, parts, names)
    rep.update(r2)
    notes += n2
    rep[TABLE_RECORD] = table_pack(pk, t)
    out = os.path.join(outdir, 'romfs')
    os.makedirs(out, exist_ok=True)
    placed = repack_img.write_img(src, os.path.join(out, 'img.bin'), rep, add)
    lines = notes + ['record %d written at sector %d (%d bytes)' % (r, s, n) for r, (s, n) in sorted(placed.items())]
    open(os.path.join(outdir, 'README.txt'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    return placed


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return
    cmd = argv[1]
    if cmd == 'tables':
        cmd_tables(unpack_img.Img(unpack_img.DEFAULT_IMG))
        return
    if cmd == 'build':
        outdir = argv[2]
        replace, append, mots, parts = [], [], {}, []
        src = unpack_img.DEFAULT_IMG
        args = argv[3:]
        for i, a in enumerate(args):
            if a == '--src':
                src = args[i + 1]
            elif a == '--parts':
                k, x = args[i + 1].split('=', 1)
                name, cat, files = x.split(':', 2)
                parts.append((int(k), name, int(cat), files.split(',')))
            elif a in ('--replace', '--append', '--mot'):
                v = args[i + 1]
                k, x = v.split('=', 1)
                if a == '--replace':
                    replace.append((int(k), x))
                elif a == '--append':
                    append.append((int(k), x))
                else:
                    mots[k] = x
        cmd_build(outdir, replace, append, mots, src, parts)
        return
    print(__doc__)


if __name__ == '__main__':
    main(sys.argv)
