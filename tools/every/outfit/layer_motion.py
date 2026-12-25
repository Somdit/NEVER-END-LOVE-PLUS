# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Layer checks of the appended parts through NLPP's motions."""
import json
import os
import struct
import sys
import time
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import every_outfit as eo
import line_hits_gpu

MOTION_RECORD = 4075
MOTION_IDS = 1370
MOTIONS = [
    (657, 'AM_TUUJYOUTAIKI_01_00', 'room idle (the coordinate screen)'),
    (667, 'AM_TUUJYOUARUKI_01_00', 'walk'),
    (878, 'LK_ARUKI_01_01', 'walk'),
    (872, 'LK_TAIKI_01_01', 'idle, 440 script calls'),
    (874, 'LK_TAIKI_03_01', 'idle, 289 calls'),
    (877, 'LK_TAIKI_06_01', 'idle, 203 calls'),
    (873, 'LK_TAIKI_02_01', 'idle, 187 calls'),
    (978, 'SS_TACHITAIKI_01_00', 'standing idle, 331 calls'),
    (920, 'LN_DTAETAIKI_00_00', 'date idle, 211 calls'),
    (921, 'AN_DATETAIKI_00_00', 'date idle, 133 calls'),
]
TOL = 0.05
REACH = 4.0
REACH_FURISODE = 8.0
REACH_SLEEVE_HANG = 20.0
HEM_TOL = 5.0
SET_MIN = 3
SLEEVE_PAST = 2.0
EVERY_REF = os.path.join(HERE, 'every_motion_ref.json')
EVERY_TOL = 0.3
_every = None
ACCEPTED = os.path.join(HERE, 'motion_accepted.json')
_accepted = None
KNOWN_OPEN = os.path.join(HERE, 'motion_known_open.json')
_known = None
HEM_ANGLES = 48
LEG_BONES = (13, 14, 15, 16, 17, 18)
CHAIN_BONES = tuple(sorted({b for top, rest in eo.SKIRT_CHAINS.items() for b in (top,) + rest}))
KIMONO_BONES = tuple(sorted({b for side in eo.KIMONO_CHAINS.values() for ch in side for b in ch}))


def motion_segments(mid, girl):
    """the body MOT segments of motion id `mid` for the girl (ware 0) -> [(entry name, parsed Mot)]."""
    import mot as motmod
    p, ents = eo.read_pack(MOTION_RECORD)
    by = {n: d for t, n, d in ents}
    ml, s2m = by['MotionList.mobin'], by['Script2Motion.mobin']
    files = [struct.unpack_from('<hh', ml, 4 * i) for i in range(len(ml) // 4)]
    ids = np.frombuffer(s2m, '<i2').reshape(9, len(s2m) // (9 * 4), 2)
    fi = int(ids['mrn'.index(girl), mid, 0])
    rec = files[2 if fi == -1 else fi][0]
    p, ents = eo.read_pack(rec)
    return [(n, motmod.parse(d)) for t, n, d in ents if t == 'MOT ' and not n.rsplit('.', 1)[0].endswith('_skirt')]


class Frames:
    """a motion segment's channel values per frame, bone id -> {channel bit: value}."""

    def __init__(self, m):
        import mot as motmod
        self.m = m
        self.curves = [(tr.bone, {ch: m.keys(t, ch) for ch in tr.channels}) for t, tr in enumerate(m.tracks)]
        self.eval = motmod.eval_keys

    def at(self, frame):
        return {b: {ch: self.eval(k, frame) for ch, k in chs.items()} for b, chs in self.curves}


class Rig:
    """a skeleton's skinning matrices per frame: vertex' = A[bone] vertex + c[bone] (bind -> posed)."""

    def __init__(self, skel):
        self.skel = skel
        self.hang = [[skel.index[b] for b in ch] for side in eo.KIMONO_CHAINS.values() for ch in side
                     if all(b in skel.index for b in ch)]

    def pose(self, chan):
        from every_mot import euler_mat
        sk = self.skel
        local = {}
        for i, (bid, par, t, r, s) in enumerate(sk.bones):
            ch = chan.get(bid)
            if not ch:
                continue
            t, r = list(t), list(r)
            for c, v in ch.items():
                if c >= 6:
                    t[8 - c] = v
                elif c >= 3:
                    r[5 - c] = v
            local[bid] = (euler_mat(*r), np.array(t, float))
        R, T = sk.pose(local)
        for ch in self.hang:
            par = sk.parent[ch[0]]
            d = T[par] + R[par] @ np.array(sk.bones[ch[0]][2], float) - sk.T[ch[0]]
            R[ch], T[ch] = sk.R[ch], sk.T[ch] + d
        A = np.einsum('bij,bkj->bik', R, sk.R)
        c = T - np.einsum('bij,bj->bi', A, sk.T)
        return A, c


class Piece:
    """a part's meshes for posing (outer_cloth's selection: skin False cloth, True own skin, None both)."""

    def __init__(self, ents, skin=False, around=None):
        part = eo.NlppPart(ents)
        self.skel = part.skel
        self.key = next(d for t, n, d in ents if t == 'BONE')
        comb = [len(m.chunk('COMB')) for m in part.mats]
        P, N, U, T, L, I, W, off = [], [], [], [], [], [], [], 0
        for k, (pos, tris, uv, ids, w, mat) in enumerate(part.triangles()):
            if skin is not None and (comb[mat] != 24) != skin:
                continue
            nrm = part.meshes[k].verts['nrm'].astype(float)
            L.append(np.einsum('nd,nd->n', nrm, eo.outward(pos, part.skel)) < -0.2)
            U.append((around or eo.around_spine)(pos, part.skel))
            P.append(pos), N.append(nrm), T.append(tris + off), I.append(ids), W.append(w)
            off += len(pos)
        self.empty = not P
        if self.empty:
            return
        lining = np.concatenate(L)
        tris = np.vstack(T)
        self.bind, self.u = np.vstack(P), np.vstack(U)
        self.tris = tris[~lining[tris].all(1)]
        self.outer = ~lining
        ids = np.vstack(I)
        self.idx = np.vectorize(self.skel.index.get)(ids)
        self.w = np.vstack(W)
        bid = np.array([b[0] for b in self.skel.bones])
        on_kimono = ((self.w > 0.05) & np.isin(bid[self.idx], KIMONO_BONES)).any(1)
        self.kimono = bool(on_kimono.any())
        self.sleeve = (np.abs(self.bind[self.tris].mean(1)[:, 0]) > abs(self.skel.pos(23)[0])) | \
            on_kimono[self.tris].any(1)
        self.on_kimono = on_kimono
        on_chain = (self.w * np.isin(bid[self.idx], CHAIN_BONES)).sum(1) > 0.5
        self.chain = on_chain[self.tris].all(1)
        self._hem = None

    def hem(self):
        if self._hem is None:
            c = self.skel.pos(12)
            tris = self.tris[(self.bind[self.tris, 1] < c[1]).all(1) & ~self.on_kimono[self.tris].any(1)]
            E = np.unique(np.sort(np.vstack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), 1), axis=0)
            pa, pb = self.bind[E[:, 0]], self.bind[E[:, 1]]
            a, b, t = [], [], []
            for k in range(HEM_ANGLES):
                th = 2 * np.pi * k / HEM_ANGLES
                d = np.array([np.sin(th), np.cos(th)])
                sa = (pa[:, 0] - c[0]) * d[1] - (pa[:, 2] - c[2]) * d[0]
                sb = (pb[:, 0] - c[0]) * d[1] - (pb[:, 2] - c[2]) * d[0]
                cross = (sa * sb < 0) | (sa == 0)
                tt = np.where(cross, sa / np.where(sa == sb, 1.0, sa - sb), 0.0)
                q = pa + tt[:, None] * (pb - pa)
                ok = cross & ((q[:, 0] - c[0]) * d[0] + (q[:, 2] - c[2]) * d[1] > 0)
                if ok.any():
                    j = np.nonzero(ok)[0][np.argmin(q[ok, 1])]
                    a.append(E[j, 0]), b.append(E[j, 1]), t.append(tt[j])
            self._hem = (np.array(a, int), np.array(b, int), np.array(t, float))
        return self._hem

    def posed(self, A, c):
        """-> outer_cloth's dict (pos, dir, tris, outer, bind) at the skinning matrices A, c."""
        M = np.einsum('nk,nkij->nij', self.w, A[self.idx])
        cc = np.einsum('nk,nki->ni', self.w, c[self.idx])
        pos = np.einsum('nij,nj->ni', M, self.bind) + cc
        u = np.einsum('nij,nj->ni', M, self.u)
        u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-9)
        return {'pos': pos, 'dir': u, 'tris': self.tris, 'outer': self.outer, 'bind': self.bind}


def under_hem(cl, g, pts):
    """one-piece cl posed as g (posed), points (posed) -> mask of the points lower than the posed hem (Piece.hem) where it is nearest to them in plan."""
    a, b, t = cl.hem()
    if not len(a):
        return np.zeros(len(pts), bool)
    h = g['pos'][a] + t[:, None] * (g['pos'][b] - g['pos'][a])
    d = ((pts[:, None, 0] - h[None, :, 0]) ** 2 + (pts[:, None, 2] - h[None, :, 2]) ** 2)
    return pts[:, 1] < h[np.argmin(d, 1), 1]


def feet(pc):
    """mask of a legs part's vertices below her ankle joints (bind pose): her feet."""
    return pc.bind[:, 1] < min(pc.skel.pos(15)[1], pc.skel.pos(18)[1])


def in_box(g, b, keep):
    """the vertices of keep of a legs part (posed b) within the posed one-piece g's box (+ 1 cm)."""
    lo, hi = g['pos'].min(0) - 1.0, g['pos'].max(0) + 1.0
    return keep & np.all((b['pos'] > lo) & (b['pos'] < hi), 1)


def legs_kept(cl, g, b, keep, foot):
    """the vertices of a legs part (posed b, keep: its outer layer not hidden in her body, foot: feet()) a one-piece cl (posed g) is tested against: within the garment's box (in_box), and of her feet only those not under its hem (under_hem)."""
    keep = in_box(g, b, keep)
    if (keep & foot).any():
        keep = keep & ~(foot & under_hem(cl, g, b['pos']))
    return keep


def missing_packs(packs):
    """the NEW_PARTS ids without a pack in the folder packs (a build's converted packs, new_parts.pack_path): they are not run."""
    import new_parts
    return [p['id'] for p in new_parts.NEW_PARTS if not os.path.exists(new_parts.pack_path(p, packs))]


def garments(girl, packs):
    """[(label, kind, ents)] the appended tops / one-pieces of the girl that have a pack in the folder packs, and the stock parts they are built on (convert --template), each once."""
    import new_parts
    out, seen = [], set()
    for p in new_parts.NEW_PARTS:
        path = new_parts.pack_path(p, packs)
        if new_parts.GIRLS[p['girl']] != girl or not os.path.exists(path):
            continue
        kind = p['row']['kind']
        out.append(('new %d' % p['id'], kind, eo.pack_entries(open(path, 'rb').read())[1]))
        args = new_parts.CONVERT[p['id']]
        rec = int(args[args.index('--template') + 1])
        if rec not in seen:
            seen.add(rec)
            out.append(('stock %d' % rec, kind, eo.read_part_cached(rec)[1]))
    return out


def template_of(pid):
    import new_parts
    args = new_parts.CONVERT[pid]
    return int(args[args.index('--template') + 1])


def cloth_profile(ents, girl):
    part = eo.NlppPart(ents)
    comb = [len(m.chunk('COMB')) for m in part.mats]
    P, I, W = [], [], []
    for pos, tris, uv, ids, w, mat in part.triangles():
        if comb[mat] == 24:
            P.append(pos), I.append(ids), W.append(w)
    if not P:
        return None, 0.0, None, False
    pos, ids, w = np.vstack(P), np.vstack(I), np.vstack(W)
    low = pos[:, 1] < eo.girl_marks(girl)['crotch']
    fam = None
    if low.any():
        legs = w[low][np.isin(ids[low], LEG_BONES)].sum()
        chain = w[low][np.isin(ids[low], CHAIN_BONES)].sum()
        fam = 'legs' if legs > chain else 'chain'
    kimono = bool(((w > 0.05) & np.isin(ids, KIMONO_BONES)).any())
    return float(pos[:, 1].min()), float(np.abs(pos[:, 0]).max()), fam, kimono


def her_stock(girl, kind):
    """[(part, record)] of her stock parts of fsp kind 0 (one-pieces) or 1 (tops), each record once."""
    import new_parts
    parts, unpack_img = eo.nlpp_parts()
    table = parts.part_table()
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    try:
        out, seen = [], set()
        for cat, row in new_parts.fsp_rows(img, 'mrn'.index(girl)):
            p = struct.unpack_from('<h', row)[0]
            if cat == kind and p in table and table[p] not in seen:
                seen.add(table[p])
                out.append((p, table[p]))
        return out
    finally:
        img.f.close()


def free_chain_parts(packs):
    """the appended parts with free cloth (the pack's json: fit.free, every_outfit.free_report; a part converted with --free-cloth whose garment has no such cloth has none): on EVERY's skirt joints that cloth hangs whole on NLPP's skirt chain."""
    import new_parts
    out = set()
    for p in new_parts.NEW_PARTS:
        try:
            fit = json.load(open(new_parts.pack_path(p, packs) + '.json', encoding='utf-8')).get('fit') or {}
        except OSError:
            continue
        if (fit.get('free') or {}).get('free'):
            out.add('new %d' % p['id'])
    return out


def chain_reference(girl, gs, packs):
    free = free_chain_parts(packs)
    stock = []
    for p, rec in her_stock(girl, 0):
        try:
            prof = cloth_profile(eo.read_part_cached(rec)[1], girl)
        except Exception:
            continue
        if prof[2] == 'chain':
            stock.append((prof[0], rec))
    out = {}
    for lab, kind, ents in gs:
        if lab in free and kind == 0 and stock and Piece(ents).chain.any():
            hem = cloth_profile(ents, girl)[0]
            out[lab] = min(stock, key=lambda x: (abs(x[0] - hem), x[1]))[1]
    return out


def comparable(girl, gs):
    """the comparison sets of each appended garment of gs ([(label, kind, ents)]): {label: {'cloth' or 'sleeve': [stock record, ...]}}."""
    wrist = eo.girl_marks(girl)['wrist']
    prof = {}

    def stock(kind):
        if kind not in prof:
            prof[kind] = []
            for p, rec in her_stock(girl, kind):
                try:
                    prof[kind].append((rec,) + cloth_profile(eo.read_part_cached(rec)[1], girl))
                except Exception:
                    continue
        return prof[kind]
    out = {}
    for lab, kind, ents in gs:
        if not lab.startswith('new'):
            continue
        hem, reach, fam, kimono = cloth_profile(ents, girl)
        sets = {}
        if kind == 0 and fam:
            c = sorted((abs(h - hem), rec) for rec, h, r, f, k in stock(0) if f == fam)
            sets['cloth'] = sorted(rec for d, rec in c if d <= HEM_TOL) if sum(d <= HEM_TOL for d, rec in c) >= SET_MIN \
                else sorted(rec for d, rec in c[:SET_MIN])
        if kind == 1 and reach >= wrist - SLEEVE_PAST:
            sets['sleeve'] = sorted(rec for rec, h, r, f, k in stock(1) if r >= wrist - SLEEVE_PAST)
        out[lab] = {what: s for what, s in sets.items() if s}
    return out


def judged(row, st):
    s = st or [row[0], 0, 0.0, 0, 0.0]
    if len(row) >= 7:
        sb, ss = (s[5], s[6]) if len(s) >= 7 else (s[2], 0.0)
        return [('cloth', row[5], sb), ('sleeve', row[6], ss)]
    return [('cloth', row[2] if row[1] else 0.0, s[2])]


def run(girl, out_path, packs, motions=None, only=None, log=print):
    hidden = eo.in_body(girl)
    gs = [g for g in garments(girl, packs) if only is None or g[0] in only or g[0].startswith('stock')]
    bots = [(p, Piece(eo.read_part_cached(rec)[1])) for p, rec in eo.her_bottoms(girl)]
    legs = [(p, Piece(eo.read_part_cached(rec)[1], skin=None, around=eo.around_legs)) for p, rec in eo.her_legs(girl)]
    gp = [(lab, kind, Piece(ents), Piece(ents, skin=True)) for lab, kind, ents in gs]
    sets = comparable(girl, gs)
    tmpl = {lab: 'stock %d' % template_of(int(lab.split()[1])) for lab, kind, ents in gs if lab.startswith('new')}
    free = free_chain_parts(packs)
    cref = chain_reference(girl, gs, packs)
    chain_rows, chain_ref = {}, {lab: {'rec': rec, 'rows': {}} for lab, rec in cref.items()}
    set_pc = {}

    def set_piece(rec):
        if rec not in set_pc:
            set_pc[rec] = Piece(eo.read_part_cached(rec)[1])
            rigs.setdefault(set_pc[rec].key, Rig(set_pc[rec].skel))
        return set_pc[rec]
    refs = {}
    hid_b = {p: hidden(pc.bind) for p, pc in bots + legs}
    foot_b = {p: feet(pc) for p, pc in legs}
    hid_bt = {p: ~hidden(pc.bind[pc.tris].mean(1)) for p, pc in bots}
    rigs = {}
    for pc in [pc for p, pc in bots + legs] + [x for g in gp for x in g[2:] if not x.empty]:
        rigs.setdefault(pc.key, Rig(pc.skel))
    rows, mots = {}, []
    want = [m for m in MOTIONS if motions is None or m[0] in motions]
    use_gpu = line_hits_gpu.available()
    log('%s: line tests on the %s' % (girl, 'GPU (CuPy)' if use_gpu else 'CPU'))

    def batched(g, cl, kind, s, items, reach, chain=False):
        if not items:
            return {}
        cnt = [int(b['outer'].sum()) for p, b in items]
        O = np.vstack([b['pos'][b['outer']] for p, b in items])
        D = np.vstack([b['dir'][b['outer']] for p, b in items])
        subs = [(None, reach)]
        if cl.kimono:
            subs += [(~cl.sleeve, reach), (cl.sleeve, REACH_SLEEVE_HANG)]
        elif kind == 1:
            subs += [(~cl.sleeve, reach), (cl.sleeve, reach)]
        if chain:
            subs += [(~cl.chain, reach), (cl.chain, reach)]
        T = line_hits_gpu.Triangles([(g['pos'], g['tris'])])
        res = line_hits_gpu.nearest(O, D, np.zeros(len(O), np.int64), T, 12.0, subs)
        thr = [~(sf > 0) & (sb > 0) & (np.nan_to_num(tb) < -0.05) for tf, sf, tb, sb in res]
        skin = None
        if kind == 1 and s is not None:
            Ts = line_hits_gpu.Triangles([(b['pos'], b['tris'][hid_bt[p]]) for p, b in items])
            ns_ = len(s['pos'])
            grp = np.repeat(np.arange(len(items)), ns_)
            tf, sf, tb, sb = line_hits_gpu.nearest(np.tile(s['pos'], (len(items), 1)), np.tile(s['dir'], (len(items), 1)),
                                                   grp, Ts, 12.0, [(None, 4.0)])[0]
            skin = (~(sf > 0) & (sb > 0) & (np.nan_to_num(tb) < -0.05), tb, ns_)
        out = {}
        a = 0
        for k, ((p, b), c) in enumerate(zip(items, cnt)):
            sl = slice(a, a + c)
            a += c

            def depth(j):
                m = thr[j][sl]
                return int(m.sum()), (round(float(-res[j][2][sl][m].min()), 2) if m.any() else 0.0)
            n, dp = depth(0)
            split = []
            if cl.kimono:
                split = [depth(1)[1] if n else 0.0, depth(2)[1]]
            elif n and kind == 1:
                split = [depth(1)[1], depth(2)[1]]
            ns, ds = 0, 0.0
            if skin is not None:
                st, tb, ns_ = skin[0][k * ns_:(k + 1) * ns_], skin[1][k * ns_:(k + 1) * ns_], skin[2]
                ns, ds = int(st.sum()), (round(float(-tb[st].min()), 2) if st.any() else 0.0)
            out[p] = (n, dp, split, ns, ds) + ((depth(len(subs) - 2), depth(len(subs) - 1)) if chain else ())
        return out
    t0 = time.time()
    for mid, name, why in want:
        for seg, m in motion_segments(mid, girl):
            fr = Frames(m)
            mots.append([mid, name, seg, m.last_frame + 1])
            key = '%d/%s' % (mid, seg)
            for f in range(m.last_frame + 1):
                chan = fr.at(f)
                mats = {}
                posed = {}

                def pose(pc):
                    if pc.key not in mats:
                        mats[pc.key] = rigs[pc.key].pose(chan)
                    if id(pc) not in posed:
                        posed[id(pc)] = pc.posed(*mats[pc.key])
                    return posed[id(pc)]

                def through(g, b, sel=None, reach=REACH):
                    if sel is not None:
                        g = dict(g, tris=g['tris'][sel])
                    n, cov, depth, clear = eo.covered_through(g, b, lambda x: np.zeros(len(x), bool), reach_b=reach)
                    return n, (depth if n else 0.0)
                frame_rows = {}
                for lab, kind, cl, sk in gp:
                    if cl.empty:
                        continue
                    g = pose(cl)
                    reach = REACH_FURISODE if cl.kimono else REACH
                    on_chain = lab in free and kind == 0 and bool(cl.chain.any())
                    items = []
                    for p, pc in (legs if kind == 0 else bots):
                        b = dict(pose(pc))
                        keep = b['outer'] & ~hid_b[p]
                        if kind == 0:
                            b['boxed'], b['foot'] = in_box(g, b, keep), foot_b[p]
                            keep = legs_kept(cl, g, b, keep, foot_b[p])
                        if not keep.any():
                            continue
                        b['outer'] = keep
                        items.append((p, b))
                    pre = batched(g, cl, kind, pose(sk) if kind == 1 and not sk.empty else None, items, reach,
                                  on_chain) if use_gpu else {}
                    for p, b in items:
                        if p in pre:
                            n, depth, split, ns, ds = pre[p][:5]
                            if on_chain:
                                (n, depth), ch = pre[p][5:]
                        else:
                            if on_chain:
                                n, depth = through(g, b, ~cl.chain, reach)
                                ch = through(g, b, cl.chain, reach)
                            else:
                                n, depth = through(g, b, reach=reach)
                            ns, ds = 0, 0.0
                            split = []
                            if cl.kimono:
                                split = [through(g, b, ~cl.sleeve, reach)[1] if n else 0.0,
                                         through(g, b, cl.sleeve, REACH_SLEEVE_HANG)[1]]
                            elif n and kind == 1:
                                split = [through(g, b, ~cl.sleeve, reach)[1], through(g, b, cl.sleeve, reach)[1]]
                            if kind == 1 and not sk.empty:
                                s = pose(sk)
                                tf, sf, tb, sb = eo.line_hits(s['pos'], s['dir'], b['pos'], b['tris'][hid_bt[p]], 12.0, 4.0)
                                st = ~(sf > 0) & (sb > 0) & (np.nan_to_num(tb) < -0.05)
                                ns, ds = int(st.sum()), (round(float(-tb[st].min()), 2) if st.any() else 0.0)
                        if n or ns or (split and split[1]):
                            row = [f, n, depth, ns, ds] + split
                            rows.setdefault(lab, {}).setdefault(str(p), {}).setdefault(key, []).append(row)
                            frame_rows[(lab, p)] = (row, b)
                        if on_chain and ch[0]:
                            chain_rows.setdefault(lab, {}).setdefault(str(p), {}).setdefault(key, []).append([f] + list(ch))
                    if lab in cref:
                        spc = set_piece(cref[lab])
                        sg = pose(spc)
                        its = [(p, dict(b, outer=b['boxed'] & ~(b['foot'] & under_hem(spc, sg, b['pos']))))
                               for p, b in items]
                        its = [(p, b) for p, b in its if b['outer'].any()]
                        rp = batched(sg, spc, 0, None, its, reach, True) if use_gpu else {}
                        for p, b in its:
                            ch = rp[p][6] if p in rp else through(sg, b, spc.chain, reach)
                            if ch[0]:
                                chain_ref[lab]['rows'].setdefault(str(p), {}).setdefault(key, []).append([f] + list(ch))
                for lab, kind, cl, sk in gp:
                    if not sets.get(lab):
                        continue
                    for (lb, p), (row, b) in [x for x in frame_rows.items() if x[0][0] == lab]:
                        st = frame_rows.get((tmpl[lab], p), (None,))[0]
                        for what, ours, ref in judged(row, st):
                            if what not in sets[lab] or not ours or (ref and ours <= ref + TOL):
                                continue
                            ds = []
                            for rec in sets[lab][what]:
                                spc = set_piece(rec)
                                sel = None if what == 'cloth' and len(row) < 7 else \
                                    (spc.sleeve if what == 'sleeve' else ~spc.sleeve)
                                sg = pose(spc)
                                sb = dict(b, outer=b['boxed'] & ~(b['foot'] & under_hem(spc, sg, b['pos']))) \
                                    if 'boxed' in b else b
                                ds.append(through(sg, sb, sel, REACH_FURISODE if cl.kimono else REACH)[1])
                            refs.setdefault(lab, {}).setdefault(str(p), {}).setdefault(key, []).append(
                                [f, what, round(float(np.median(ds)), 2), round(float(min(ds)), 2)])
                if f % 25 == 0:
                    log('%s %s %s frame %d/%d (%.0f s)' % (girl, name, seg, f, m.last_frame, time.time() - t0))
            if use_gpu:
                line_hits_gpu.free()
    res = {'girl': girl, 'motions': mots, 'rows': rows, 'sets': sets, 'refs': refs, 'chain': chain_rows,
           'chain_ref': chain_ref,
           'hang': sorted(lab for lab, kind, cl, sk in gp if cl.kimono),
           'templates': {lab: template_of(int(lab.split()[1])) for lab, kind, ents in gs if lab.startswith('new')}}
    if out_path:
        json.dump(res, open(out_path, 'w'))
    return res


def merge(results):
    """one girl's run() results of several motions -> one result."""
    out = {'girl': results[0]['girl'], 'motions': [], 'rows': {}, 'refs': {}, 'chain': {}, 'chain_ref': {},
           'sets': results[0].get('sets', {}), 'hang': results[0].get('hang', []), 'templates': results[0]['templates']}
    for r in results:
        out['motions'] += r['motions']
        for what in ('rows', 'refs', 'chain'):
            for lab, by in r.get(what, {}).items():
                for p, keys in by.items():
                    out[what].setdefault(lab, {}).setdefault(p, {}).update(keys)
        for lab, e in r.get('chain_ref', {}).items():
            o = out['chain_ref'].setdefault(lab, {'rec': e['rec'], 'rows': {}})
            for p, keys in e['rows'].items():
                o['rows'].setdefault(p, {}).update(keys)
    return out


def check(packs, out_dir=None, workers=8, log=print, parts=None):
    import hashlib
    import subprocess
    import tempfile
    workers = int(os.environ.get('LAYER_MOTION_WORKERS', workers))
    tmp = None
    if not out_dir:
        tmp = tempfile.TemporaryDirectory()
        out_dir = tmp.name
    os.makedirs(out_dir, exist_ok=True)
    h = hashlib.sha1(open(os.path.abspath(__file__), 'rb').read())
    h.update(open(os.path.join(HERE, 'line_hits_gpu.py'), 'rb').read())
    for n in sorted(f for f in os.listdir(packs) if f.endswith('.pack')):
        h.update(n.encode() + hashlib.sha1(open(os.path.join(packs, n), 'rb').read()).digest())
    h.update(repr(sorted(parts) if parts else None).encode())
    stamp = h.hexdigest()
    skipped = missing_packs(packs)
    if skipped:
        log('motion check: no pack in %s, not run (their listed cases stay): %s' % (
            packs, ', '.join(map(str, skipped))))

    def done(job):
        p = os.path.join(out_dir, '%s_%d.done' % job)
        return os.path.exists(p) and open(p).read() == stamp
    jobs = [(g, mid) for mid, name, why in MOTIONS for g in 'rmn']
    todo, running = [j for j in jobs if not done(j)], []
    if len(todo) < len(jobs):
        log('motion check: %d of %d girl / motion pairs already done with these packs' % (len(jobs) - len(todo), len(jobs)))
    env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    python = os.environ.get('LAYER_MOTION_PYTHON') or sys.executable
    log('motion check: %d processes at a time with %s' % (workers, python))
    t0 = time.time()
    while todo or running:
        while todo and len(running) < workers:
            g, mid = todo.pop(0)
            cmd = [python, os.path.abspath(__file__), 'run', g, os.path.join(out_dir, '%s_%d.json' % (g, mid)),
                   '--motions=%d' % mid, '--packs=' + packs] + (['--parts=' + ','.join(map(str, parts))]
                                                                 if parts else [])
            with open(os.path.join(out_dir, '%s_%d.log' % (g, mid)), 'w') as out:
                running.append(((g, mid), subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, env=env)))
        time.sleep(2)
        for job, pr in [r for r in running if r[1].poll() is not None]:
            running.remove((job, pr))
            if pr.returncode:
                raise RuntimeError('layer_motion run %s %d failed (exit %d, log in %s)' % (job + (pr.returncode, out_dir)))
            with open(os.path.join(out_dir, '%s_%d.done' % job), 'w') as f:
                f.write(stamp)
            log('motion check: girl %s motion %d done (%d of %d, %.0f s)' % (
                job + (len(jobs) - len(todo) - len(running), len(jobs), time.time() - t0)))
    results = {job: json.load(open(os.path.join(out_dir, '%s_%d.json' % job))) for job in jobs}
    probs = []
    for g in 'rmn':
        res = merge([r for (gg, mid), r in results.items() if gg == g])
        json.dump(res, open(os.path.join(out_dir, 'motion_%s.json' % g), 'w'))
        frames = sum(m[3] for m in res['motions'])
        worst = {}
        for lab, p, key, f, d, sd, what in compare(res):
            k = (lab, p, what)
            n = worst.get(k, (0, None))[0] + 1
            if k not in worst or d - sd > worst[k][1][2] - worst[k][1][3]:
                worst[k] = (n, (key, f, d, sd))
            else:
                worst[k] = (n, worst[k][1])
        log('girl %s: %d frames of %d motions, %d garment / piece pairs failing' % (g, frames, len(MOTIONS), len(worst)))
        for lab, n in sorted(every_cleared(res).items()):
            log('  %s: %d piece-frames no deeper than EVERY\'s own (%s, every_motion_ref.json)' % (
                lab, n, every_ref()[lab.split()[-1]]['every']))
        for lab, h in sorted(hanging(res).items()):
            log('  %s: hanging sleeve chains, in-game physics not simulated; ours vs NLPP furisode template %d: '
                '%d frames through (template through in %d), %d deeper than the template + TOL; ours - template '
                'median %.2f, 90th percentile %.2f cm; deepest ours %.2f, template %.2f cm' % (
                    lab, res['templates'][lab], h['frames'], h['tpl_through'], h['deeper'], h['median'], h['p90'],
                    h['max_ours'], h['max_tpl']))
        acc = {}
        for x in set(compare(res, accept=False)) - set(compare(res, known=False)):
            acc[x[0]] = acc.get(x[0], 0) + 1
        for lab, n in sorted(acc.items()):
            log('  %s: %d piece-frames in accepted cases (motion_accepted.json)' % (lab, n))
        within = known_split(compare(res, known=False))[1]
        mine = {k: e for k, e in known_open().items() if 'new %d' % k[0] in res['templates']}
        if mine:
            log('  known open clipping (motion_known_open.json): %d groups listed, %d piece-frames, deepest %.2f cm; '
                'this run: %d groups within their entries, %d piece-frames' % (
                    len(mine), sum(e['frames'] for e in mine.values()), max(e['max_depth'] for e in mine.values()),
                    len(within), sum(n for n, d, e in within.values())))
        for lab, c in sorted(chain_class(res).items()):
            log('  %s: free cloth on the skirt chain over her legs parts (verified in the game, not offline: the '
                'chain hangs rigid here, the game swings it with leg colliders): %d piece-frames through, deepest '
                '%.2f cm; NLPP\'s chain one-piece %d of the nearest hem: %d piece-frames, deepest %.2f cm' % (
                    lab, c['frames'], c['deepest'], c['rec'], c['ref_frames'], c['ref_deepest']))
        for lab, (n, k) in sorted(beats_best(res).items()):
            log('  %s: %d frames judged against its comparison set %s, %d no deeper than the set\'s best' % (
                lab, n, res['sets'].get(lab), k))
        for (lab, p, what), (n, (key, f, d, sd)) in sorted(worst.items()):
            probs.append('%s over %s (%s): %d frames, worst %s f%d: %.2f cm (stock %.2f)' % (lab, p, what, n, key, f, d, sd))
    if tmp:
        tmp.cleanup()
    return probs


def every_ref():
    """{part id (str): {'every': prefab, 'bottoms': {piece: EVERY prefab}, 'motions': {motion key: {piece: {region: [depth, frame]}}}}} from EVERY_REF ({} without the file)."""
    global _every
    if _every is None:
        _every = json.load(open(EVERY_REF)) if os.path.exists(EVERY_REF) else {}
    return _every


def every_depth(lab, piece, key, what):
    """EVERY's own deepest for garment label lab ('new <id>') over piece (part id) in motion key and region what, or None where it is not recorded or EVERY's garment does not go through."""
    e = every_ref().get(lab.split()[-1], {}).get('motions', {}).get(key, {}).get(str(piece), {}).get(what)
    return e[0] if e and e[0] > 0 else None


def accepted_cases():
    """{(part id, motion key, what, piece): case} from ACCEPTED ({} without the file)."""
    global _accepted
    if _accepted is None:
        cases = json.load(open(ACCEPTED))['cases'] if os.path.exists(ACCEPTED) else []
        _accepted = {(c['part'], k, c['what'], str(p)): c for c in cases for k in c['motions'] for p in c['pieces']}
    return _accepted


def is_accepted(lab, piece, key, what, depth):
    c = accepted_cases().get((int(lab.split()[-1]), key, what, str(piece))) if lab.startswith('new') else None
    return c is not None and depth <= c['max_depth']


def known_open():
    """{(part id, motion key, what, piece): entry} from KNOWN_OPEN ({} without the file)."""
    global _known
    if _known is None:
        groups = json.load(open(KNOWN_OPEN))['groups'] if os.path.exists(KNOWN_OPEN) else []
        _known = {(g['part'], g['motion'], g['what'], str(g['piece'])): g for g in groups}
    return _known


def known_split(rows):
    """failing rows (compare's) -> (rows outside the known open groups or over them, {group: (frames, deepest, entry)} of the listed groups within their entries)."""
    by = defaultdict(list)
    for r in rows:
        by[(int(r[0].split()[-1]), r[2], r[6], str(r[1]))].append(r)
    out, within = [], {}
    for k, rs in by.items():
        e = known_open().get(k) if rs[0][0].startswith('new') else None
        if e is not None and len({r[3] for r in rs}) <= e['frames'] and max(r[4] for r in rs) <= e['max_depth']:
            within[k] = (len({r[3] for r in rs}), max(r[4] for r in rs), e)
        else:
            out += rs
    return out, within


def compare(res, accept=True, known=True):
    """the frames where an appended part fails -> [(garment, piece, motion/segment, frame, new depth, reference depth, what)]."""
    rows, refs = res['rows'], res.get('refs', {})
    hang = set(res.get('hang', []))
    worse = lambda o, t: o > 0 and (t == 0.0 or o > t + TOL)
    out = []
    for lab, tpl in res['templates'].items():
        stock = rows.get('stock %d' % tpl, {})
        for p, by in rows.get(lab, {}).items():
            for key, frames in by.items():
                ref = {r[0]: r for r in stock.get(p, {}).get(key, [])}
                med = {(r[0], r[1]): r[2] for r in refs.get(lab, {}).get(p, {}).get(key, [])}
                for r in frames:
                    f, s = r[0], ref.get(r[0])
                    for what, o, t in judged(r, s):
                        if what == 'sleeve' and lab in hang:
                            continue
                        m = med.get((f, what))
                        e = every_depth(lab, p, key, what)
                        if worse(o, t) and not (m is not None and o <= m + TOL) and not (e is not None and o <= e + EVERY_TOL) \
                                and not (accept and is_accepted(lab, p, key, what, o)):
                            out.append((lab, p, key, f, o, t if m is None else m, what))
                    if r[3] and worse(r[4], s[4] if s else 0.0) and not (accept and is_accepted(lab, p, key, 'skin', r[4])):
                        out.append((lab, p, key, f, r[4], s[4] if s else 0.0, 'skin'))
    return known_split(out)[0] if accept and known else out


def chain_class(res):
    def count(by):
        rows = [r for keys in by.values() for rs in keys.values() for r in rs]
        return len(rows), max([r[2] for r in rows], default=0.0)
    out = {}
    for lab, e in res.get('chain_ref', {}).items():
        n, d = count(res.get('chain', {}).get(lab, {}))
        rn, rd = count(e['rows'])
        out[lab] = {'frames': n, 'deepest': d, 'rec': e['rec'], 'ref_frames': rn, 'ref_deepest': rd}
    return out


def every_cleared(res):
    """{garment: piece-frames that fail against the stock part and its set but pass on EVERY's own depth}."""
    global _every
    keep = every_ref()
    try:
        _every = {}
        without = compare(res)
    finally:
        _every = keep
    out = {}
    with_every = set(compare(res))
    for x in without:
        if x not in with_every:
            out[x[0]] = out.get(x[0], 0) + 1
    return out


def hanging(res):
    rows, out = res['rows'], {}
    for lab in res.get('hang', []):
        if lab not in res['templates']:
            continue
        stock = rows.get('stock %d' % res['templates'][lab], {})
        d, tt, mo, mt = [], 0, 0.0, 0.0
        for p, by in rows.get(lab, {}).items():
            for key, frames in by.items():
                ref = {r[0]: r for r in stock.get(p, {}).get(key, [])}
                for r in frames:
                    o, t = {w: (a, b) for w, a, b in judged(r, ref.get(r[0]))}['sleeve']
                    if o <= 0:
                        continue
                    d.append(o - t)
                    tt += t > 0
                    mo, mt = max(mo, o), max(mt, t)
        if d:
            out[lab] = {'frames': len(d), 'tpl_through': tt, 'deeper': int(sum(x > TOL for x in d)),
                        'median': float(np.median(d)), 'p90': float(np.percentile(d, 90)), 'max_ours': mo, 'max_tpl': mt}
    return out


def beats_best(res):
    """{garment: (frames with a set reference, of those ours no deeper than the set's best)}."""
    rows, refs = res['rows'], res.get('refs', {})
    out = {}
    for lab, by in refs.items():
        n = k = 0
        for p, keys in by.items():
            for key, lst in keys.items():
                ours = {(r[0], what): o for r in rows.get(lab, {}).get(p, {}).get(key, []) for what, o, t in judged(r, None)}
                for f, what, m, best in lst:
                    n += 1
                    k += ours.get((f, what), 0.0) <= best + TOL
        out[lab] = (n, k)
    return out


def main(argv):
    if len(argv) >= 4 and argv[1] == 'run':
        opt = dict(a.split('=', 1) for a in argv[4:] if '=' in a)
        motions = [int(x) for x in opt['--motions'].split(',')] if '--motions' in opt else None
        only = ['new %s' % x for x in opt['--parts'].split(',')] if '--parts' in opt else None
        res = run(argv[2], argv[3], opt['--packs'], motions, only)
        bad = compare(res)
        print('%s: %d frame failures' % (argv[2], len(bad)))
        return 0
    if len(argv) >= 2 and argv[1] == 'check':
        opt = dict(a.split('=', 1) for a in argv[2:] if '=' in a)
        probs = check(opt['--packs'], opt.get('--out'),
                      parts=[int(x) for x in opt['--parts'].split(',')] if '--parts' in opt else None)
        for p in probs:
            print('PROBLEM:', p)
        return 1 if probs else 0
    if len(argv) >= 3 and argv[1] == 'report':
        for path in argv[2:]:
            res = json.load(open(path))
            bad = compare(res)
            worst = {}
            for lab, p, key, f, d, sd, what in bad:
                k = (lab, p, what)
                if k not in worst or d - sd > worst[k][2] - worst[k][3]:
                    worst[k] = (key, f, d, sd, 0)
                worst[k] = worst[k][:4] + (worst[k][4] + 1,)
            print('%s: %d frames worse than the stock part' % (res['girl'], len(bad)))
            for (lab, p, what), (key, f, d, sd, n) in sorted(worst.items()):
                print('  %s over %s (%s): %d frames, worst %s f%d: %.2f cm (stock %.2f)' % (lab, p, what, n, key, f, d, sd))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
