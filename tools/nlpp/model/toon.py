# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Toon (cel) shading for New Love Plus+ girls as a data-only change of their materials."""
import json
import math
import re
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import parts
import smat

ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))


NSRC = {0: 1, 1: 2, 2: 2, 3: 2, 4: 3, 5: 2, 6: 2, 7: 2, 8: 3, 9: 3}
OPS = ['replace', 'modulate', 'add', 'addsigned', 'interpolate', 'subtract', 'dot3rgb',
       'dot3rgba', 'multadd', 'addmult']
SRC = {0: 'vtx', 1: 'P', 2: 'S', 3: 't0', 4: 't1', 5: 't2', 6: 't3', 0xd: 'buf', 0xe: 'K',
       0xf: 'prev'}
COP = {0: '', 1: '1-', 2: '.a', 3: '1-.a', 4: '.r', 5: '1-.r', 8: '.g', 9: '1-.g', 0xc: '.b',
       0xd: '1-.b'}
P_SRC, SEC_SRC, BUF, KONST, PREV = 1, 2, 0xd, 0xe, 0xf


class Stage:
    """one COMB stage (see the module docstring for the byte layout)."""

    def __init__(self, b=None):
        b = bytes(b) if b is not None else bytes([0, 0, 0, 15, 15, 15, 0, 0, 0, 0, 0, 0, 15, 15, 15,
                                                    0, 0, 0, 0])
        self.cop, self.cscale, self.cbuf = b[0], b[1], b[2]
        self.csrc, self.copnd = list(b[3:6]), list(b[6:9])
        self.aop, self.ascale, self.abuf = b[9], b[10], b[11]
        self.asrc, self.aopnd = list(b[12:15]), list(b[15:18])
        self.konst = b[18]

    def encode(self):
        return bytes([self.cop, self.cscale, self.cbuf] + self.csrc + self.copnd +
                     [self.aop, self.ascale, self.abuf] + self.asrc + self.aopnd + [self.konst])

    def copy(self):
        return Stage(self.encode())

    def used_colour(self):
        """[(slot, source, operand)] of the colour sources the op reads."""
        return [(k, self.csrc[k], self.copnd[k]) for k in range(NSRC.get(self.cop, 3))]

    def used_alpha(self):
        return [(k, self.asrc[k], self.aopnd[k]) for k in range(NSRC.get(self.aop, 3))]

    def __str__(self):
        cs = ', '.join('%s%s' % (SRC.get(s, '?%x' % s), COP.get(o, '?%x' % o)) for _, s, o in self.used_colour())
        a = '%s(%s)' % (OPS[self.aop] if self.aop < 10 else '?', ', '.join(
            '%s%s' % (SRC.get(src, '?'), ['', '1-', '.r', '1-.r', '.g', '1-.g', '.b', '1-.b'][op & 7])
            for _, src, op in self.used_alpha()))
        return '%s(%s)%s%s  alpha=%s  K%d' % (OPS[self.cop] if self.cop < 10 else '?', cs,
                                             ' x%d' % (1 << self.cscale) if self.cscale else '',
                                             ' [buf]' if self.cbuf else '', a, self.konst)


def parse_comb(p):
    head, n = p[:4], p[4]
    return head, [Stage(p[5 + 19 * k:5 + 19 * k + 19]) for k in range(n)]


def encode_comb(head, stages):
    if len(stages) > 6:
        raise ValueError('%d TEV stages (max 6)' % len(stages))
    b = head + bytes([len(stages)]) + b''.join(s.encode() for s in stages)
    return b + bytes([0xC9]) * (-len(b) % 4)


def st(cop, csrc, copnd, konst=0, cscale=0, cbuf=0, asrc=(PREV, P_SRC, KONST)):
    """a new stage whose alpha passes `asrc[0]` through (replace)."""
    s = Stage()
    s.cop, s.cscale, s.cbuf = cop, cscale, cbuf
    s.csrc, s.copnd = list(csrc), list(copnd)
    s.aop, s.ascale, s.abuf = 0, 0, 0
    s.aopnd, s.asrc = [0, 0, 0], list(asrc)
    s.konst = konst
    return s


PROFILES = {
    'skin': dict(shadow=(0.96, 0.80, 0.82), lit=1.0, threshold=0.15, softness=0.04, tones=2, mid=0.6,
                 mid_threshold=0.5, lift=0.0, rim=0.30, rim_edge=0.30, rim_colour=(255, 214, 196)),
    'face': dict(shadow=(1.00, 0.90, 0.90), lit=1.0, threshold=-0.30, softness=0.08, tones=2, mid=0.6,
                 mid_threshold=0.5, lift=0.0, rim=0.25, rim_edge=0.25, rim_colour=(255, 214, 196)),
    'cloth': dict(shadow=(0.84, 0.74, 0.82), lit=1.10, threshold=0.15, softness=0.04, tones=2, mid=0.6,
                  mid_threshold=0.5, lift=0.05, rim=0.25, rim_edge=0.30, rim_colour=(220, 220, 235)),
    'hair': dict(shadow=(0.78, 0.74, 0.90), lit=1.10, threshold=0.15, softness=0.04, tones=2, mid=0.6,
                 mid_threshold=0.5, lift=0.0, rim=0.0, rim_edge=0.3, rim_colour=None),
}
OVERRIDES = {}


def profile(kind):
    p = dict(PROFILES[kind])
    p.update(OVERRIDES)
    return p


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def step_curve(p):
    """N.L -> s (0 shadow .. 1 lit)."""
    w = p['softness'] / 2
    if p['tones'] == 3:
        m = p['mid']
        return lambda x: m * smoothstep(p['threshold'] - w, p['threshold'] + w, x) + \
            (1 - m) * smoothstep(p['mid_threshold'] - w, p['mid_threshold'] + w, x)
    return lambda x: smoothstep(p['threshold'] - w, p['threshold'] + w, x)


def rim_curve(p):
    """N.V -> rim (full on back faces, fading out at rim_edge)."""
    return lambda x: p['rim'] * (1 - smoothstep(0.0, p['rim_edge'], x))


def lut_words(f, signed=True):
    """256 LUT words of f sampled at the entry inputs."""
    xs = np.array([(i if i < 128 else i - 256) / 128.0 for i in range(256)]) if signed else \
        np.arange(256) / 256.0
    v = np.clip(np.asarray(f(xs), float), 0, 1)
    return [int(round(x * 4095)) for x in v]


LUT_CFG_D0 = (3, 5, 6, 8)


def build_dump(orig, d0_words, fr_words, cfg0, cfg1, absr, sel, scale):
    """a DUMP payload with the layout the game's two-LUT materials use (hair, 0x850 bytes)."""
    C = smat.Cmd
    cmds = [C(0x1C3, 0xF, [cfg0], 0, 0), C(0x1C4, 0x4, [cfg1], 0, 0),
            C(0x1C5, 0xF, [0x000], 0, 0), C(0x1C8, 0xF, d0_words[:128], 0, 0),
            C(0x1C8, 0xF, d0_words[128:], 0, 0),
            C(0x1C5, 0xF, [0x300], 0, 0), C(0x1C8, 0xF, fr_words[:128], 0, 0),
            C(0x1C8, 0xF, fr_words[128:], 0, 0),
            C(0x1D0, 0xF, [absr, sel, scale], 1, 0)]
    body = smat.encode_cmds(cmds)
    return b'DUMP' + struct.pack('<III', len(body), 0, 0) + body + orig.trailer


def nib(v, k, x):
    return (v & ~(0xF << 4 * k)) | (x << 4 * k)


class Skip(Exception):
    pass


def classify(m, texnames):
    """-> 'skin' | 'face' | 'forehead' | 'cloth' | 'hair', or raise Skip(reason)."""
    if any('eye' in t for t in texnames):
        raise Skip('eye')
    head, stages = parse_comb(m.chunk('COMB'))
    d = smat.Dump(m.chunk('DUMP'))
    r = d.regs()
    cfg0, cfg1 = r.get(0x1C3, 0), r.get(0x1C4, 0)
    if (cfg1 >> 19) & 1 or ((cfg0 >> 2) & 3) != 2:
        raise Skip('no FR rim on the secondary alpha (cfg0 %08x cfg1 %08x)' % (cfg0, cfg1))
    sig = [s.encode().hex() for s in stages]
    if sig == FOREHEAD:
        return 'forehead'
    if any('_face_' in t for t in texnames):
        return 'face'
    if any(re.search(r'_ha\d$', t) for t in texnames):
        return 'hair'
    spec0 = smat.colours(m.chunk('MATC'))['spec0'][:3]
    if spec0 == (163, 114, 89):
        return 'skin'
    return 'cloth'


FOREHEAD = ['000200030101000002000000030e0e00000000', '0101000f0e0e0000000000000f010e00000001',
            '010001040e0e0000000000000f010e00000000', '0400000f0d040000020000000f010e00000000',
            '0800000f01020000020000000f010e00000000']


def free_consts(stages, n, avoid=(0, 1, 2)):
    used = {s.konst for s in stages if any(src == KONST for _, src, _ in s.used_colour())
            or any(src == KONST for _, src, _ in s.used_alpha())}
    order = [5, 4, 3] + [k for k in (2, 0, 1) if k not in avoid]
    out = [k for k in order if k not in used]
    if len(out) < n:
        raise Skip('no free constant colour')
    return out[:n]


def set_const(matc, k, rgba):
    b = bytearray(matc)
    r, g, bl, a = [max(0, min(255, int(round(x)))) for x in rgba]
    b[4 * (5 + k):4 * (5 + k) + 4] = bytes([a, bl, g, r])
    return bytes(b)


def set_colour(matc, idx, rgb, alpha=None):
    b = bytearray(matc)
    a = b[4 * idx] if alpha is None else alpha
    r, g, bl = [max(0, min(255, int(round(x)))) for x in rgb]
    b[4 * idx:4 * idx + 4] = bytes([a, bl, g, r])
    return bytes(b)


def convert_material(m, texnames, kind=None):
    """-> (new Material, kind, notes) or raise Skip."""
    kind = kind or classify(m, texnames)
    p = profile('face' if kind == 'forehead' else kind)
    head, stages = parse_comb(m.chunk('COMB'))
    d = smat.Dump(m.chunk('DUMP'))
    r = d.regs()
    cfg0, cfg1 = r[0x1C3], r[0x1C4]
    absr, sel, scale = r.get(0x1D0, 0x02222222), r.get(0x1D1, 0), r.get(0x1D2, 0)
    matc = m.chunk('MATC')
    keep_d0 = not (cfg1 >> 16) & 1
    notes = []

    orig = [s.copy() for s in stages]
    for s in orig:
        for _, src, op in s.used_colour():
            if src == P_SRC and op not in (0, 1):
                raise Skip('reads the primary alpha')
        if any(src == P_SRC for _, src, _ in s.used_alpha()):
            raise Skip('alpha from the primary colour')
    if not any(src == P_SRC for s in orig for _, src, _ in s.used_colour()):
        raise Skip('unlit (no fragment primary colour)')
    if kind in ('face', 'forehead'):
        raise Skip('face: left original')
    if any(s.cbuf for s in orig) or any(src == BUF for s in orig for _, src, _ in s.used_colour()):
        raise Skip('uses the combiner buffer')
    out = []
    for i, s in enumerate(orig):
        sa = [k for k, src, op in s.used_colour() if src == SEC_SRC and op == 2]
        if not sa:
            out.append(s)
        elif not keep_d0:
            for k in sa:
                s.copnd[k] = 0
            out.append(s)
        elif s.cop == 2 and len(sa) == 1 and s.csrc[0] == PREV:
            if s.cbuf or (i + 1 < len(orig) and orig[i + 1].cbuf):
                raise Skip('dropped stage is part of a buffer write')
            notes.append('FR rim stage %d dropped (D0 kept for the highlight)' % i)
        elif s.cop == 8 and sa == [2]:
            s.cop = 1
            out.append(s)
        else:
            raise Skip('cannot remove the secondary alpha from stage %d' % i)
    orig = out
    uses_buf = any(s.cbuf for s in orig) or any(src == BUF for s in orig for _, src, _ in s.used_colour())
    first_prev = any(src == PREV for _, src, _ in orig[0].used_colour() + orig[0].used_alpha())

    def merge_white():
        """Modulate(prev, white const) + Add(prev, X) -> MultAdd(prev, const, X)."""
        for i in range(len(orig) - 1):
            a, b = orig[i], orig[i + 1]
            if (a.cop == 1 and a.cscale == 0 and a.csrc[:2] == [PREV, KONST] and a.copnd[:2] == [0, 0]
                    and a.aop == 0 and a.asrc[0] == PREV and b.cop == 2 and b.csrc[0] == PREV
                    and b.copnd[0] == 0 and b.aop == 0 and b.asrc[0] == PREV and b.cscale == 0
                    and not b.cbuf and b.csrc[1] != KONST
                    and smat.colours(matc)['const%d' % a.konst][:3] == (255, 255, 255)
                    and not (i + 2 < len(orig) and orig[i + 2].cbuf)):
                orig[i:i + 2] = [st(8, (PREV, KONST, b.csrc[1]), (0, 0, b.copnd[1]), konst=a.konst, cbuf=a.cbuf)]
                notes.append('merged x white const + add')
                return True
        return False

    if uses_buf or first_prev:
        raise Skip('uses the combiner buffer / first stage reads prev')
    pst = [i for i, s in enumerate(orig) if any(src == P_SRC for _, src, _ in s.used_colour())]
    if len(pst) != 1:
        raise Skip('primary colour in %d stages' % len(pst))
    if pst[0] > 0:
        k = pst[0]
        s0 = orig[0]
        if s0.cop != 0 or s0.cscale > 2:
            raise Skip('stage 0 before the lit stage is not replace(x)')
        for s in orig[1:k + 1]:
            if not (s.cop == 1 and PREV in s.csrc[:2] and s.copnd[s.csrc.index(PREV)] == 0
                    and s.aop == 0 and s.asrc[0] == PREV):
                raise Skip('stages before the lit stage are not a product chain')
        sp = orig[k]
        other = sp.csrc[1 - sp.csrc.index(PREV)] if PREV in sp.csrc[:2] else None
        if other != P_SRC or sp.cscale:
            raise Skip('lit stage is not modulate(prev, primary)')
        c0 = s0.copy()
        c0.cop, c0.csrc[1], c0.copnd[1] = 1, s0.csrc[0], s0.copnd[0]
        c0.csrc[0], c0.copnd[0] = PREV, 0
        orig = [c0] + orig[1:k] + orig[k + 1:]
        notes.append('product chain: F first, modulate(prev, P) removed')
    if True:
        while len(orig) + 2 > 6:
            if not merge_white():
                raise Skip('%d stages, no room for 2 more' % len(orig))
        kS, kL = free_consts(orig, 2)
        sh = np.clip(np.array(p['shadow']) / 2, 0, 1)
        lit = min(p['lit'] / 2, 1.0)
        t0 = st(4, (KONST, KONST, P_SRC), (2, 0, 2), konst=kS, asrc=(KONST, KONST, KONST))
        if p['lift'] > 0:
            t1 = st(8, (PREV, P_SRC, KONST), (0, 0, 0), konst=kL, cscale=1)
            matc = set_const(matc, kL, (p['lift'] / 2 * 255,) * 3 + (255,))
        else:
            t1 = st(1, (PREV, P_SRC, KONST), (0, 0, 0), cscale=1)
        matc = set_const(matc, kS, (sh[0] * 255, sh[1] * 255, sh[2] * 255, lit * 255))
        for k, src, op in orig[0].used_colour():
            if src == P_SRC:
                orig[0].csrc[k] = PREV
        if any(src == P_SRC for s in orig for _, src, _ in s.used_colour()):
            raise Skip('primary colour left after the rewrite')
        new = [t0, t1] + orig
        notes.append('prepend (K%d%s)' % (kS, ', lift K%d' % kL if p['lift'] > 0 else ''))
    else:
        last = orig[-1]
        if [i for i, s in enumerate(orig) if any(src == P_SRC for _, src, _ in s.used_colour())] != [len(orig) - 1]:
            raise Skip('primary colour used before the last stage of a buffer material')
        srcs = last.csrc[:NSRC[last.cop]]
        ops = last.copnd[:NSRC[last.cop]]
        if (last.cop not in (1, 8) or sorted(srcs[:2]) != sorted([PREV, P_SRC]) or ops[:2] != [0, 0]
                or last.cscale or last.aop != 0 or last.asrc[0] != PREV):
            raise Skip('last stage is not prev * primary (+ x)')
        extra = (srcs[2], ops[2]) if last.cop == 8 else None
        kS, = free_consts(orig, 1)
        tail = [st(1, (PREV, P_SRC, KONST), (0, 0, 0)),
                st(1, (PREV, KONST, KONST), (0, 0, 0), konst=kS, cbuf=1),
                st(4, (BUF, PREV, P_SRC), (0, 0, 2))]
        if extra is not None:
            tail.append(st(2, (PREV, extra[0], KONST), (0, extra[1], 0)))
        while len(orig) - 1 + len(tail) > 6:
            if extra is not None and extra[0] == SEC_SRC and len(tail) == 4:
                tail.pop()
                notes.append('rim dropped (no stage left)')
                continue
            if not merge_white():
                raise Skip('%d stages, no room for the toon tail' % len(orig))
        sh = np.clip(np.array(p['shadow']), 0, 1)
        matc = set_const(matc, kS, (sh[0] * 255, sh[1] * 255, sh[2] * 255, 255))
        new = orig[:-1] + tail
        notes.append('append (K%d)' % kS)

    cfg = (cfg0 >> 4) & 0xF
    if cfg not in LUT_CFG_D0:
        cfg = 3
    cfg0n = (cfg0 & ~0xFC) | (cfg << 4) | (1 << 2)
    cfg1n = cfg1 & ~((1 << 16) | (1 << 19))
    fr = lut_words(step_curve(p))
    seln = nib(sel, 3, 3)
    absn = absr | (2 << 12)
    scalen = nib(scale, 3, 0)
    if keep_d0:
        luts = d.luts()
        d0 = luts.get(0)
        if d0 is None:
            raise Skip('D0 enabled but not uploaded')
    else:
        d0 = lut_words(rim_curve(p))
        seln = nib(seln, 0, 2)
        absn = (absn & ~0xF) | 2
        scalen = nib(scalen, 0, 0)
        if p['rim_colour'] is not None:
            matc = set_colour(matc, 3, p['rim_colour'])
    dump = build_dump(d, d0, fr, cfg0n, cfg1n, absn, seln, scalen)

    out = parts.Material(list(m.chunks))
    out.set_chunk('COMB', encode_comb(head, new))
    out.set_chunk('DUMP', dump)
    out.set_chunk('MATC', matc)
    return out, kind, notes


def pack_models(strtab, ents):
    """[(mdl entry index, {smes, smat, bone, texi: [entry]})] of every MDL in a part pack."""
    out = []
    for i, (tag, name, data) in enumerate(ents):
        if tag != 'MDL ':
            continue
        s = parts.seri_read(data)
        keys = {parts.s_at(strtab, k) for k, _, _ in s.members}
        g = lambda k: s.get(strtab, k) if k in keys else None
        if g('smat') is None:
            continue
        out.append((i, {'smes': g('smes'), 'smat': g('smat'), 'bone': g('bone'),
                        'texi': list(g('texi')[2]) if g('texi') else []}))
    return out


def texnames_of(ents, mdl, mat):
    names = []
    for ti in mat.texi():
        if ti < len(mdl['texi']):
            names.append(ents[mdl['texi'][ti] - 1][1].replace('.texi', ''))
    return names


V2 = {
    'skin': dict(ambient=(1.00, 0.88, 0.90), diffuse=(0.71, 0.89, 0.86), lift=0.12, threshold=0.0,
                 softness=0.06),
    'cloth': dict(ambient=(0.90, 0.80, 0.88), diffuse=(0.79, 0.93, 0.81), lift=0.12, threshold=0.05,
                  softness=0.05),
    'hair': dict(ambient=(0.55, 0.52, 0.70), diffuse=(1.00, 1.00, 0.85), lift=0.05, threshold=0.05,
                 softness=0.05, ring=1.0, ring_from=0.15, ring_full=0.35, ring_colour=(255, 248, 235)),
}
MODE = {'v': 2}


def v2_profile(kind):
    p = dict(V2[kind])
    p.update({k: v for k, v in OVERRIDES.items() if k in p})
    return p


def convert_material_v2(m, texnames):
    kind = classify(m, texnames)
    kind = {'face': 'skin', 'forehead': 'skin'}.get(kind, kind)
    p = v2_profile(kind)
    head, stages = parse_comb(m.chunk('COMB'))
    if not any(src == SEC_SRC and op == 2 for s in stages for _, src, op in s.used_colour()):
        raise Skip('TEV does not add the secondary alpha')
    if not any(src == P_SRC for s in stages for _, src, _ in s.used_colour()):
        raise Skip('unlit (no fragment primary colour)')
    d = smat.Dump(m.chunk('DUMP'))
    r = d.regs()
    w = p['softness'] / 2
    step = lut_words(lambda x: p['lift'] * smoothstep(p['threshold'] - w, p['threshold'] + w, x))
    if not set_lut_upload(d, 3, step):
        raise Skip('FR upload not found')
    absr, sel, scale = r.get(0x1D0, 0x02222222), r.get(0x1D1, 0), r.get(0x1D2, 0)
    regs = {0x1D0: absr | (2 << 12), 0x1D1: nib(sel, 3, 3), 0x1D2: nib(scale, 3, 0)}
    notes = ['FR = step(L.N) x %.2f' % p['lift']]
    matc = m.chunk('MATC')
    if kind == 'hair' and not (r.get(0x1C4, 0x7F0000) >> 16) & 1:
        ring = lut_words(lambda x: p['ring'] * smoothstep(p['ring_from'], p['ring_full'], np.abs(x)),
                         signed=False)
        if not set_lut_upload(d, 0, ring):
            raise Skip('D0 upload not found')
        regs[0x1D0] = (regs[0x1D0] & ~0xF)
        regs[0x1D1] = nib(regs[0x1D1], 0, 2)
        regs[0x1D2] = nib(regs[0x1D2], 0, 1)
        matc = set_colour(matc, 3, p['ring_colour'])
        notes.append('D0 ring')
    set_regs(d, regs)
    matc = set_colour(matc, 1, [x * 255 for x in p['ambient']])
    matc = set_colour(matc, 2, [x * 255 for x in p['diffuse']])
    out = parts.Material(list(m.chunks))
    out.set_chunk('DUMP', d.encode())
    out.set_chunk('MATC', matc)
    return out, kind, notes


def convert_any(m, texnames):
    return convert_material_v2(m, texnames) if MODE['v'] == 2 else convert_material(m, texnames)


def convert_entries(strtab, ents, log=None):
    """-> (new entry data list, [(entry name, material, kind or skip reason)]), changed?."""
    datas = [d for _, _, d in ents]
    report = []
    changed = False
    kinds = {}
    for _, mdl in pack_models(strtab, ents):
        si = mdl['smat'] - 1
        mats = parts.parse_smat(datas[si])
        new = []
        for k, m in enumerate(mats):
            names = texnames_of(ents, mdl, m)
            try:
                nm, kind, notes = convert_any(m, names)
                new.append(nm)
                report.append((ents[si][1], k, kind, notes))
                kinds[(si, k)] = kind
                changed = True
            except Skip as e:
                new.append(m)
                report.append((ents[si][1], k, 'kept: %s' % e, []))
        datas[si] = parts.write_smat(new)
    if changed and OUTLINE['width'] > 0:
        n = add_outlines(strtab, ents, datas, kinds, OUTLINE['width'])
        report.append(('(outline)', n, 'outline hulls', []))
    return datas, report, changed


OUTLINE = {'width': 0.0, 'colour': (122, 87, 77)}
OUTLINE_KINDS = ('skin', 'face', 'cloth', 'hair')
OUTLINE_SCALE = {'hair': 0.5}
NO_LUT_DUMP = bytes.fromhex('44554d5010000000000000000000000000040080c3010f0000007f00c4010400'
                            '1400000000000000000000000000000000000000000000000000000000000000')


def smooth_normals(pos, nrm):
    """normals averaged over vertices at the same position (closes the hull at UV seams)."""
    key = np.round(pos / 1e-3).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    acc = np.zeros((inv.max() + 1, 3))
    np.add.at(acc, inv, nrm)
    out = acc[inv]
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def outline_material(m, kind):
    """unlit: texture x outline tone (hair: the tone alone), back faces of the hull only."""
    out = parts.Material(list(m.chunks))
    stat = bytearray(m.chunk('STAT'))
    stat[0] |= 0x04
    out.set_chunk('STAT', bytes(stat))
    r, g, b = OUTLINE['colour']
    out.set_chunk('MATC', set_const(m.chunk('MATC'), 0, (r, g, b, 255)))
    if kind == 'hair':
        s = st(0, (KONST, KONST, KONST), (0, 0, 0), konst=0, asrc=(3, 3, KONST))
    else:
        s = st(1, (3, KONST, KONST), (0, 0, 0), konst=0, asrc=(3, 3, KONST))
    out.set_chunk('COMB', encode_comb(b'\xff\x00\x00\x00', [s]))
    out.set_chunk('DUMP', NO_LUT_DUMP)
    return out


def add_outlines(strtab, ents, datas, kinds, width):
    """append a hull mesh (+ an outline material) for every mesh whose material was toon converted."""
    n_added = 0
    for mi, mdl in pack_models(strtab, ents):
        si, ei = mdl['smat'] - 1, mdl['smes'] - 1
        mats = parts.parse_smat(datas[si])
        meshes, bones = parts.parse_smes(datas[ei])
        seri = parts.seri_read(datas[mi])
        names = {parts.s_at(strtab, k): (i, v) for i, (k, t, v) in enumerate(seri.members)}
        meshname = list(names['meshname'][1][2]) if 'meshname' in names else None
        matname = list(names['matname'][1][2]) if 'matname' in names else None
        omat = {}
        for k in range(len(meshes)):
            me = meshes[k]
            kind = kinds.get((si, me.material))
            if kind not in OUTLINE_KINDS:
                continue
            if me.material not in omat:
                omat[me.material] = len(mats)
                mats.append(outline_material(mats[me.material], kind))
                if matname is not None:
                    matname.append(matname[me.material])
            v = me.verts.copy()
            w = width * OUTLINE_SCALE.get(kind, 1.0)
            v['pos'] = v['pos'] + w * smooth_normals(v['pos'].astype(float), v['nrm'].astype(float))
            groups = [parts.Group(g.boni, g.idx.reshape(-1, 3)[:, [0, 2, 1]].reshape(-1), g.skin)
                      for g in me.groups]
            meshes.append(parts.Mesh(v, groups, omat[me.material]))
            if meshname is not None:
                meshname.append(meshname[k] if k < len(meshname) else meshname[-1])
            n_added += 1
        if not omat:
            continue
        datas[si] = parts.write_smat(mats)
        datas[ei] = parts.write_smes(meshes, bones)
        for key, lst in (('meshname', meshname), ('matname', matname)):
            if lst is not None:
                i, v = names[key]
                k_, t_, _ = seri.members[i]
                seri.members[i] = (k_, t_, ('a', v[1], lst))
        datas[mi] = parts.seri_write(seri)
    return n_added


def convert_record(img, rec):
    import repack_img
    pk = repack_img.read_pack(img, rec)
    strtab = pk.strtab
    ents = [(e.tag.decode('latin-1'), e.name, e.data) for e in pk.entries]
    datas, report, changed = convert_entries(strtab, ents)
    if not changed:
        return None, report
    for e, d in zip(pk.entries, datas):
        if d is not e.data:
            e.data, e.zdata, e.layout = d, None, None
    return repack_img.build_pack(pk), report


def rinko_records(which='all'):
    """Rinko's part records with materials: face, hand, hair (r_00_*), one-pieces / tops / bottoms (r_01..03_*) and legs (r_04_*)."""
    if which == 'common':
        return [1519, 1522, 1523, 1593, 1607, 1608, 1737, 1799, 1810, 1968, 1972, 1997]
    tsv = os.path.join(local_paths.WORK, 'nlpp', 'img', 'index.tsv')
    recs = set()
    for line in open(tsv, encoding='utf-8'):
        f = line.rstrip('\n').split('\t')
        if len(f) > 4 and f[2] == 'SMAT' and (f[4].startswith(('r_face', 'r_hand')) or
                                             f[4][:5] in ('r_00_', 'r_01_', 'r_02_', 'r_03_', 'r_04_')):
            recs.add(int(f[0]))
    return sorted(recs)


class Light:
    """the assumed scene light (the real values are set by the game per scene)."""

    def __init__(self, direction=(-0.35, 0.55, 0.76), diffuse=0.50, ambient=0.55, spec0=0.6,
                 hair=(48, 44, 62)):
        L = np.array(direction, float)
        self.L = L / np.linalg.norm(L)
        self.diffuse, self.ambient, self.spec0 = diffuse, ambient, spec0
        self.hair = np.array(hair, float) / 255


def lut_lookup(words, x, signed, absolute):
    w = np.asarray(words, np.int64)
    val = (w & 0xFFF) / 4095.0
    dl = (w >> 12) & 0xFFF
    dl = np.where(dl & 0x800, dl - 0x1000, dl) / 2047.0
    if absolute:
        x = np.abs(x)
        f = np.clip(np.floor(x * 256), 0, 255)
        idx = f.astype(int)
        frac = x * 256 - idx
    else:
        f = np.clip(np.floor(x * 128), -128, 127)
        frac = x * 128 - f
        idx = (f.astype(int)) & 0xFF
    return val[idx] + dl[idx] * frac


def fragment_lighting(m, N, V, light):
    """per-pixel primary / secondary RGBA (N, V: (n, 3) unit vectors)."""
    d = smat.Dump(m.chunk('DUMP'))
    r = d.regs()
    cfg0, cfg1 = r.get(0x1C3, 0x80000400), r.get(0x1C4, 0x007F0000)
    absr, sel, scale = r.get(0x1D0, 0), r.get(0x1D1, 0), r.get(0x1D2, 0)
    luts = d.luts()
    col = smat.colours(m.chunk('MATC'))
    c = lambda n: np.array(col[n][:3], float) / 255
    L = light.L
    H = L + V
    H /= np.linalg.norm(H, axis=1, keepdims=True)
    dots = {0: (N * H).sum(1), 1: (V * H).sum(1), 2: (N * V).sum(1), 3: N @ L}
    cfg = (cfg0 >> 4) & 0xF
    sup = {'D0': cfg != 1, 'FR': cfg not in (0, 2, 4)}
    order = {'D0': 0, 'D1': 1, 'SP': 2, 'FR': 3}
    lid = {'D0': 0, 'FR': 3}

    def lut(name):
        k = order[name]
        inp = (sel >> 4 * k) & 7
        ab = not (absr >> (4 * k + 1)) & 1
        sc = smat.SCALES.get((scale >> 4 * k) & 7, 1.0)
        return sc * lut_lookup(luts.get(lid[name], [0] * 256), dots.get(inp, dots[0]), not ab, ab)

    n = len(N)
    nl = np.maximum(N @ L, 0)
    prim = np.ones((n, 4))
    sec = np.ones((n, 4))
    prim[:, :3] = nl[:, None] * light.diffuse * c('diffuse') + light.ambient * c('ambient')
    d0 = lut('D0') if not (cfg1 >> 16) & 1 and sup['D0'] else np.ones(n)
    sec[:, :3] = d0[:, None] * light.spec0 * c('spec0')
    if not (cfg1 >> 19) & 1 and sup['FR']:
        fr = lut('FR')
        fs = (cfg0 >> 2) & 3
        if fs & 1:
            prim[:, 3] = fr
        if fs & 2:
            sec[:, 3] = fr
    return np.clip(prim, 0, 1), np.clip(sec, 0, 1)


def tev(m, prim, sec, texs, light, consts_override=None):
    """evaluate the material's COMB per pixel."""
    head, stages = parse_comb(m.chunk('COMB'))
    col = smat.colours(m.chunk('MATC'))
    n = len(prim)
    K = [np.array(col['const%d' % k], float) / 255 for k in range(6)]
    K[1] = np.concatenate([light.hair, [1.0]])
    buf = np.zeros((n, 4))
    nxt = np.zeros((n, 4))
    prev = np.zeros((n, 4))
    hw = [stages[i + 1].cbuf if i + 1 < len(stages) else 0 for i in range(len(stages))]

    def src(s, k):
        if s == 0:
            return np.ones((n, 4))
        if s == 1:
            return prim
        if s == 2:
            return sec
        if 3 <= s <= 5:
            t = texs[s - 3] if s - 3 < len(texs) else None
            return t if t is not None else np.ones((n, 4))
        if s == BUF:
            return buf
        if s == KONST:
            return np.tile(K[k], (n, 1))
        return prev

    def cop(v, o):
        base = {0: v[:, :3], 2: np.repeat(v[:, 3:4], 3, 1), 4: np.repeat(v[:, 0:1], 3, 1),
                8: np.repeat(v[:, 1:2], 3, 1), 0xc: np.repeat(v[:, 2:3], 3, 1)}[o & ~1]
        return 1 - base if o & 1 else base

    def aop(v, o):
        base = v[:, [3, 0, 1, 2][(o >> 1) & 3]]
        return 1 - base if o & 1 else base

    def comb(op, a, b, c):
        return {0: lambda: a, 1: lambda: a * b, 2: lambda: a + b, 3: lambda: a + b - 0.5,
                4: lambda: a * c + b * (1 - c), 5: lambda: a - b,
                8: lambda: a * b + c, 9: lambda: (a + b) * c}.get(op, lambda: a)()

    for i, s in enumerate(stages):
        cs = [cop(src(s.csrc[k], s.konst), s.copnd[k]) for k in range(3)]
        rgb = np.clip(comb(s.cop, cs[0], cs[1], cs[2]) * (1 << s.cscale), 0, 1)
        a_s = [aop(src(s.asrc[k], s.konst), s.aopnd[k]) for k in range(3)]
        al = np.clip(comb(s.aop, a_s[0], a_s[1], a_s[2]) * (1 << s.ascale), 0, 1)
        out = np.concatenate([rgb, al[:, None]], 1)
        buf = nxt.copy()
        if hw[i]:
            nxt = out.copy()
        prev = out
    return prev


def load_part_meshes(img, rec, pose_mot=None, frame=0, models=None):
    """-> [(view-independent dict: pos, nrm, uv, tris, material, textures)] of every model."""
    import every_outfit as eo
    pk_hdr, ents = parts.read_part(img, rec)
    strtab = pk_hdr['strtab']
    out = []
    for mi, (ei, mdl) in enumerate(pack_models(strtab, ents)):
        if models is not None and mi not in models:
            continue
        smes = ents[mdl['smes'] - 1][2]
        bone = ents[mdl['bone'] - 1][2]
        mats = parts.parse_smat(ents[mdl['smat'] - 1][2])
        skel = eo.Skel(bone)
        meshes, table = parts.parse_smes(smes)
        texs = []
        for ti in mdl['texi']:
            s = parts.seri_read(ents[ti - 1][2])
            w, h, mip, fmt, tex = (s.get(strtab, k) for k in ('w', 'h', 'mipmap', 'format', 'tex'))
            im = parts.decode_tex(ents[tex - 1][2], w, h, fmt) if fmt in parts.TEXI_FORMATS else None
            texs.append(np.asarray(im.convert('RGBA'), float) / 255 if im is not None else None)
        pose = eo.mot_pose(skel, pose_mot, frame) if pose_mot else None
        for mesh in meshes:
            v = mesh.verts
            ids = np.zeros((len(v), 4), int)
            tris = []
            for g in mesh.groups:
                used = np.unique(g.idx)
                pal = np.array([table[b] for b in g.boni])
                ids[used] = pal[np.minimum(v['idx'][used], len(pal) - 1)]
                tris.append(g.idx.reshape(-1, 3))
            pos = v['pos'].astype(float)
            nrm = v['nrm'].astype(float)
            w = v['w'].astype(float)
            if pose is not None:
                pos, nrm = skin(pos, nrm, ids, w, skel, pose)
            m = mats[mesh.material]
            out.append(dict(pos=pos, nrm=nrm, uv=v['uv'].astype(float), tris=np.concatenate(tris).astype(int),
                            mat=m, texs=[texs[t] if t < len(texs) else None for t in m.texi()],
                            texnames=texnames_of(ents, mdl, m), rec=rec))
    return out


def skin(pos, nrm, ids, w, skel, pose):
    R, T = pose
    op = np.zeros_like(pos)
    on = np.zeros_like(nrm)
    for k in range(4):
        for bid in np.unique(ids[:, k]):
            sel = (ids[:, k] == bid) & (w[:, k] > 0)
            if not sel.any() or bid not in skel.index:
                continue
            i = skel.index[bid]
            M = R[i] @ skel.R[i].T
            op[sel] += w[sel, k, None] * ((pos[sel] - skel.T[i]) @ M.T + T[i])
            on[sel] += w[sel, k, None] * (nrm[sel] @ M.T)
    on /= np.maximum(np.linalg.norm(on, axis=1, keepdims=True), 1e-9)
    return op, on


def sample(tex, u, v):
    if tex is None:
        return None
    h, w = tex.shape[:2]
    x = np.clip((u % 1.0) * w, 0, w - 1).astype(int)
    y = np.clip((1.0 - (v % 1.0)) * h, 0, h - 1).astype(int)
    return tex[y, x]


def rasterize(meshes, yaw, size, box, hulls=False):
    """G-buffer: per pixel mesh index, view-space normal, uv, depth."""
    Wd, Ht = size
    c, s = math.cos(yaw), math.sin(yaw)
    Ry = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    lo, hi = box
    centre = (lo + hi) / 2
    span = (hi[1] - lo[1]) * 1.04
    scale = Ht / span
    mid = np.zeros((Ht, Wd), int) - 1
    nb = np.zeros((Ht, Wd, 3))
    uvb = np.zeros((Ht, Wd, 2))
    zb = np.full((Ht, Wd), -1e9)
    for mi, me in enumerate(meshes):
        if me.get('hull') and not hulls:
            continue
        P = (me['pos'] - centre) @ Ry.T
        Nn = me['nrm'] @ Ry.T
        back = (Nn[me['tris']].sum(1)[:, 2] < 0) if me.get('hull') else None
        sx = -P[:, 0] * scale + Wd / 2
        sy = -P[:, 1] * scale + Ht / 2
        Z = P[:, 2]
        for ti, (a, b, cc) in enumerate(me['tris']):
            if back is not None and not back[ti]:
                continue
            xs = np.array([sx[a], sx[b], sx[cc]])
            ys = np.array([sy[a], sy[b], sy[cc]])
            x0, x1 = int(max(0, np.floor(xs.min()))), int(min(Wd - 1, np.ceil(xs.max())))
            y0, y1 = int(max(0, np.floor(ys.min()))), int(min(Ht - 1, np.ceil(ys.max())))
            if x1 < x0 or y1 < y0:
                continue
            det = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(det) < 1e-12:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / det
            l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / det
            l2 = 1 - l0 - l1
            inside = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
            if not inside.any():
                continue
            z = l0 * Z[a] + l1 * Z[b] + l2 * Z[cc]
            sub = zb[y0:y1 + 1, x0:x1 + 1]
            upd = inside & (z > sub)
            if not upd.any():
                continue
            sub[upd] = z[upd]
            mid[y0:y1 + 1, x0:x1 + 1][upd] = mi
            n = l0[..., None] * Nn[a] + l1[..., None] * Nn[b] + l2[..., None] * Nn[cc]
            nb[y0:y1 + 1, x0:x1 + 1][upd] = n[upd]
            uv = me['uv']
            t = l0[..., None] * uv[a] + l1[..., None] * uv[b] + l2[..., None] * uv[cc]
            uvb[y0:y1 + 1, x0:x1 + 1][upd] = t[upd]
    return mid, nb, uvb


def shade(meshes, gbuf, light, which):
    """which: 'orig' or 'toon' -> RGB image array."""
    mid, nb, uvb = gbuf
    Ht, Wd = mid.shape
    imgc = np.zeros((Ht, Wd, 3))
    imgc[:] = (0.38, 0.38, 0.40)
    for mi, me in enumerate(meshes):
        sel = mid == mi
        if not sel.any():
            continue
        m = me['mat'] if which == 'orig' else me['toon']
        N = nb[sel]
        N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
        V = np.tile([0.0, 0.0, 1.0], (len(N), 1))
        prim, sec = fragment_lighting(m, N, V, light)
        uv = uvb[sel]
        texs = [sample(t, uv[:, 0], uv[:, 1]) for t in me['texs']]
        out = tev(m, prim, sec, texs, light)
        imgc[sel] = out[:, :3]
    return (np.clip(imgc, 0, 1) * 255).astype(np.uint8)


def preview(out_png, recs, views=('front', 'side', 'back'), size=(300, 480), light=None, mot=None,
            ylim=None, log=print):
    import unpack_img
    from PIL import Image, ImageDraw
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    light = light or Light()
    if mot is None:
        mot = os.path.join(local_paths.WORK, 'nlpp', 'img', 'd00', '02523_m_00000_40', 'm_00000_41.mot')
    meshes = []
    for rec in recs:
        rec, _, ms = str(rec).partition(':')
        models = [int(x) for x in ms.split(',')] if ms else None
        meshes += load_part_meshes(img, int(rec), mot if os.path.exists(mot) else None, models=models)
    kinds = {}
    for me in meshes:
        try:
            me['toon'], kind, _ = convert_any(me['mat'], me['texnames'])
        except Skip as e:
            me['toon'], kind = me['mat'], 'kept'
        kinds[kind] = kinds.get(kind, 0) + 1
        me['kind'] = kind
    if OUTLINE['width'] > 0:
        for me in list(meshes):
            if me['kind'] in OUTLINE_KINDS:
                h = dict(me)
                w = OUTLINE['width'] * OUTLINE_SCALE.get(me['kind'], 1.0)
                h['pos'] = me['pos'] + w * smooth_normals(me['pos'], me['nrm'])
                h['hull'] = True
                h['mat'] = h['toon'] = outline_material(me['mat'], me['kind'])
                meshes.append(h)
    log('meshes %d, materials: %s' % (len(meshes), kinds))
    allp = np.vstack([me['pos'] for me in meshes])
    box = (allp.min(0), allp.max(0))
    if ylim:
        box = (np.array([box[0][0], ylim[0], box[0][2]]), np.array([box[1][0], ylim[1], box[1][2]]))
        sel = (allp[:, 1] >= ylim[0]) & (allp[:, 1] <= ylim[1])
        box[0][0], box[1][0] = allp[sel, 0].min(), allp[sel, 0].max()
        box[0][2], box[1][2] = allp[sel, 2].min(), allp[sel, 2].max()
    yaws = {'front': 0.0, 'side': -math.pi / 2, 'back': math.pi, 'three': -math.pi / 5}
    hull = OUTLINE['width'] > 0
    gb_o = {v: rasterize(meshes, yaws[v], size, box) for v in views}
    gb_t = {v: rasterize(meshes, yaws[v], size, box, True) for v in views} if hull else gb_o
    rows = [[shade(meshes, gb_o[v], light, 'orig') for v in views],
            [shade(meshes, gb_t[v], light, 'toon') for v in views]]
    sheet = Image.new('RGB', (size[0] * len(views), size[1] * 2))
    for r_, row in enumerate(rows):
        for k, a in enumerate(row):
            sheet.paste(Image.fromarray(a), (size[0] * k, size[1] * r_))
    dr = ImageDraw.Draw(sheet)
    dr.text((6, 4), 'original (NLPP materials)', fill=(255, 255, 255))
    dr.text((6, size[1] + 4), 'toon (rewritten materials)%s' % (
        ', outline %.2f cm' % OUTLINE['width'] if hull else ''), fill=(255, 255, 255))
    sheet.save(out_png)
    return sheet


def cmd_show(recs):
    import unpack_img
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    for rec in recs:
        p, ents = parts.read_part(img, rec)
        st_ = p['strtab']
        for _, mdl in pack_models(st_, ents):
            mats = parts.parse_smat(ents[mdl['smat'] - 1][2])
            for k, m in enumerate(mats):
                names = texnames_of(ents, mdl, m)
                print('record %d %s material %d %s' % (rec, ents[mdl['smat'] - 1][1], k, names))
                _, stages = parse_comb(m.chunk('COMB'))
                for s in stages:
                    print('    orig  %s' % s)
                try:
                    nm, kind, notes = convert_any(m, names)
                    print('  -> %s %s' % (kind, '; '.join(notes)))
                    for s in parse_comb(nm.chunk('COMB'))[1]:
                        print('    toon  %s' % s)
                except Skip as e:
                    print('  -> kept (%s)' % e)


def cmd_build(out_dir, which='all', src=None, write_packs=False, log=print):
    import repack_img
    import unpack_img
    src = src or repack_img.DEFAULT_IMG
    img = unpack_img.Img(src)
    replace, summary = {}, {}
    os.makedirs(out_dir, exist_ok=True)
    for rec in rinko_records(which):
        built, report = convert_record(img, rec)
        summary[rec] = [(n, k, kind) for n, k, kind, _ in report]
        if built is None:
            continue
        replace[rec] = built
        if write_packs:
            pdir = os.path.join(out_dir, 'packs')
            os.makedirs(pdir, exist_ok=True)
            open(os.path.join(pdir, '%d.pack' % rec), 'wb').write(built[0])
    kinds = {}
    for rec, rep in summary.items():
        for n, k, kind in rep:
            key = kind if not kind.startswith('kept') else kind
            kinds[key] = kinds.get(key, 0) + 1
    log('records changed: %d of %d; materials: %s' % (len(replace), len(summary),
                                                      json.dumps(kinds, ensure_ascii=False)))
    json.dump({'source': src, 'set': which, 'params': {k: profile(k) for k in PROFILES},
               'changed_records': sorted(replace), 'materials': {str(k): v for k, v in summary.items()}},
              open(os.path.join(out_dir, 'records.json'), 'w'), indent=1)
    dst = os.path.join(out_dir, 'romfs', 'img.bin')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    repack_img.write_img(src, dst, replace, [], log=log)
    return dst, sorted(replace)


def cmd_pack(src, dst):
    import every_outfit as eo
    import repack_img
    data = open(src, 'rb').read()
    strtab, ents = eo.pack_entries(data)
    datas, report, changed = convert_entries(strtab, ents)
    kind = data[5]
    mem = [struct.unpack_from('<I', data, 0x20 + 32 * i + 16)[0] for i in range(len(ents))]
    E = repack_img.Entry
    new = [E(t, n, d, mf, t not in ('MDL ', 'TEXI', 'YAML')) for (t, n, _), d, mf in zip(ents, datas, mem)]
    built = repack_img.build_pack(repack_img.Pack(kind, new, strtab, struct.unpack_from('<B', data, 4)[0]))
    open(dst, 'wb').write(built[0])
    for r in report:
        print(r[:3])


DIAG_UPPER_Y = 95.0


def set_lut_upload(d, lut, words):
    """overwrite the 256 words of LUT `lut` in a Dump's upload (sizes unchanged)."""
    for i, c in enumerate(d.cmds):
        if c.reg == 0x1C5 and (c.params[-1] >> 8) & 0x1F == lut:
            c.params[-1] = lut << 8
            k = 0
            for c2 in d.cmds[i + 1:]:
                if not 0x1C8 <= c2.reg < 0x1D0:
                    break
                n = len(c2.params)
                c2.params = list(words[k:k + n])
                k += n
            return k == 256
    return False


def set_regs(d, values):
    """change already-written registers of a Dump in place: {reg: value}."""
    done = set()
    for c in d.cmds:
        for j, (reg, _) in enumerate(c.regs()):
            if reg in values:
                c.params[j] = values[reg]
                done.add(reg)
    if done != set(values):
        raise Skip('registers %s not in the DUMP' % sorted(set(values) - done))


def diag_material(m, mode):
    head, stages = parse_comb(m.chunk('COMB'))
    matc = m.chunk('MATC')
    d = smat.Dump(m.chunk('DUMP'))
    r = d.regs()
    out = parts.Material(list(m.chunks))
    if mode == 'A':
        if len(stages) >= 6:
            raise Skip('6 stages')
        k, = free_consts(stages, 1)
        stages.append(st(1, (PREV, KONST, KONST), (0, 0, 0), konst=k))
        out.set_chunk('COMB', encode_comb(head, stages))
        out.set_chunk('MATC', set_const(matc, k, (255, 0, 0, 255)))
        return out, 'A: COMB + stage modulate(prev, K%d), MATC const%d = red' % (k, k)
    if mode == 'B':
        cfg0, cfg1 = r.get(0x1C3, 0), r.get(0x1C4, 0)
        if (cfg1 >> 19) & 1 or ((cfg0 >> 2) & 3) != 2:
            raise Skip('no FR on the secondary alpha')
        if not set_lut_upload(d, 3, [4095 if (i >= 128) else 0 for i in range(256)]):
            raise Skip('FR upload not found')
        set_regs(d, {0x1D0: r[0x1D0] | (2 << 12), 0x1D1: nib(r[0x1D1], 3, 3), 0x1D2: nib(r[0x1D2], 3, 0)})
        k, = free_consts(stages, 1)
        new, done = [], False
        for s in stages:
            sa = [j for j, src, op in s.used_colour() if src == SEC_SRC and op == 2]
            if sa and not done and s.cop == 2 and s.csrc[0] == PREV and sa == [1] and not s.cbuf:
                new.append(st(8, (SEC_SRC, KONST, PREV), (2, 0, 0), konst=k))
                done = True
            elif sa and not done and s.cop == 8 and sa == [2]:
                s.cop = 1
                new += [s, st(8, (SEC_SRC, KONST, PREV), (2, 0, 0), konst=k)]
                done = True
            else:
                new.append(s)
        if not done or len(new) > 6:
            raise Skip('no "+ secondary.alpha" stage to recolour')
        out.set_chunk('COMB', encode_comb(head, new))
        out.set_chunk('MATC', set_const(matc, k, (0, 255, 0, 255)))
        out.set_chunk('DUMP', d.encode())
        return out, ('B: DUMP FR LUT = step at N.L 0 (1 on the shadow side), 0x1d1 FR input L.N, '
                     '0x1d0 FR signed, 0x1d2 FR x1; COMB "+S.a" -> "+S.a*K%d", MATC const%d = green' % (k, k))
    if mode == 'C':
        if (r.get(0x1C4, 0x7F0000) >> 16) & 1:
            raise Skip('no D0')
        if not set_lut_upload(d, 0, [4095] * 256):
            raise Skip('D0 upload not found')
        set_regs(d, {0x1D2: nib(r[0x1D2], 0, 1)})
        out.set_chunk('DUMP', d.encode())
        out.set_chunk('MATC', set_colour(matc, 3, (0, 0, 255)))
        return out, 'C: DUMP D0 LUT = 1.0, 0x1d2 D0 x2; MATC spec0 = blue'
    raise ValueError(mode)


def cmd_diag(out_dir, src=None, log=print):
    import repack_img
    import unpack_img
    src = src or repack_img.DEFAULT_IMG
    img = unpack_img.Img(src)
    replace, report = {}, {}
    for rec in rinko_records('all'):
        pk = repack_img.read_pack(img, rec)
        ents = [(e.tag.decode('latin-1'), e.name, e.data) for e in pk.entries]
        datas = [x for _, _, x in ents]
        rep, changed = [], False
        for _, mdl in pack_models(pk.strtab, ents):
            si, ei = mdl['smat'] - 1, mdl['smes'] - 1
            name = ents[si][1]
            mats = parts.parse_smat(datas[si])
            meshes, _ = parts.parse_smes(datas[ei])
            for k, m in enumerate(mats):
                texn = texnames_of(ents, mdl, m)
                if name.startswith(('r_face', 'r_hand')):
                    continue
                if name.startswith('r_00_'):
                    mode = 'C'
                else:
                    ys = [mm.verts['pos'][:, 1] for mm in meshes if mm.material == k]
                    if not ys:
                        continue
                    y = float(np.concatenate(ys).mean())
                    try:
                        kind = classify(m, texn)
                    except Skip:
                        kind = 'kept'
                    if y > DIAG_UPPER_Y:
                        if kind != 'cloth':
                            continue
                        mode = 'A'
                    else:
                        mode = 'B'
                try:
                    mats[k], what = diag_material(m, mode)
                    changed = True
                    rep.append((name, k, what))
                except Skip as e:
                    rep.append((name, k, '%s kept: %s' % (mode, e)))
            datas[si] = parts.write_smat(mats)
        report[rec] = rep
        if changed:
            for e, x in zip(pk.entries, datas):
                if x != e.data:
                    e.data, e.zdata, e.layout = x, None, None
            replace[rec] = repack_img.build_pack(pk)
    os.makedirs(out_dir, exist_ok=True)
    counts = {}
    for rep in report.values():
        for _, _, what in rep:
            key = what.split(',')[0] if 'kept' not in what else what
            counts[key] = counts.get(key, 0) + 1
    for k_, v in sorted(counts.items()):
        log('%5d  %s' % (v, k_))
    json.dump({'source': src, 'mode': 'diagnostic', 'changed_records': sorted(replace),
               'materials': {str(k): v for k, v in report.items()}},
              open(os.path.join(out_dir, 'records.json'), 'w'), indent=1)
    dst = os.path.join(out_dir, 'romfs', 'img.bin')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    repack_img.write_img(src, dst, replace, [], log=log)
    log('changed records: %d' % len(replace))
    return sorted(replace)


def main(argv):
    def opt(name, default=None):
        if name in argv:
            i = argv.index(name)
            v = argv[i + 1]
            del argv[i:i + 2]
            return v
        return default
    v = opt('--outline')
    if v is not None:
        OUTLINE['width'] = float(v)
    for k, f in (('threshold', float), ('softness', float), ('tones', int), ('rim', float), ('lift', float),
                 ('lit', float)):
        v = opt('--' + k)
        if v is not None:
            OVERRIDES[k] = f(v)
    if not argv:
        print(__doc__)
        return
    cmd = argv[0]
    if '--v1' in argv:
        MODE['v'] = 1
        argv = [x for x in argv if x != '--v1']
        cmd = argv[0]
    if cmd == 'show':
        cmd_show([int(x) for x in argv[1:]])
    elif cmd == 'records':
        r = rinko_records(argv[1] if len(argv) > 1 else 'all')
        print(len(r), r)
    elif cmd == 'build':
        which = opt('--set', 'all')
        src = opt('--src')
        packs = '--packs' in argv
        argv = [a for a in argv if a != '--packs']
        cmd_build(argv[1], which, src, packs)
    elif cmd == 'pack':
        cmd_pack(argv[1], argv[2])
    elif cmd == 'diag':
        cmd_diag(argv[1], opt('--src'))
    elif cmd == 'preview':
        views = opt('--views', 'front,side,back').split(',')
        size = tuple(int(x) for x in opt('--size', '300,480').split(','))
        ylim = opt('--ylim')
        ylim = tuple(float(x) for x in ylim.split(',')) if ylim else None
        lt = opt('--light')
        light = None
        if lt:
            v = [float(x) for x in lt.split(',')]
            light = Light(v[:3], *v[3:])
        preview(argv[1], argv[2:], views, size, light=light, ylim=ylim)
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
