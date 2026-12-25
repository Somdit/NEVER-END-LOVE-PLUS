# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY outfit part (vX_CC_NNN prefab) -> New Love Plus+ part pack, refitted to NLPP's girl."""
import json
import math
import os
import pickle
import re
import struct
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths

ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
W = local_paths.WORK
CACHE = os.path.join(W, 'nlpp', 'outfits', 'cache')
CALIB = os.path.join(HERE, 'every_outfit_calib.json')
INDEX_TSV = os.path.join(W, 'nlpp', 'img', 'index.tsv')
M = np.diag([-1.0, 1.0, 1.0])
MAX_PALETTE = 20
MAX_GROUP_VERTS, MAX_GROUP_INDICES = 1100, 4800


def cmd_dump(wrappers):
    import model
    os.makedirs(CACHE, exist_ok=True)
    for w in wrappers:
        p = model.load_part(w)
        meshes = []
        for me in p.meshes:
            meshes.append({k: getattr(me, k) for k in ('name', 'pos', 'normal', 'uv', 'weight', 'bone',
                                                        'bones', 'bind', 'node', 'subs')})
            for idx, mat in me.subs:
                png = os.path.join(CACHE, mat + '.png')
                if not os.path.exists(png):
                    im = model.texture(mat)
                    if im is not None:
                        im.save(png)
                png = os.path.join(CACHE, mat + ALPHA_SUFFIX)
                if not os.path.exists(png):
                    im = model.alpha_mask(mat)
                    if im is not None:
                        im.save(png)
        pickle.dump({'name': w, 'bones': p.bones, 'meshes': meshes}, open(os.path.join(CACHE, w + '.pkl'), 'wb'), 2)
        print(w, [(m['name'], len(m['pos']), [(len(i) // 3, mt) for i, mt in m['subs']]) for m in meshes])


def load_every(wrapper):
    path = os.path.join(CACHE, wrapper + '.pkl')
    if not os.path.exists(path):
        import pythons
        subprocess.run(pythons.command('3.7') + [os.path.abspath(__file__), 'dump', wrapper], check=True)
    return pickle.load(open(path, 'rb'))


ALPHA_SUFFIX = '.alpha.png'


def every_texture(material):
    """a material's colour texture (RGBA) from the cache."""
    from PIL import Image
    p = os.path.join(CACHE, material + '.png')
    if not os.path.exists(p):
        return None
    im = Image.open(p).convert('RGBA')
    q = os.path.join(CACHE, material + ALPHA_SUFFIX)
    if os.path.exists(q):
        im.putalpha(Image.open(q).convert('L').resize(im.size))
    return im


def nlpp_parts():
    import parts
    import unpack_img
    return parts, unpack_img


class Skel:
    """an NLPP girl skeleton (BONE entry): world rest transforms and the depth-first table."""

    def __init__(self, bone_bytes):
        import mot
        from every_mot import euler_mat
        self.bones = mot.parse_bone(bone_bytes)
        self.ids = [b[0] for b in self.bones]
        self.index = {b: i for i, b in enumerate(self.ids)}
        self.parent = [b[1] for b in self.bones]
        R, T = [], []
        for i, (bid, par, t, r, s) in enumerate(self.bones):
            lr = euler_mat(*r)
            if par < 0:
                R.append(lr)
                T.append(np.array(t, float))
            else:
                R.append(R[par] @ lr)
                T.append(T[par] + R[par] @ np.array(t, float))
        self.R, self.T = np.array(R), np.array(T)
        kids = {}
        for i, p in enumerate(self.parent):
            kids.setdefault(p, []).append(i)
        self.dfs = []

        def walk(i):
            self.dfs.append(self.ids[i])
            for k in kids.get(i, []):
                walk(k)
        for r in kids[-1]:
            walk(r)

    def pos(self, bid):
        return self.T[self.index[bid]]

    def pose(self, local):
        """local: bone id -> (R 3x3, t 3) overrides."""
        from every_mot import euler_mat
        R, T = [], []
        for i, (bid, par, t, r, s) in enumerate(self.bones):
            lr, lt = local.get(bid, (euler_mat(*r), np.array(t, float)))
            if par < 0:
                R.append(lr)
                T.append(lt)
            else:
                R.append(R[par] @ lr)
                T.append(T[par] + R[par] @ lt)
        return np.array(R), np.array(T)


def read_pack(rec):
    parts, unpack_img = nlpp_parts()
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    return parts.read_part(img, rec)


_packs = {}


def read_part_cached(rec):
    if rec not in _packs:
        _packs[rec] = read_pack(rec)
    return _packs[rec]


class NlppPart:
    """meshes of an NLPP part pack (its first model, or the model named `model`, e.g. m_04_000_05 of the leg pack), bind pose, with bone ids per vertex."""

    def __init__(self, ents, model=None):
        parts, _ = nlpp_parts()
        self.ents = ents

        def entry(tag, ext):
            return next(d for t, n, d in ents if t == tag and (model is None or n == model + ext))
        self.skel = Skel(entry('BONE', '.bone'))
        self.meshes, self.table = parts.parse_smes(entry('SMES', '.smes'))
        self.mats = parts.parse_smat(entry('SMAT', '.smat'))

    def triangles(self):
        """-> [(positions (N,3), tris (K,3), uv (N,2), bone ids (N,4), weights (N,4), material)]."""
        out = []
        for m in self.meshes:
            v = m.verts
            ids = np.zeros((len(v), 4), int)
            tris = []
            for g in m.groups:
                used = np.unique(g.idx)
                pal = np.array([self.table[b] for b in g.boni])
                ids[used] = pal[np.minimum(v['idx'][used], len(pal) - 1)]
                tris.append(g.idx.reshape(-1, 3))
            out.append((v['pos'].astype(float), np.concatenate(tris).astype(int), v['uv'].astype(float),
                        ids, v['w'].astype(float), m.material))
        return out


_SIDE = {'Left': (22, 23, 28, 31, 13, 14, 15, 123, 289, 290),
         'Right': (34, 35, 40, 43, 16, 17, 18, 125, 297, 298)}
JOINTS = {'Hips': ('Hips', [(12, 1.0)]), 'Spine': ('Spine', [('SPINE', 1.0)]), 'Spine1': ('Spine1', [(21, 1.0)]),
          'Neck': ('Neck', [(32, 1.0)]), 'Neck_HLP': ('Neck', [(32, 1.0)]), 'Head': ('Head', [(33, 1.0)])}
for _s, (_sh, _arm, _fore, _hand, _up, _leg, _foot, _toe, _br, _br1) in _SIDE.items():
    JOINTS.update({
        _s + 'Shoulder': (_s + 'Shoulder', [(_sh, 1.0)]),
        _s + 'SLD_HLP1': (_s + 'Shoulder', [(_sh, 0.5), (_arm, 0.5)]),
        _s + 'Arm': (_s + 'Arm', [(_arm, 1.0)]),
        _s + 'SLD_HLP2': (_s + 'Arm', [(_arm, 1.0)]),
        _s + 'Elbow_HLP': (_s + 'Arm', [(_arm, 0.5), (_fore, 0.5)]),
        _s + 'Elbow_nouse': (_s + 'Arm', [(_arm, 0.5), (_fore, 0.5)]),
        _s + 'Forearm': (_s + 'Forearm', [(_fore, 1.0)]),
        _s + 'Arm_CON': (_s + 'Forearm', [(_fore, 1.0)]),
        _s + 'Hand': (_s + 'Hand', [(_hand, 1.0)]),
        _s + 'UpLeg': (_s + 'UpLeg', [(_up, 1.0)]),
        _s + 'UpLeg_HLP': (_s + 'UpLeg', [(_up, 1.0)]),
        _s + 'Leg_HLP': (_s + 'UpLeg', [(_up, 0.5), (_leg, 0.5)]),
        _s + 'Leg': (_s + 'Leg', [(_leg, 1.0)]),
        _s + 'Knee_HLP': (_s + 'Leg', [(_leg, 1.0)]),
        _s + 'Foot': (_s + 'Foot', [(_foot, 1.0)]),
        _s + 'ToeBase': (_s + 'Foot', [(_toe, 1.0)]),
        _s + 'Breast': (_s + 'Breast', [(_br, 1.0)]),
        _s + 'Breast1': (_s + 'Breast', [(_br1, 1.0)]),
    })
GROUPS = ['Hips', 'Spine', 'Spine1', 'Neck', 'Head'] + [s + g for s in ('Left', 'Right') for g in (
    'Shoulder', 'Arm', 'Forearm', 'Hand', 'UpLeg', 'Leg', 'Foot', 'Breast')]
FREE_GROUPS = [g for g in GROUPS if not g.startswith('Right')]
GROUP_MAIN = {'Hips': 12, 'Spine': 20, 'Spine1': 21, 'Neck': 32, 'Head': 33, 'LeftShoulder': 22,
              'LeftArm': 23, 'LeftForearm': 28, 'LeftHand': 31, 'LeftUpLeg': 13, 'LeftLeg': 14,
              'LeftFoot': 15, 'LeftBreast': 289}


def every_joint(path):
    """an EVERY bone path -> (group, weight map)."""
    names = path.split('/')
    for k in range(len(names) - 1, -1, -1):
        n = names[k]
        if n in JOINTS:
            g, wm = JOINTS[n]
            if n.endswith('Hand') and k < len(names) - 1:
                return g, finger_map(path) or wm
            return g, wm
        if n.startswith('skirt'):
            return 'Hips', [('SKIRT', 1.0)]
    return 'Hips', [(12, 1.0)]


def finger_map(path):
    from every_mot import BONE_MAP
    inv = {p: b for b, p in BONE_MAP.items()}
    while path:
        if path in inv:
            return [(inv[path], 1.0)]
        path = path.rsplit('/', 1)[0] if '/' in path else ''
    return None


SKIRT_CHAINS = {303: (304, 305, 306), 307: (308, 309, 310), 311: (84, 312, 313), 314: (85, 315, 316),
                317: (86, 318, 319), 320: (87, 321, 322)}


class EveryMesh:
    """one EVERY skinned mesh, mirrored into NLPP's handedness and centimetres."""

    def __init__(self, me):
        self.name = me['name']
        self.pos = (np.asarray(me['pos'], float) @ M.T) * 100.0
        self.normal = np.asarray(me['normal'], float) @ M.T
        self.uv = np.asarray(me['uv'], float)
        self.weight = np.asarray(me['weight'], float)
        self.bone = np.asarray(me['bone'], int)
        self.bones = me['bones']
        self.subs = [(np.asarray(i, int).reshape(-1, 3), mat) for i, mat in me['subs']]
        binv = np.array([np.linalg.inv(np.asarray(b, float)) for b in me['bind']])
        self.joint = (binv[:, :3, 3] @ M.T) * 100.0
        info = [every_joint(p) for p in self.bones]
        self.group = np.array([GROUPS.index(g) for g, wm in info])
        self.wmap = [wm for g, wm in info]


class Refit:
    """per transform group an affine map L x + t (NLPP cm <- EVERY mirrored cm), blended with the EVERY skin weights."""

    def __init__(self, params=None):
        self.p = {g: (np.eye(3), np.zeros(3)) for g in FREE_GROUPS}
        if params:
            for g, v in params.items():
                a = np.array(v, float).reshape(3, 4)
                self.p[g] = (a[:, :3], a[:, 3])

    def affine(self, g):
        if g.startswith('Right'):
            L, t = self.p['Left' + g[5:]]
            return M @ L @ M, M @ t
        return self.p[g]

    def apply(self, em, normals=False):
        As = [self.affine(g) for g in GROUPS]
        out = np.zeros_like(em.pos)
        nout = np.zeros_like(em.pos)
        for k in range(4):
            w = em.weight[:, k]
            g = em.group[em.bone[:, k]]
            for gi in np.unique(g[w > 0]):
                sel = (g == gi) & (w > 0)
                L, t = As[gi]
                out[sel] += w[sel, None] * (em.pos[sel] @ L.T + t)
                if normals:
                    nout[sel] += w[sel, None] * (em.normal[sel] @ np.linalg.inv(L))
        if normals:
            nout /= np.maximum(np.linalg.norm(nout, axis=1, keepdims=True), 1e-9)
            return out, nout
        return out

    def to_json(self):
        return {g: np.hstack([L, t[:, None]]).round(5).tolist() for g, (L, t) in self.p.items()}


def leg_param(y, hip, knee, ankle):
    """height along the legs: 0 at the hip joints, 1 at the knees, 2 at the ankles (linear beyond)."""
    return np.where(y >= knee, (hip - y) / (hip - knee), 1.0 + (knee - y) / (knee - ankle))


def leg_height(t, hip, knee, ankle):
    """the inverse of leg_param."""
    return np.where(t <= 1.0, hip - t * (hip - knee), knee - (t - 1.0) * (knee - ankle))


def fit_lengths(em, pos, skel):
    """the mapped cloth below her hip joints moved up or down so that it lands at the leg_param on her legs that the EVERY vertex has on EVERY's (FIT_LENGTHS)."""
    cloth = np.zeros(len(pos), bool)
    for tris, mat in em.subs:
        if '999_base' not in mat:
            cloth[np.unique(tris.ravel())] = True
    nl = [float(skel.pos(b)[1]) for b in NLPP_LEG_BONES]
    y = pos[:, 1]
    sel = cloth & (y < nl[0])
    if not sel.any():
        return pos, 0, 0.0
    target = np.zeros(len(pos))
    target[sel] = leg_height(leg_param(em.pos[sel, 1], *EVERY_LEG_JOINTS), *nl)
    edges = np.arange(np.floor(y[sel].min()), nl[0] + 1.0, 1.0)

    def offsets(m):
        """(band heights, monotone target - height) of the cloth in mask m."""
        band = np.digitize(y[m], edges)
        ys = np.array([np.median(y[m][band == k]) for k in np.unique(band)])
        ts = np.array([np.median(target[m][band == k]) for k in np.unique(band)])
        return ys, np.maximum.accumulate(ts) - ys

    hips = skel.pos(12)
    ang = np.arctan2(pos[:, 0] - hips[0], pos[:, 2] - hips[2]) % (2 * np.pi)
    step = 2 * np.pi / FIT_LENGTHS_SECTORS
    u = ang / step
    k0 = np.floor(u).astype(int) % FIT_LENGTHS_SECTORS
    w = u - np.floor(u)
    off = np.zeros(len(pos))
    for k in range(FIT_LENGTHS_SECTORS):
        m = sel & (np.abs((ang - k * step + np.pi) % (2 * np.pi) - np.pi) < step)
        ys, o = offsets(m if m.sum() >= 20 else sel)
        share = np.where(k0 == k, 1.0 - w, 0.0) + np.where((k0 + 1) % FIT_LENGTHS_SECTORS == k, w, 0.0)
        off += share * np.interp(y, ys, o)
    f = np.clip((nl[0] - y) / FIT_LENGTHS_BAND, 0.0, 1.0)
    f = f * f * (3 - 2 * f) * cloth
    out = pos.copy()
    out[:, 1] += f * off
    d = np.abs(out[:, 1] - pos[:, 1])
    return out, int((d > 1e-6).sum()), float(d.max()) if len(d) else 0.0


def _free_blur(P):
    """row-normalised Gaussian (FREE_SIGMA) over points P, sparse."""
    import scipy.sparse as sp
    from scipy.spatial import cKDTree
    ij = cKDTree(P).query_pairs(3.0 * FREE_SIGMA, output_type='ndarray').reshape(-1, 2)
    g = np.exp(-0.5 * (np.linalg.norm(P[ij[:, 0]] - P[ij[:, 1]], axis=1) / FREE_SIGMA) ** 2)
    n = len(P)
    G = sp.coo_matrix((np.r_[g, g, np.ones(n)], (np.r_[ij[:, 0], ij[:, 1], np.arange(n)],
                                                 np.r_[ij[:, 1], ij[:, 0], np.arange(n)])), (n, n)).tocsr()
    return sp.diags(1.0 / np.asarray(G.sum(1)).ravel()) @ G


FREE_LEG_BONES = ('UpLeg', 'Leg', 'Foot', 'ToeBase')


def free_share(ems, wrap=False):
    """per entry of ems, per vertex: its share of the free-cloth transform (FREE_CLOTH)."""
    P, S, where = [], [], []
    for k, (em, pos, nrm, subs) in enumerate(ems):
        v = np.unique(np.concatenate([t.ravel() for t, m in em.subs if '999_base' not in m] + [np.zeros(0, int)]))
        if not len(v):
            continue
        names = [b.split('/')[-1] for b in em.bones]
        on = np.array([('skirt' in b.lower()) or (wrap and b.endswith(FREE_LEG_BONES)) for b in names])
        w = (em.weight[v] * on[em.bone[v]]).sum(1)
        if wrap:
            w = w * (1.0 - _off_arms(em))[v]
        P.append(em.pos[v]), S.append(w), where.append((k, v))
    out = [np.zeros(len(e[1])) for e in ems]
    if not P:
        return out
    P, S = np.vstack(P), np.concatenate(S)
    s = _free_blur(P) @ S
    t = np.clip(leg_param(P[:, 1], *EVERY_LEG_JOINTS) / FREE_FADE, 0.0, 1.0)
    s *= t * t * (3 - 2 * t)
    o = 0
    for k, v in where:
        out[k][v] = s[o:o + len(v)]
        o += len(v)
    return out


def free_hem(ems, share):
    P, T, off = [], [], 0
    for (em, pos, nrm, subs), f in zip(ems, share):
        t = _cloth_tris(em, subs)
        if t is not None:
            t = t[(t < len(em.pos)).all(1)]
            P.append(em.pos)
            T.append(t[(f[t] > 0.5).all(1)] + off)
            off += len(em.pos)
    if not P or not sum(len(t) for t in T):
        return None
    h = lowest_round(np.vstack(P), np.vstack(T), np.array([0.0, float(every_joints()['LeftUpLeg'][2])]),
                     EVERY_LEG_JOINTS[0])[0]
    return h[np.isfinite(h)]


def free_transform(rf, girl, skel, hem):
    J = every_joints()
    ez = [float(J[b][2]) for b in ('LeftUpLeg', 'LeftLeg', 'LeftFoot')]
    nl = [skel.pos(b) for b in NLPP_LEG_BONES]
    ny, nz = [float(p[1]) for p in nl], [float(p[2]) for p in nl]
    ej = EVERY_LEG_JOINTS
    eb, nb = _prop_body(girl)
    nk = [float(skel.pos(b)[1]) for b in NLPP_HEIGHT_BONES]
    l0, l1 = _heights(eb[:, 1], EVERY_HEIGHT_KNOTS), _heights(nb[:, 1], nk)
    lv = np.arange(float(_heights(np.array([girl_marks(girl)['crotch']]), nk)[0]), 2.0 + 1e-9, PROP_BAND)
    sx, sz = np.median([np.array(_extent(nb, l1, v)) / np.array(_extent(eb, l0, v)) for v in lv], axis=0)
    L, c = rf.affine('Hips')
    ea = np.array([0.0, ej[0], ez[0]])
    na = L @ ea + c
    na[0] = 0.0
    d = ej[0] - hem
    v = float((d * (na[1] - leg_height(leg_param(hem, *ej), *ny))).sum() / (d * d).sum())
    t = float(leg_param(hem.min(), *ej))
    lean = (sz * (np.interp(t, (0, 1, 2), ez) - ez[0]) - (np.interp(t, (0, 1, 2), nz) - nz[0])) / d.max()
    A = np.array([[sx, 0.0, 0.0], [0.0, v, 0.0], [0.0, lean, sz]])
    return A, ea, na


def smooth_free_weights(ems, is_skin):
    rows = []
    for k, (em, pos, nrm, subs) in enumerate(ems):
        if not hasattr(em, 'chain_share'):
            continue
        ct = [t for t, m in subs if not is_skin(m)]
        if not ct:
            continue
        v = np.unique(np.concatenate([t.ravel() for t in ct]))
        rows.append((k, v, grow_vertices(em.pos, em)[v], grow_vertices(em.chain_share, em)[v]))
    if not rows or not any((f > 0).any() for k, v, P, f in rows):
        return 0
    ids = np.vstack([ems[k][0].nlpp_weights[0][v] for k, v, P, f in rows])
    ws = np.vstack([ems[k][0].nlpp_weights[1][v] for k, v, P, f in rows])
    bones = sorted(set(np.unique(ids[ws > 0]).tolist()))
    col = np.zeros(max(bones) + 1, int)
    col[bones] = np.arange(len(bones))
    D = np.zeros((len(ids), len(bones)))
    for j in range(4):
        sel = ws[:, j] > 0
        np.add.at(D, (np.nonzero(sel)[0], col[ids[sel, j]]), ws[sel, j])
    D = _free_blur(np.vstack([P for k, v, P, f in rows])) @ D
    order = np.argsort(-D, axis=1)[:, :4]
    lw = np.take_along_axis(D, order, 1)
    lw /= np.maximum(lw.sum(1, keepdims=True), 1e-9)
    li = np.array(bones)[order]
    o, n = 0, 0
    for k, v, P, f in rows:
        em = ems[k][0]
        i, w = em.nlpp_weights
        i, w = i.copy(), w.copy()
        i[v], w[v] = blend_weights(i[v], w[v], li[o:o + len(v)], lw[o:o + len(v)], f)
        em.nlpp_weights = (i, w)
        o += len(v)
        n += int((f > 0).sum())
    return n


def free_cloth(ems, rf, girl, skel):
    """see FREE_CLOTH: the cloth blended by free_share from where the body-fitting steps put it to free_transform of EVERY's place."""
    share = free_share(ems, wrap=_tube_frame(ems, girl, skel) is not None)
    chain = free_share(ems)
    hem = free_hem(ems, share)
    if hem is None or not len(hem):
        return 0, 0.0, None
    A, ea, na = free_transform(rf, girl, skel, hem)
    Ai = np.linalg.inv(A)
    moved, worst = 0, 0.0
    for (em, pos, nrm, subs), f, c in zip(ems, share, chain):
        em.free_share, em.chain_share = f, c
        m = f > 0
        if not m.any():
            continue
        w = f[m, None]
        new = (1 - w) * pos[m] + w * ((em.pos[m] - ea) @ A.T + na)
        worst = max(worst, float(np.linalg.norm(new - pos[m], axis=1).max()))
        pos[m] = new
        nq = em.normal[m] @ Ai
        nq /= np.maximum(np.linalg.norm(nq, axis=1, keepdims=True), 1e-9)
        n = (1 - w) * nrm[m] + w * nq
        nrm[m] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        moved += int(m.sum())
    return moved, worst, (round(float(A[0, 0]), 3), round(float(A[1, 1]), 3), round(float(A[2, 2]), 3))


FREE_OUTLINE_TOL = 2.0
FREE_LOCAL_TOL = 0.2
FREE_OUTLINE_STEP = 0.5
FREE_FULL = 0.95
FREE_BLEND = 0.05


def _shares(ems):
    """the free shares free_cloth gave (em.free_share, extended over later cuts), else EVERY's skirt-joint shares (free_share)."""
    if all(hasattr(e[0], 'free_share') for e in ems):
        return [grow_vertices(e[0].free_share, e[0]) for e in ems]
    return free_share(ems)


def free_report(ems, rf, girl, skel):
    share = _shares(ems)
    hem = free_hem(ems, share)
    if hem is None or not len(hem):
        return {'free': False}
    A, ea, na = free_transform(rf, girl, skel, hem)
    P0, P1, Tf, off = [], [], [], 0
    for (em, pos, nrm, subs), f in zip(ems, share):
        n = len(em.pos)
        t = _cloth_tris(em, subs)
        if t is not None:
            t = t[(t < n).all(1)]
            loose = np.zeros(n, bool)
            for idx, size, lo in _pieces(em, t):
                loose[idx] |= lo
            t = t[~loose[t].any(1)]
            Tf.append(t[(f[t] >= FREE_FULL).all(1)] + off)
        P0.append(em.pos)
        P1.append(pos[:n])
        off += n
    P0, P1, Tf = np.vstack(P0), np.vstack(P1), np.vstack(Tf)
    M = (P0 - ea) @ A.T + na
    from scipy.spatial import cKDTree
    v = np.unique(Tf)
    top = min(float(P1[v, 1].max()), float(M[v, 1].max()))
    low = max(float(P1[v, 1].min()), float(M[v, 1].min()))
    ys = np.arange(top - FREE_OUTLINE_STEP / 2, low, -FREE_OUTLINE_STEP)
    prof = []
    for Q in (P1, M):
        e = np.full((len(ys), 4), np.nan)
        for i, y in enumerate(ys):
            sg = _section(Q, Tf, y).reshape(-1, 2)
            sg = sg[np.isfinite(sg[:, 0])]
            if len(sg):
                e[i] = sg[:, 0].max(), -sg[:, 0].min(), sg[:, 1].max(), -sg[:, 1].min()
        prof.append(e)

    def line(e, k):
        """the profile of side k as points 1/8 of a step apart along its segments (gaps left open)."""
        pts = []
        for i in range(len(ys) - 1):
            if np.isfinite(e[i, k]) and np.isfinite(e[i + 1, k]):
                w = np.linspace(0.0, 1.0, 9)[:, None]
                pts.append((1 - w) * [e[i, k], ys[i]] + w * [e[i + 1, k], ys[i + 1]])
        return np.vstack(pts) if pts else np.zeros((0, 2))
    worst, at = 0.0, None
    sides = ('left', 'right', 'front', 'back')
    for k in range(4):
        a, b = line(prof[0], k), line(prof[1], k)
        if not len(a) or not len(b):
            continue
        for src, dst, sign in ((a, b, 1.0), (b, a, -1.0)):
            d, j = cKDTree(dst).query(src)
            i = int(np.argmax(d))
            if d[i] > abs(worst):
                worst = sign * float(d[i]) * (1.0 if src[i, 0] >= dst[j[i], 0] else -1.0)
                at = [round(float(src[i, 1]), 1), sides[k]]
    v, T = np.unique(Tf), Tf
    X = np.hstack([P0[v], np.ones((len(v), 1))])
    B = np.linalg.lstsq(X, P1[v], rcond=None)[0]
    r = np.zeros_like(P1)
    r[v] = P1[v] - X @ B
    E = np.unique(np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0)
    s, c = np.zeros_like(r), np.zeros(len(r))
    for a, b in ((E[:, 0], E[:, 1]), (E[:, 1], E[:, 0])):
        np.add.at(s, a, r[b])
        np.add.at(c, a, 1)
    lo = np.linalg.norm(r[v] - s[v] / np.maximum(c[v], 1)[:, None], axis=1)
    fac = np.linalg.norm(B[:3], axis=1)
    out = {'free': True, 'vertices': int(len(v)), 'map': [round(float(x), 3) for x in np.diag(A)],
           'outline_off_cm': round(worst, 2), 'outline_off_at': at,
           'remainder_rms_cm': round(float(np.sqrt((np.linalg.norm(r[v], axis=1) ** 2).mean())), 2),
           'local_rms_cm': round(float(np.sqrt((lo ** 2).mean())), 3), 'local_max_cm': round(float(lo.max()), 2),
           'factors': [round(float(x), 3) for x in fac],
           'transform': {'A': np.round(A, 5).tolist(), 'every_anchor': np.round(ea, 4).tolist(),
                         'her_anchor': np.round(na, 4).tolist()}}
    out['ok'] = bool(abs(worst) <= FREE_OUTLINE_TOL and out['local_rms_cm'] <= FREE_LOCAL_TOL)
    return out


SHAPE_SIGMA = 4.0
NOTCH_RADIUS = 14.0
NOTCH_CM = 0.5


def shape_report(ems, skel):
    """the converted cloth against EVERY's mesh (vertex for vertex)."""
    from scipy.spatial import cKDTree
    free = all(hasattr(e[0], 'free_share') for e in ems)
    P0s, P1s, Ts, Fs, off = [], [], [], [], 0
    for k, (em, pos, nrm, subs) in enumerate(ems):
        n = len(em.pos)
        T = [t for t, m in subs if '999_base' not in m]
        if T:
            T = np.vstack(T)
            T = T[(T < n).all(1)]
            Ts.append(T + off)
        P0s.append(em.pos)
        P1s.append(pos[:n])
        Fs.append(grow_vertices(em.free_share, em)[:n] if free else np.zeros(n))
        off += n
    if not Ts:
        return {}
    P0, P1, T, Fv = np.vstack(P0s), np.vstack(P1s), np.vstack(Ts), np.concatenate(Fs)
    used = np.unique(T)
    tr = cKDTree(P0[used])
    c = P0[T].mean(1)
    _, inv = np.unique(np.floor(c / (SHAPE_SIGMA / 2)).astype(np.int64), axis=0, return_inverse=True)
    inv = inv.ravel()
    ref = np.zeros((len(T), 3, 3))
    for k in range(inv.max() + 1):
        m = inv == k
        cc = c[m].mean(0)
        idx = used[tr.query_ball_point(cc, 2.5 * SHAPE_SIGMA)]
        w = np.exp(-0.5 * (np.linalg.norm(P0[idx] - cc, axis=1) / SHAPE_SIGMA) ** 2)
        A = np.hstack([P0[idx] - cc, np.ones((len(idx), 1))]) * w[:, None]
        ref[m] = np.linalg.lstsq(A, P1[idx] * w[:, None], rcond=None)[0][:3].T
    ra = np.einsum('nij,nj->ni', ref, P0[T[:, 1]] - P0[T[:, 0]])
    rb = np.einsum('nij,nj->ni', ref, P0[T[:, 2]] - P0[T[:, 0]])
    e1 = ra / np.maximum(np.linalg.norm(ra, axis=1, keepdims=True), 1e-12)
    nn = np.cross(ra, rb)
    ar = np.linalg.norm(nn, axis=1)
    ok = ar > 1e-6
    e2 = np.cross(nn / np.maximum(ar[:, None], 1e-12), e1)
    R = np.stack([np.stack([(ra * e1).sum(1), (ra * e2).sum(1)], 1), np.stack([(rb * e1).sum(1), (rb * e2).sum(1)], 1)], 2)
    D = np.stack([P1[T[:, 1]] - P1[T[:, 0]], P1[T[:, 2]] - P1[T[:, 0]]], 2)
    F = np.zeros((len(T), 3, 2))
    F[ok] = D[ok] @ np.linalg.inv(R[ok])
    sv = np.linalg.svd(F, compute_uv=False)
    area, aniso = sv[:, 0] * sv[:, 1], sv[:, 0] / np.maximum(sv[:, 1], 1e-9)

    def shares(m):
        la = np.abs(np.log(area[m]))
        return {'triangles': int(m.sum()),
                'area_off_25pct': round(float((la > np.log(1.25)).mean()), 4) if m.any() else 0.0,
                'aniso_over_1_5': round(float((aniso[m] > 1.5).mean()), 4) if m.any() else 0.0,
                'aniso_p99': round(float(np.percentile(aniso[m], 99)), 2) if m.any() else 0.0}
    out = shares(ok)
    if free:
        fm = Fv[T].mean(1)
        out['blend'] = shares(ok & (fm >= FREE_BLEND) & (fm < FREE_FULL))
    nb, _, rep_ = _open_edge_neighbours(P0, T)
    neck = np.asarray(skel.pos(32), float)
    notches = 0
    for g, ns in nb.items():
        if len(ns) != 2:
            continue
        v, a, b = rep_[g], rep_[ns[0]], rep_[ns[1]]
        if np.linalg.norm(P1[v] - neck) > NOTCH_RADIUS:
            continue
        d0 = np.linalg.norm(P0[v] - 0.5 * (P0[a] + P0[b]))
        d1 = np.linalg.norm(P1[v] - 0.5 * (P1[a] + P1[b]))
        notches += int(d1 - d0 > NOTCH_CM)
    out['neck_edge_notches'] = notches
    return out


PROP_TOL = 0.05
PROP_PIECE_MAX = 30.0
PROP_PIECE_MIN = 1.5
PROP_BAND = 0.03
PROP_ARM_BAND = 5.0
PROP_SHIFTS = (0.0, -0.05, 0.05)
EVERY_HEIGHT_KNOTS = (6.6, 47.3, 87.3, 131.4)
NLPP_HEIGHT_BONES = (15, 14, 13, 32)
EVERY_ARM_JOINT = (12.8, 127.3)
_prop_bodies = {}


def _heights(y, knots):
    """height -> level: 0 at the ankles, 1 the knees, 2 the hip joints, 3 the neck (extended linearly)."""
    k = knots
    return np.where(y < k[1], (y - k[0]) / (k[1] - k[0]),
                    np.where(y < k[2], 1 + (y - k[1]) / (k[2] - k[1]), 2 + (y - k[2]) / (k[3] - k[2])))


def _tri_samples(P, T, step=0.7):
    """points spread over triangles T of P, about one per step^2 cm^2 (fixed pattern) -> (triangle ids, barycentrics)."""
    a = 0.5 * np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)
    k = np.maximum(1, np.ceil(a / (step * step))).astype(int)
    ti = np.repeat(np.arange(len(T)), k)
    rng = np.random.default_rng(0)
    u, v = rng.random(len(ti)), rng.random(len(ti))
    f = u + v > 1
    u[f], v[f] = 1 - u[f], 1 - v[f]
    return ti, np.stack([1 - u - v, u, v], 1)


def _at(P, T, ti, bc):
    return np.einsum('nk,nkd->nd', bc, P[T[ti]])


TUBE_ANGLES = 96
TUBE_STEP = 1.0
TUBE_MIN = 3.0
TUBE_ANKLE = 1.9
TUBE_DEPTH = 0.3
TUBE_GAP = 0.1
TUBE_REACH = 6.0
TUBE_PASSES = 4
TUBE_SHIFT_MAX = 20.0
TUBE_SCALE_MAX = 0.6
RING_BINS = 24
RING_STEP = 2.0
RING_TOL = 2.0
_legs_pts = {}


def legs_points(girl):
    """(EVERY's leg skins vX_base mesh_leg_*, her bare legs X_04_000) as surface points, bind pose."""
    if girl not in _legs_pts:
        ev = []
        for me in load_every('v%s_base' % girl)['meshes']:
            em = EveryMesh(me)
            if em.name.startswith('mesh_leg_'):
                T = np.vstack([t for t, m in em.subs])
                ev.append(_at(em.pos, T, *_tri_samples(em.pos, T)))
        _legs_pts[girl] = (np.vstack(ev), surface_samples(leg_surfaces(girl), weights=False)[0])
    return _legs_pts[girl]


class LegOutline:

    def __init__(self, P, lo, hi):
        from scipy.spatial import ConvexHull
        self.h = np.arange(lo, hi + 0.5 * TUBE_STEP, TUBE_STEP)
        ang = np.arange(TUBE_ANGLES) * 2 * np.pi / TUBE_ANGLES
        u = np.stack([np.sin(ang), np.cos(ang)], 1)
        self.c = np.zeros((len(self.h), 2))
        self.r = np.zeros((len(self.h), TUBE_ANGLES))
        self.gap = np.zeros((len(self.h), TUBE_ANGLES), bool)
        for k, y in enumerate(self.h):
            q = P[np.abs(P[:, 1] - y) < TUBE_STEP][:, [0, 2]]
            a = q[ConvexHull(q).vertices]
            b = np.roll(a, -1, 0)
            cr = a[:, 0] * b[:, 1] - b[:, 0] * a[:, 1]
            c = ((a + b) * cr[:, None]).sum(0) / (3.0 * cr.sum())
            e = b - a
            den = u[:, None, 0] * e[None, :, 1] - u[:, None, 1] * e[None, :, 0]
            ac = a - c
            den = np.where(np.abs(den) > 1e-12, den, np.nan)
            s = (ac[None, :, 0] * e[None, :, 1] - ac[None, :, 1] * e[None, :, 0]) / den
            w = (ac[None, :, 0] * u[:, None, 1] - ac[None, :, 1] * u[:, None, 0]) / den
            ok = (s > 0) & (w >= -1e-9) & (w <= 1 + 1e-9)
            hit = np.where(ok, s, np.inf)
            side = a[:, 0] > c[0]
            self.c[k] = c
            self.r[k] = hit.min(1)
            self.gap[k] = (side != np.roll(side, -1))[np.argmin(hit, 1)]

    def ring(self, y):
        """the outline at height y as a closed polygon's segments (TUBE_ANGLES, 2, 2), x z."""
        ang = np.arange(TUBE_ANGLES) * 2 * np.pi / TUBE_ANGLES
        c, r = self.at(np.full(TUBE_ANGLES, y), ang)
        a = c + r[:, None] * np.stack([np.sin(ang), np.cos(ang)], 1)
        return np.stack([a, np.roll(a, -1, 0)], 1)

    def spans_gap(self, y, pts):
        """for points pts (n, 2) at height y: whether the outline in their direction from its middle spans the gap between the legs (nearest height and direction)."""
        k = int(np.clip(np.rint((y - self.h[0]) / TUBE_STEP), 0, len(self.h) - 1))
        q = pts - self.c[k]
        j = np.rint((np.arctan2(q[:, 0], q[:, 1]) % (2 * np.pi)) / (2 * np.pi) * TUBE_ANGLES).astype(int) % TUBE_ANGLES
        return self.gap[k, j]

    def at(self, y, ang=None):
        """middle (n, 2) at heights y, and the radius in directions ang (n,) when given."""
        f = np.clip((np.asarray(y, float) - self.h[0]) / TUBE_STEP, 0, len(self.h) - 1)
        k = np.minimum(np.floor(f).astype(int), len(self.h) - 2)
        w = (f - k)[:, None]
        c = self.c[k] * (1 - w) + self.c[k + 1] * w
        if ang is None:
            return c
        g = (np.asarray(ang) % (2 * np.pi)) / (2 * np.pi) * TUBE_ANGLES
        j = np.floor(g).astype(int) % TUBE_ANGLES
        j1 = (j + 1) % TUBE_ANGLES
        v = g - np.floor(g)
        rk = self.r[k, j] * (1 - v) + self.r[k, j1] * v
        rk1 = self.r[k + 1, j] * (1 - v) + self.r[k + 1, j1] * v
        return c, rk * (1 - w[:, 0]) + rk1 * w[:, 0]


def lowest_round(P, T, centre, top, n=TUBE_ANGLES):
    e = np.unique(np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0)
    e = e[(P[e[:, 0], 1] < top) & (P[e[:, 1], 1] < top)]
    out, ii, jj, tt = np.full(n, np.inf), np.full(n, -1), np.full(n, -1), np.zeros(n)
    q = P[:, [0, 2]] - centre
    for k in range(n):
        a = 2 * np.pi * k / n
        d = np.array([np.sin(a), np.cos(a)])
        sd = q[:, 0] * d[1] - q[:, 1] * d[0]
        c = sd[e[:, 0]] * sd[e[:, 1]] < 0
        if not c.any():
            continue
        i, j = e[c, 0], e[c, 1]
        t = sd[i] / (sd[i] - sd[j])
        x = P[i] + t[:, None] * (P[j] - P[i])
        front = (x[:, 0] - centre[0]) * d[0] + (x[:, 2] - centre[1]) * d[1] > 0
        if front.any():
            m = np.nonzero(front)[0][np.argmin(x[front, 1])]
            out[k], ii[k], jj[k], tt[k] = x[m, 1], i[m], j[m], t[m]
    return out, ii, jj, tt


def _tube_cloth(ems, mapped=False):
    """the cloth the rings are about, as one mesh: (EVERY's vertex positions, or with mapped ours of the same vertices; cloth triangles without arm and kimono sleeve vertices)."""
    P, T, off = [], [], 0
    for em, pos, nrm, subs in ems:
        t = _cloth_tris(em, subs)
        if t is None:
            continue
        w = (1.0 - _off_arms(em)) * ~sleeve_vertices(em)
        P.append(pos[:len(em.pos)] if mapped else em.pos)
        T.append(t[(w[t] > 0.5).all(1)] + off)
        off += len(em.pos)
    return (np.vstack(P), np.vstack(T)) if P else (None, None)


def _section(P, T, y):
    """the horizontal section of triangles T of P at height y: its segments (m, 2, 2), x z."""
    above = P[T, 1] > y
    c = above.any(1) & ~above.all(1)
    tri, ab = T[c], above[c]
    pts = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        a, b = P[tri[:, i]], P[tri[:, j]]
        x = a + ((y - a[:, 1]) / np.where(a[:, 1] != b[:, 1], b[:, 1] - a[:, 1], 1.0))[:, None] * (b - a)
        pts.append(np.where((ab[:, i] != ab[:, j])[:, None], x[:, [0, 2]], np.nan))
    pts = np.stack(pts, 1)
    order = np.argsort(~np.isfinite(pts[:, :, 0]), axis=1, kind='stable')[:, :2]
    return np.take_along_axis(pts, order[:, :, None], 1)


def _farthest(seg, centre, ang):
    """the farthest crossing of segments seg (m, 2, 2) with the ray from centre in each direction ang (angle 0 = +z, pi / 2 = +x) -> distances, -inf where none (all of them when seg is empty: no cloth at that height)."""
    u = np.stack([np.sin(ang), np.cos(ang)], 1)
    p0, p1 = seg[:, 0] - centre, seg[:, 1] - centre
    e = p1 - p0
    den = u[:, None, 0] * e[None, :, 1] - u[:, None, 1] * e[None, :, 0]
    dn = np.where(np.abs(den) > 1e-12, den, np.nan)
    s = (p0[None, :, 0] * e[None, :, 1] - p0[None, :, 1] * e[None, :, 0]) / dn
    w = (p0[None, :, 0] * u[:, None, 1] - p0[None, :, 1] * u[:, None, 0]) / dn
    return np.where((s > 0) & (w >= 0) & (w <= 1), s, -np.inf).max(1, initial=-np.inf)


def _tube_frame(ems, girl, skel):
    """(EVERY's outline, hers, EVERY's leg joints, hers, her crotch's leg_param, EVERY's crotch height) or None when EVERY's cloth does not close round both legs (TUBE_MIN)."""
    el, nl_pts = legs_points(girl)
    ej = EVERY_LEG_JOINTS
    nj = [float(skel.pos(b)[1]) for b in NLPP_LEG_BONES]
    tc = float(leg_param(girl_marks(girl)['crotch'], *nj))
    ce = float(leg_height(tc, *ej))
    oe = LegOutline(el, float(leg_height(TUBE_ANKLE, *ej)), ce)
    on = LegOutline(nl_pts, float(leg_height(TUBE_ANKLE, *nj)), girl_marks(girl)['crotch'])
    P, T = _tube_cloth(ems)
    if P is None:
        return None
    low = lowest_round(P, T, oe.at([ce - 8.0])[0], ce)
    if not np.isfinite(low[0]).all() or low[0].max() > ce - TUBE_MIN:
        return None
    return oe, on, ej, nj, tc, ce, low


def _ring_move(seg, rad, want):
    ang = np.arange(TUBE_ANGLES) * 2 * np.pi / TUBE_ANGLES
    fine = np.arange(720) * 2 * np.pi / 720
    F = _farthest(seg, np.zeros(2), fine)
    F = np.where(np.isfinite(F), F, 0.0)
    O = (rad + want)[:, None] * np.stack([np.sin(ang), np.cos(ang)], 1)

    def shortest(xs, zs, e):
        cx, cz = np.meshgrid(xs, zs, indexing='ij')
        c = np.stack([cx.ravel(), cz.ravel()], 1)
        q = (O[None] - c[:, None]) / (1.0 + e)
        k = (np.arctan2(q[..., 0], q[..., 1]) % (2 * np.pi)) / (2 * np.pi) * len(fine)
        k0 = np.floor(k).astype(int) % len(fine)
        w = k - np.floor(k)
        ok = (np.linalg.norm(q, axis=2) <= F[k0] * (1 - w) + F[(k0 + 1) % len(fine)] * w).all(1)
        if not ok.any():
            return None
        c = c[ok]
        return c[int(np.argmin(np.round((c ** 2).sum(1), 9)))]

    def search(xs, zs, es):
        for e in es:
            c = shortest(xs, zs, e)
            if c is not None:
                return c, e
        return None

    span = np.arange(-TUBE_SHIFT_MAX, TUBE_SHIFT_MAX + 1e-9, 0.5)
    hit = search(span, span, np.arange(0.0, TUBE_SCALE_MAX + 1e-9, 0.02))
    if hit is None:
        return None
    c, e = hit
    near = np.arange(-1.0, 1.0 + 1e-9, 0.05)
    hit = search(c[0] + near, c[1] + near, np.arange(max(e - 0.02, 0.0), e + 1e-9, 0.002)) or hit
    return np.array([hit[0][0], hit[0][1], hit[1]])


def _ring_lines(need, above, below, rows):
    """need (rings, k), each column >= 0, for rings 1, 2, ... TUBE_STEP below her crotch, on a grid of `above` rows, the rings and `below` rows."""
    from scipy.ndimage import correlate1d
    d = (np.arange(-above, len(need) + below) + 1.0)[:, None]
    slope = (need / d[above:above + len(need)]).max(0)
    g = np.clip(d, 0.0, len(need) + 2 * rows) * slope[None, :]
    w = np.hanning(2 * rows + 3)[1:-1]
    return correlate1d(g, w / w.sum(), axis=0, mode='constant')


def close_rings(ems, girl, skel):
    """see TUBE_*: where a ring of the mapped cloth below her crotch lies between her legs, the rings below her crotch moved out, each as a whole."""
    fr = _tube_frame(ems, girl, skel)
    if fr is None:
        return None
    oe, on, ej, nj, tc, ce, low = fr
    crotch = girl_marks(girl)['crotch']
    ys = np.arange(crotch - TUBE_STEP, float(leg_height(leg_param(low[0].max(), *ej), *nj)), -TUBE_STEP)
    if not len(ys):
        return {'between': 0, 'left': 0, 'moved': 0, 'max_cm': 0.0}
    ang = np.arange(TUBE_ANGLES) * 2 * np.pi / TUBE_ANGLES
    line = np.polyfit(on.h, on.c, 1)

    def middle(y):
        return np.outer(y, line[0]) + line[1]
    rad = np.array([_farthest(on.ring(y), middle([y])[0], ang) for y in ys]).reshape(len(ys), -1)
    u = np.stack([np.sin(ang), np.cos(ang)], 1)
    spans = np.array([on.spans_gap(y, middle([y])[0] + r[:, None] * u) for y, r in zip(ys, rad)]).reshape(len(ys), -1)
    rows = int(round(TUBE_REACH / TUBE_STEP))
    start = [pos.copy() for em, pos, nrm, subs in ems]
    fixed = np.concatenate([getattr(em, 'chain_share', np.zeros(len(em.pos)))[:len(em.pos)] <= 0.5
                            for em, pos, nrm, subs in ems if _cloth_tris(em, subs) is not None])
    between, want = None, None
    for n_pass in range(TUBE_PASSES + 1):
        P, T = _tube_cloth(ems, mapped=True)
        T = T[fixed[T].all(1)]
        secs = [_section(P, T, y) for y in ys]
        far = np.array([_farthest(s, middle([y])[0], ang) if len(s) else np.full(len(ang), -np.inf)
                        for s, y in zip(secs, ys)]).reshape(len(ys), -1)
        bad = ((np.where(np.isfinite(far), far, 0.0) - rad < -TUBE_DEPTH) & spans).any(1)
        bad &= np.array([len(s) > 0 for s in secs])
        if between is None:
            between = int(bad.sum())
        if not bad.any() or n_pass == TUBE_PASSES:
            break
        if want is None:
            Pe, Te = _tube_cloth(ems)
            scale = (nj[0] - nj[2]) / (ej[0] - ej[2])
            want = np.full(len(ys), TUBE_GAP)
            for k, y in enumerate(ys):
                ye = float(leg_height(leg_param(y, *nj), *ej))
                gap = _farthest(_section(Pe, Te, ye), oe.at([ye])[0], ang) - oe.at(np.full(TUBE_ANGLES, ye), ang)[1]
                if np.isfinite(gap).all():
                    want[k] = max(gap.min() * scale, TUBE_GAP)
        need = np.zeros((len(ys), 5))
        for k in np.nonzero(bad)[0]:
            mk = _ring_move(_section(P, T, ys[k]) - middle([ys[k]])[0], rad[k], want[k])
            if mk is None:
                raise SystemExit('close_rings: no shift within %g cm and scale within %g puts the ring at %.1f cm '
                                 'round her legs' % (TUBE_SHIFT_MAX, TUBE_SCALE_MAX, ys[k]))
            sx, sz, e = mk
            need[k] = (max(sx, 0.0), max(-sx, 0.0), max(sz, 0.0), max(-sz, 0.0), e)
        below = int(np.ceil((ys[-1] - P[:, 1].min()) / TUBE_STEP)) + rows + 1
        g = _ring_lines(need, 2 * rows + 1, below, rows)
        top = ys[0] + (2 * rows + 1) * TUBE_STEP
        gy = top - TUBE_STEP * np.arange(len(g))
        for em, pos, nrm, subs in ems:
            t = _cloth_tris(em, subs)
            if t is None:
                continue
            v = np.unique(t)
            w = ((1.0 - _off_arms(em)) * ~sleeve_vertices(em))[v]
            if hasattr(em, 'chain_share'):
                w = w * (1.0 - em.chain_share[v])
            y = pos[v, 1]
            mv = np.stack([np.interp(-y, -gy, g[:, j]) for j in range(5)], 1) * w[:, None]
            q = pos[v][:, [0, 2]] - middle(y)
            pos[v, 0] += mv[:, 4] * q[:, 0] + mv[:, 0] - mv[:, 1]
            pos[v, 2] += mv[:, 4] * q[:, 1] + mv[:, 2] - mv[:, 3]
    n, worst = 0, 0.0
    for (em, pos, nrm, subs), p0 in zip(ems, start):
        d = np.linalg.norm(pos - p0, axis=1)
        sel = d > 1e-6
        if sel.any():
            carry_normals(em, pos, nrm, _cloth_tris(em, subs), sel)
            n += int(sel.sum())
            worst = max(worst, float(d.max()))
    return {'between': between, 'left': int(bad.sum()), 'moved': n, 'max_cm': round(worst, 2)}


def ring_report(ems, girl, skel, step=None):
    fr = _tube_frame(ems, girl, skel)
    if fr is None:
        return {'tube': False}
    oe, on, ej, nj, tc, ce, low_e = fr
    crotch = girl_marks(girl)['crotch']
    P, T = _tube_cloth(ems, mapped=True)
    he, i, j, t = low_e
    y = P[i, 1] + t * (P[j, 1] - P[i, 1])
    diff = y - leg_height(leg_param(he, *ej), *nj)
    k = int(np.argmax(np.abs(diff)))
    bottom = float(leg_height(leg_param(he.max(), *ej), *nj))
    heights = np.arange(crotch - RING_STEP, bottom + 1.0, -RING_STEP)
    ang = (np.arange(RING_BINS) + 0.5) * 2 * np.pi / RING_BINS
    gaps = []
    for y in heights:
        _, rn = on.at(np.full(RING_BINS, y), ang)
        far = _farthest(_section(P, T, y), on.at([y])[0], ang)
        for bn in np.nonzero(far <= rn)[0]:
            gaps.append([round(float(y), 1), round(float(np.degrees(ang[bn])))])
    step_ok = step is None or ((step['moved'] == 0 or step['between'] > 0) and step['left'] == 0)
    return {'tube': True, 'directions': TUBE_ANGLES,
            'lowest_off_cm': round(float(diff[k]), 2), 'lowest_off_at_deg': round(360.0 * k / TUBE_ANGLES),
            'lowest_off_mean_cm': round(float(np.mean(np.abs(diff))), 2), 'rings': len(heights),
            'gap_rings': len({g[0] for g in gaps}), 'ring_gaps': len(gaps), 'gap_samples': gaps[:8],
            'step': step, 'ok': bool(np.abs(diff).max() <= RING_TOL and not gaps and step_ok)}


def _prop_body(girl):
    """(EVERY's body points, her body points): the swimsuit vX_01_002 + EVERY's leg skins, her swimsuit + legs."""
    if girl not in _prop_bodies:
        ev = []
        for w, legs in (('v%s_01_002_prefab' % girl, False), ('v%s_base' % girl, True)):
            for me in load_every(w)['meshes']:
                em = EveryMesh(me)
                if legs and not em.name.startswith('mesh_leg_'):
                    continue
                T = np.vstack([t for t, m in em.subs])
                ev.append(_at(em.pos, T, *_tri_samples(em.pos, T)))
        nl = surface_samples(body_surfaces(girl) + leg_surfaces(girl), weights=False)[0]
        _prop_bodies[girl] = (np.vstack(ev), nl)
    return _prop_bodies[girl]


def _arm_free(P, arm_x, arm_y):
    """points that are not on her T-pose arms."""
    return ~((np.abs(P[:, 0]) > arm_x) & (np.abs(P[:, 1] - arm_y) < PROP_ARM_BAND))


def _extent(P, lv, level):
    sel = np.abs(lv - level) < PROP_BAND
    if sel.sum() < 5:
        return None
    Q = P[sel]
    return float(Q[:, 0].max() - Q[:, 0].min()), float(Q[:, 2].max() - Q[:, 2].min())


def _pieces(em, T):
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    _, grp = welded_adjacency(em.pos, T)
    ng = grp.max() + 1
    e = grp[np.vstack([T[:, [0, 1]], T[:, [1, 2]]])]
    _, lab = connected_components(sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (ng, ng)), directed=False)
    v = np.unique(T)
    lv = lab[grp]
    out = []
    for c in np.unique(lv[v]):
        idx = v[lv[v] == c]
        Q0 = em.pos[idx]
        size = float(np.linalg.norm(Q0.max(0) - Q0.min(0)))
        loose = PROP_PIECE_MIN <= size <= RIGID_MAX and len(idx) >= 8
        if loose:
            a = np.sort(np.arctan2(Q0[:, 0], Q0[:, 2] - EVERY_AXIS_Z))
            gap = max(float(np.diff(a).max()) if len(a) > 1 else 0.0, float(a[0] + 2 * np.pi - a[-1]))
            loose = 2 * np.pi - gap < np.radians(RING_ANGLE)
        out.append((idx, size, loose))
    return out


def _body_cloth_tris(em, T):
    drop = _off_arms(em) >= 0.5
    for idx, size, loose in _pieces(em, T):
        if loose:
            drop[idx] = True
    return T[~drop[T].any(1)]


def proportion_report(ems, girl, skel):
    eb, nb = _prop_body(girl)
    arm_n = (float(skel.pos(23)[0]), float(skel.pos(23)[1]))
    nk = [float(skel.pos(b)[1]) for b in NLPP_HEIGHT_BONES]
    P0s, P1s, Fs, pieces = [], [], [], []
    for (em, pos, nrm, subs), f in zip(ems, _shares(ems)):
        n = len(em.pos)
        T = [t for t, m in subs if '999_base' not in m]
        if not T:
            continue
        T = np.vstack(T)
        T = T[(T < n).all(1)]
        Tk = _body_cloth_tris(em, T)
        if len(Tk):
            ti, bc = _tri_samples(em.pos, Tk)
            P0s.append(_at(em.pos, Tk, ti, bc)), P1s.append(_at(pos, Tk, ti, bc))
            Fs.append((bc * f[Tk[ti]]).sum(1))
        for idx, size, loose in _pieces(em, T):
            if PROP_PIECE_MIN <= size <= PROP_PIECE_MAX and len(idx) >= 8:
                pieces.append((em.pos[idx], pos[idx]))
    P0, P1, F = np.vstack(P0s), np.vstack(P1s), np.concatenate(Fs)
    keep = _arm_free(P0, *EVERY_ARM_JOINT) & _arm_free(P1, *arm_n)
    P0, P1, F = P0[keep], P1[keep], F[keep]
    l0, l1 = _heights(P0[:, 1], EVERY_HEIGHT_KNOTS), _heights(P1[:, 1], nk)
    b0 = eb[_arm_free(eb, *EVERY_ARM_JOINT)]
    b1 = nb[_arm_free(nb, *arm_n)]
    lb0, lb1 = _heights(b0[:, 1], EVERY_HEIGHT_KNOTS), _heights(b1[:, 1], nk)
    levels, worst, free = [], (0.0, None), 0
    for level in np.arange(1.0, 3.0001, 0.05):
        at = np.abs(l1 - level) < PROP_BAND
        if at.any() and F[at].mean() > 0.5:
            free += 1
            continue
        e1, f1 = _extent(P1, l1, level), _extent(b1, lb1, level)
        best = None
        for shift in PROP_SHIFTS:
            e0, f0 = _extent(P0, l0, level + shift), _extent(b0, lb0, level + shift)
            if None in (e0, e1, f0, f1):
                continue
            d = ((e1[0] / f1[0]) / (e0[0] / f0[0]) - 1, (e1[1] / f1[1]) / (e0[1] / f0[1]) - 1)
            if best is None or max(map(abs, d)) < max(map(abs, best)):
                best = d
        if best is None:
            continue
        dw, dd = best
        levels.append((round(float(level), 2), round(dw, 3), round(dd, 3)))
        for d in (dw, dd):
            if abs(d) > abs(worst[0]):
                worst = (round(d, 3), round(float(level), 2))
    bad_levels = [lv_ for lv_ in levels if max(abs(lv_[1]), abs(lv_[2])) > PROP_TOL]
    pr = []
    for Q0, Q1 in pieces:
        s0 = np.linalg.svd(Q0 - Q0.mean(0), compute_uv=False)
        s1 = np.linalg.svd(Q1 - Q1.mean(0), compute_uv=False)
        r = [s1[1] / s1[0] / (s0[1] / s0[0]) - 1]
        if s0[2] / s0[0] > 0.1:
            r.append(s1[2] / s1[0] / (s0[2] / s0[0]) - 1)
        d = max(r, key=abs)
        pr.append((round(float(d), 3), [round(float(x), 1) for x in Q1.mean(0)], round(float(np.linalg.norm(Q0.max(0) - Q0.min(0))), 1)))
    bad_pieces = sorted([p for p in pr if abs(p[0]) > PROP_TOL], key=lambda p: -abs(p[0]))
    return {'levels': len(levels), 'levels_failed': len(bad_levels), 'worst_level': worst, 'profile': levels,
            'levels_free': free, 'pieces': len(pr), 'pieces_failed': len(bad_pieces), 'worst_pieces': bad_pieces[:6]}


FIT_WIDTHS = False
FIT_WIDTHS_SMOOTH = 0.05
FIT_WIDTHS_CLIP = (0.75, 1.35)
FIT_WIDTHS_TOP = 2.55
FIT_WIDTHS_MEDIAN = 3
RIGID_PIECES = False
RIGID_MAX = PROP_PIECE_MAX
RING_ANGLE = 270.0
EVERY_AXIS_Z = 0.5


def _off_arms(em):
    """EVERY vertices on her arms: half their weight on arm / hand joints, or any on a sleeve joint."""
    names = np.array([b.split('/')[-1].lower() for b in em.bones])
    on_arm = np.array([('arm' in nm) or ('hand' in nm) for nm in names])
    armw = (em.weight * on_arm[em.bone]).sum(1)
    return np.clip(np.maximum(armw, sleeve_vertices(em).astype(float)), 0.0, 1.0)


def _cloth_tris(em, subs):
    T = [t for t, m in subs if '999_base' not in m]
    if not T:
        return None
    T = np.vstack(T)
    return T[(T < len(em.pos)).all(1)]


def _level_stats(P, lv, levels):
    """per level: (width, depth, depth centre) of the points within PROP_BAND, nan where fewer than 5."""
    out = np.full((len(levels), 3), np.nan)
    for k, level in enumerate(levels):
        Q = P[np.abs(lv - level) < PROP_BAND]
        if len(Q) >= 5:
            out[k] = (Q[:, 0].max() - Q[:, 0].min(), Q[:, 2].max() - Q[:, 2].min(), 0.5 * (Q[:, 2].max() + Q[:, 2].min()))
    return out


def fit_widths(ems, girl, skel):
    eb, nb = _prop_body(girl)
    nk = [float(skel.pos(b)[1]) for b in NLPP_HEIGHT_BONES]
    S0, S1 = [], []
    for em, pos, nrm, subs in ems:
        T = _cloth_tris(em, subs)
        if T is None:
            continue
        T = _body_cloth_tris(em, T)
        if not len(T):
            continue
        ti, bc = _tri_samples(em.pos, T)
        S0.append(_at(em.pos, T, ti, bc)), S1.append(_at(pos, T, ti, bc))
    if not S0:
        return 0, 0.0
    S0, S1 = np.vstack(S0), np.vstack(S1)
    arm_n = (float(skel.pos(23)[0]), float(skel.pos(23)[1]))
    keep = _arm_free(S0, *EVERY_ARM_JOINT) & _arm_free(S1, *arm_n)
    S0, S1 = S0[keep], S1[keep]
    b0 = eb[_arm_free(eb, *EVERY_ARM_JOINT)]
    b1 = nb[_arm_free(nb, *arm_n)]
    levels = np.arange(0.0, 3.2001, 0.05)
    g0 = _level_stats(S0, _heights(S0[:, 1], EVERY_HEIGHT_KNOTS), levels)
    f0 = _level_stats(b0, _heights(b0[:, 1], EVERY_HEIGHT_KNOTS), levels)
    g1 = _level_stats(S1, _heights(S1[:, 1], nk), levels)
    f1 = _level_stats(b1, _heights(b1[:, 1], nk), levels)
    k = (g0[:, :2] / f0[:, :2]) * f1[:, :2] / g1[:, :2]
    ok = np.isfinite(k).all(1)
    if not ok.any():
        return 0, 0.0
    k = np.where(ok[:, None], np.clip(k, *FIT_WIDTHS_CLIP), 1.0)
    h = FIT_WIDTHS_MEDIAN // 2
    km = k.copy()
    for i in range(len(levels)):
        w = [j for j in range(max(0, i - h), min(len(levels), i + h + 1)) if ok[j]]
        if ok[i] and w:
            km[i] = np.median(k[w], axis=0)
    k = km
    G = np.exp(-0.5 * ((levels[:, None] - levels[None, :]) / FIT_WIDTHS_SMOOTH) ** 2) * ok[None, :]
    ks = (G @ k) / np.maximum(G.sum(1, keepdims=True), 1e-9)
    lo, hi = levels[ok].min(), levels[ok].max()
    ks = np.array([np.interp(levels, levels[(levels >= lo) & (levels <= hi)], ks[(levels >= lo) & (levels <= hi), j])
                   for j in range(2)]).T
    fade = np.clip((FIT_WIDTHS_TOP + 0.15 - levels) / 0.15, 0.0, 1.0)
    ks = 1.0 + (ks - 1.0) * fade[:, None]
    cz = np.where(np.isfinite(f1[:, 2]), f1[:, 2], np.nan)
    cz = np.interp(levels, levels[np.isfinite(cz)], cz[np.isfinite(cz)])
    moved, worst = 0, 0.0
    for em, pos, nrm, subs in ems:
        T = _cloth_tris(em, subs)
        if T is None:
            continue
        v = np.unique(T)
        lv = _heights(pos[v, 1], nk)
        share = 1.0 - _off_arms(em)[v]
        kw = 1.0 + (np.interp(lv, levels, ks[:, 0]) - 1.0) * share
        kd = 1.0 + (np.interp(lv, levels, ks[:, 1]) - 1.0) * share
        c = np.interp(lv, levels, cz)
        pos[v, 0] *= kw
        pos[v, 2] = c + (pos[v, 2] - c) * kd
        n = nrm[v] / np.stack([kw, np.ones_like(kw), kd], 1)
        nrm[v] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        moved += int(((np.abs(kw - 1) > 1e-3) | (np.abs(kd - 1) > 1e-3)).sum())
        worst = max(worst, float(np.abs(np.concatenate([kw, kd]) - 1).max()) if len(v) else 0.0)
    return moved, worst


def rigid_pieces(ems):
    """see RIGID_PIECES: each loose cloth piece (_pieces: a bow, a pompom) takes the similarity (rotation, one scale, shift) closest to its fitted place, so it keeps EVERY's shape."""
    n_moved = n_mirror = 0
    for em, pos, nrm, subs in ems:
        T = _cloth_tris(em, subs)
        if T is None:
            continue
        for idx, size, loose in _pieces(em, T):
            if not loose and not getattr(em, 'chain', False):
                continue
            Q0 = em.pos[idx]
            m0 = Q0.mean(0)
            Q1 = pos[idx]
            m1 = Q1.mean(0)
            A, B = Q0 - m0, Q1 - m1
            U, S, Vt = np.linalg.svd(A.T @ B)
            if np.linalg.det(U @ Vt) < 0:
                U[:, 2], S[2] = -U[:, 2], -S[2]
                n_mirror += S[2] < -1e-3 * S[0]
            R = (U @ Vt).T
            s = 1.0 if getattr(em, 'chain', False) else S.sum() / max(float((A * A).sum()), 1e-12)
            new = m1 + s * (A @ R.T)
            nn = nrm[idx]
            sink = np.maximum(((Q1 - new) * nn).sum(1), 0.0)
            mn = nn.mean(0)
            mn /= max(float(np.linalg.norm(mn)), 1e-9)
            new += float(np.percentile(sink, 90)) * mn
            pos[idx] = new
            n = em.normal[idx] @ R.T
            nrm[idx] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
            n_moved += 1
    return n_moved, n_mirror


def smooth_skirt_refit(em, pos, skel, iters=400):
    tris = np.vstack([t for t, m in em.subs])
    A, grp = welded_adjacency(em.pos, tris)
    on_skirt = np.zeros(len(pos), bool)
    sk = np.array([('skirt' in b.split('/')[-1]) or b.split('/')[-1].endswith(('Leg', 'UpLeg', 'Leg_HLP', 'Knee_HLP'))
                   for b in em.bones])
    for k in range(4):
        on_skirt |= (em.weight[:, k] > 0) & sk[em.bone[:, k]]
    free = on_skirt & (pos[:, 1] < skel.pos(12)[1]) & (pos[:, 1] > pos[:, 1].min() + 10.0)
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    _, lab = connected_components(A)
    lab = lab[grp]
    main = lab == np.bincount(lab).argmax()
    orn = ~main & np.isin(lab, np.unique(lab[free]))
    free &= ~orn
    ng = grp.max() + 1
    cnt = np.bincount(grp, minlength=ng)[:, None]
    g = np.zeros((ng, 3))
    np.add.at(g, grp, pos - em.pos)
    g /= np.maximum(cnt, 1)
    gfree = np.zeros(ng, bool)
    gfree[grp[free]] = True
    gfree[grp[~free]] = False
    for _ in range(iters):
        g[gfree] = (A @ g)[gfree]
    out = pos.copy()
    out[free] = em.pos[free] + g[grp[free]]
    if orn.any():
        mi = np.where(main)[0]
        _, j = cKDTree(em.pos[mi]).query(em.pos[orn])
        dj = out[mi[j]] - em.pos[mi[j]]
        for c in np.unique(lab[orn]):
            k = lab[orn] == c
            idx = np.where(orn)[0][k]
            out[idx] = em.pos[idx] + dj[k].mean(0)
    return out


def drop_gloves(em, subs, log=print):
    """see DROP_GLOVES: cloth triangles whose corners all lie past EVERY's elbow joint (|x| beyond the Forearm joint, T pose, at arm height) are removed."""
    fx = [abs(em.joint[i][0]) for i, b in enumerate(em.bones) if b.split('/')[-1].endswith('Forearm')]
    if not fx:
        return subs
    arm = (np.abs(em.pos[:, 0]) > max(fx)) & (em.pos[:, 1] > em.pos[:, 1].max() - 30.0)
    out = []
    for tris, mat in subs:
        if '999_base' not in mat:
            g = arm[tris].all(1)
            if g.any():
                log('  gloves: %d triangles past the elbow dropped (%s)' % (g.sum(), mat))
            tris = tris[~g]
        out.append((tris, mat))
    return out


def initial_refit(em, skel):
    """translation per group: the EVERY joint -> the NLPP joint of the group's main bone."""
    rf = Refit()
    joints = {p.split('/')[-1]: em.joint[i] for i, p in enumerate(em.bones)}
    for g in FREE_GROUPS:
        j = joints.get(g)
        if j is not None:
            rf.p[g] = (np.eye(3), skel.pos(GROUP_MAIN[g]) - j)
    return rf


def sample_surface(pos, tris, step=0.6):
    """points on the triangles about `step` cm apart, plus the vertices."""
    a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    n = np.maximum(1, np.ceil(area / (step * step))).astype(int)
    rng = np.random.default_rng(0)
    idx = np.repeat(np.arange(len(tris)), n)
    r1, r2 = rng.random(len(idx)), rng.random(len(idx))
    s = np.sqrt(r1)
    pts = (1 - s)[:, None] * a[idx] + (s * (1 - r2))[:, None] * b[idx] + (s * r2)[:, None] * c[idx]
    return np.vstack([pts, pos])


def design(em):
    """the linear map from the free parameters (12 per free group: L row-major, t) to the mapped positions: mapped.ravel() == J @ theta."""
    F = len(FREE_GROUPS)
    N = len(em.pos)
    J = np.zeros((N, 3, 12 * F))
    for k in range(4):
        w = em.weight[:, k]
        gk = em.group[em.bone[:, k]]
        for gi_all in np.unique(gk[w > 0]):
            g = GROUPS[gi_all]
            sel = (gk == gi_all) & (w > 0)
            mirror = g.startswith('Right')
            fi = FREE_GROUPS.index('Left' + g[5:] if mirror else g)
            x = em.pos[sel] @ M.T if mirror else em.pos[sel]
            ws = w[sel]
            for r in range(3):
                s = -1.0 if (mirror and r == 0) else 1.0
                for c in range(3):
                    J[sel, r, 12 * fi + 3 * r + c] += s * ws * x[:, c]
                J[sel, r, 12 * fi + 9 + r] += s * ws
    return J.reshape(N * 3, 12 * F)


def theta_of(rf):
    return np.concatenate([np.hstack([rf.p[g][0].ravel(), rf.p[g][1]]) for g in FREE_GROUPS])


def refit_of(theta):
    rf = Refit()
    for i, g in enumerate(FREE_GROUPS):
        b = theta[12 * i:12 * i + 12]
        rf.p[g] = (b[:9].reshape(3, 3).copy(), b[9:].copy())
    return rf


def pair_data(wrapper, rec):
    """(EveryMesh list, KD tree of NLPP surface samples, NlppPart) for a part both games have."""
    from scipy.spatial import cKDTree
    ev = load_every(wrapper)
    p, ents = read_part_cached(rec)
    part = NlppPart(ents)
    pts = np.vstack([sample_surface(pos, tris) for pos, tris, uv, ids, w, mat in part.triangles()])
    return [EveryMesh(me) for me in ev['meshes']], cKDTree(pts), part


def record_names():
    recs = {}
    for line in open(INDEX_TSV, encoding='utf-8'):
        f = line.rstrip('\n').split('\t')
        if len(f) > 7 and f[0].isdigit():
            folder = f[7].split('\\')[1] if '\\' in f[7] else ''
            recs.setdefault(int(f[0]), folder[6:] if folder[:5].isdigit() else folder)
    return recs


def shared_pairs(girl, cats):
    """cached EVERY dumps (v<girl>_CC_NNN) whose name is also an NLPP record."""
    by_name = {}
    for rec, name in record_names().items():
        by_name.setdefault(name, rec)
    out = []
    for fn in sorted(os.listdir(CACHE)):
        m = re.match(r'v(%s)_(\d\d)_(\d+)_prefab\.pkl$' % girl, fn)
        if m and m.group(2) in cats:
            code = '%s_%s_%s' % m.groups()
            if code in by_name:
                out.append((fn[:-4], by_name[code]))
    return out


def evaluate(rf, data):
    """distances (cm) from the mapped EVERY vertices to the NLPP surface, per pair."""
    return [np.concatenate([tree.query(rf.apply(em))[0] for em in ems]) for ems, tree, part in data]


def calibrate(girl, cats=('02', '01', '03'), holdout=4, iters=12, lam=300.0, log=print):
    pairs = shared_pairs(girl, cats)
    if not pairs:
        raise SystemExit('no cached EVERY dumps for v%s_{%s}; run dump first' % (girl, ','.join(cats)))
    test = pairs[::holdout] if holdout else []
    train = [p for p in pairs if p not in test]
    log('pairs: %d train, %d held out' % (len(train), len(test)))
    dtrain = [pair_data(w, r) for w, r in train]
    dtest = [pair_data(w, r) for w, r in test]
    skel = dtrain[0][2].skel
    rf = initial_refit(dtrain[0][0][0], skel)
    Js = [[design(em) for em in ems] for ems, tree, part in dtrain]

    def stats(rf_, data):
        if not data:
            return '-'
        d = np.concatenate(evaluate(rf_, data))
        return 'median %.2f cm, 90%% %.2f cm' % (np.median(d), np.percentile(d, 90))
    log('initial (joint offsets): train %s; held out %s' % (stats(rf, dtrain), stats(rf, dtest)))
    theta = theta_of(rf)
    F = len(FREE_GROUPS)
    E = np.vstack([np.eye(12)] * F)
    for stage in (1, 2):
        prior = theta.copy()
        for it in range(iters):
            tau = max(1.5, 8.0 * (0.75 ** it))
            rows, rhs = [], []
            for (ems, tree, part), jl in zip(dtrain, Js):
                for em, J in zip(ems, jl):
                    cur = (J @ theta).reshape(-1, 3)
                    d, i = tree.query(cur)
                    keep = np.repeat(d < tau, 3)
                    rows.append(J[keep])
                    rhs.append(tree.data[i].ravel()[keep])
            A = np.vstack(rows)
            b = np.concatenate(rhs)
            if stage == 1:
                delta = np.linalg.lstsq(A @ E, b - A @ theta, rcond=None)[0]
                theta = theta + E @ delta
            else:
                reg = lam * np.eye(len(theta))
                theta = np.linalg.solve(A.T @ A + reg, A.T @ b + reg @ prior)
        log('stage %d: train %s; held out %s' % (stage, stats(refit_of(theta), dtrain), stats(refit_of(theta), dtest)))
    rf = refit_of(theta)
    per = []
    for (w, r), d in zip(train + test, evaluate(rf, dtrain + dtest)):
        per.append((w, r, float(np.median(d)), float(np.percentile(d, 90)), (w, r) in test))
    return rf, per


def _rx(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


VIEWS = {'front': np.eye(3), 'back': np.diag([-1.0, 1.0, -1.0]),
         'side': np.array([[0.0, 0, -1], [0, 1, 0], [1, 0, 0]]),
         'front_low': _rx(-30.0),
         'front_high': _rx(35.0)}


def raster(tris_list, view, size=(360, 640), box=None, light=(0.3, 0.4, 1.0), cull=True):
    """tris_list: [(pos (N,3), tris (K,3), uv (N,2), texture PIL or None, normals or None)]."""
    from PIL import Image
    Wd, Ht = size
    Rv = VIEWS[view]
    allp = np.vstack([t[0] for t in tris_list])
    lo, hi = (allp.min(0), allp.max(0)) if box is None else box
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) @ Rv.T
    lo, hi = corners.min(0), corners.max(0)
    proj = lambda p: (p[:, 0], p[:, 1], p[:, 2])
    cx = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2])
    span = max(hi[1] - lo[1], 1.0) * 1.05
    scale = Ht / span
    img = np.full((Ht, Wd, 3), 96, np.uint8)
    zb = np.full((Ht, Wd), -1e9)
    L = np.array(light, float)
    L /= np.linalg.norm(L)
    for pos, tris, uv, tex, nrm in tris_list:
        pos = pos @ Rv.T
        nrm = nrm @ Rv.T if nrm is not None else None
        if cull and len(tris):
            fn = np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]])
            tris = tris[fn[:, 2] > 0]
        X, Y, Z = proj(pos)
        sx = (X - cx[0]) * scale + Wd / 2
        sy = (cx[1] - Y) * scale + Ht / 2
        T = np.asarray(tex.convert('RGB'), float) if tex is not None else None
        for t in tris:
            a, b, c = t
            xs = np.array([sx[a], sx[b], sx[c]])
            ys = np.array([sy[a], sy[b], sy[c]])
            x0, x1 = int(max(0, np.floor(xs.min()))), int(min(Wd - 1, np.ceil(xs.max())))
            y0, y1 = int(max(0, np.floor(ys.min()))), int(min(Ht - 1, np.ceil(ys.max())))
            if x1 < x0 or y1 < y0:
                continue
            det = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(det) < 1e-9:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / det
            l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / det
            l2 = 1 - l0 - l1
            inside = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
            if not inside.any():
                continue
            z = l0 * Z[a] + l1 * Z[b] + l2 * Z[c]
            sub = zb[y0:y1 + 1, x0:x1 + 1]
            upd = inside & (z > sub)
            if not upd.any():
                continue
            sub[upd] = z[upd]
            if T is not None:
                u = l0 * uv[a, 0] + l1 * uv[b, 0] + l2 * uv[c, 0]
                v = l0 * uv[a, 1] + l1 * uv[b, 1] + l2 * uv[c, 1]
                th, tw = T.shape[:2]
                px = np.clip((u % 1.0) * tw, 0, tw - 1).astype(int)
                py = np.clip((1.0 - (v % 1.0)) * th, 0, th - 1).astype(int)
                col = T[py, px]
            else:
                col = np.full(gx.shape + (3,), 200.0)
            n = (nrm[a] + nrm[b] + nrm[c]) if nrm is not None else np.cross(pos[b] - pos[a], pos[c] - pos[a])
            nx, ny, nz = proj(n[None, :])
            nn = np.array([nx[0], ny[0], nz[0]])
            nn /= max(np.linalg.norm(nn), 1e-9)
            col = col * (0.55 + 0.45 * abs(float(nn @ L)))
            img[y0:y1 + 1, x0:x1 + 1][upd] = np.clip(col[upd], 0, 255).astype(np.uint8)
    return Image.fromarray(img)


def skin_positions(pos, ids, w, skel, pose):
    """linear blend skinning of bind-pose positions with NLPP bone ids/weights."""
    R, T = pose
    out = np.zeros_like(pos)
    for k in range(4):
        for bid in np.unique(ids[:, k]):
            sel = (ids[:, k] == bid) & (w[:, k] > 0)
            if not sel.any():
                continue
            i = skel.index[bid]
            Rr, Tr = skel.R[i], skel.T[i]
            local = (pos[sel] - Tr) @ Rr
            out[sel] += w[sel, k, None] * (local @ R[i].T + T[i])
    return out


def mot_pose(skel, mot_path, frame):
    import mot as motmod
    from every_mot import euler_mat
    m = motmod.parse(open(mot_path, 'rb').read())
    local = {}
    for ti, tr in enumerate(m.tracks):
        if tr.bone not in skel.index:
            continue
        b = skel.bones[skel.index[tr.bone]]
        t = list(b[2])
        r = list(b[3])
        for ch in tr.channels:
            v = m.sample(ti, ch, frame)
            if ch >= 6:
                t[8 - ch] = v
            elif ch >= 3:
                r[5 - ch] = v
        local[tr.bone] = (euler_mat(*r), np.array(t, float))
    return skel.pose(local)


def load_calib(girl):
    """the girl's calibrated map: SmoothRefit when SMOOTH_MAP (convert --smooth-map), else Refit."""
    if not os.path.exists(CALIB):
        raise SystemExit('no calibration (%s); run calibrate first' % CALIB)
    data = json.load(open(CALIB, encoding='utf-8'))
    if girl not in data:
        raise SystemExit('no calibration for girl %r in %s' % (girl, CALIB))
    if SMOOTH_MAP:
        if 'smooth' not in data[girl]:
            raise SystemExit('no smooth calibration for girl %r; run calibrate %s --smooth' % (girl, girl))
        return SmoothRefit(data[girl]['smooth']['theta'], data[girl]['smooth']['sigma'])
    return Refit(data[girl]['groups'])


SMOOTH_MAP = False
SMOOTH_SIGMA = 6.0
SMOOTH_AGREE_GRID = 2.0
SMOOTH_SEGMENTS = {'Hips': ('Hips', 'Spine'), 'Spine': ('Spine', 'Spine1'), 'Spine1': ('Spine1', 'Neck'),
                   'Neck': ('Neck', 'Head'), 'Head': ('Head', (0, 12, 0)),
                   'LeftShoulder': ('LeftShoulder', 'LeftArm'), 'LeftArm': ('LeftArm', 'LeftForearm'),
                   'LeftForearm': ('LeftForearm', 'LeftHand'), 'LeftHand': ('LeftHand', (9, 0, 0)),
                   'LeftUpLeg': ('LeftUpLeg', 'LeftLeg'), 'LeftLeg': ('LeftLeg', 'LeftFoot'),
                   'LeftFoot': ('LeftFoot', (0, -5, 10)), 'LeftBreast': ('LeftBreast', (0, 0, 0))}
SMOOTH_JOINT_SOURCES = ('vr_base', 'vr_02_417_prefab', 'vr_01_231_prefab')
_smooth_segs = None
_every_joints = None


def every_joints():
    """EVERY's bind-pose joint positions by joint name (NLPP space, cm), from SMOOTH_JOINT_SOURCES."""
    global _every_joints
    if _every_joints is None:
        J = {}
        for w in SMOOTH_JOINT_SOURCES:
            for me in load_every(w)['meshes']:
                em = EveryMesh(me)
                for i, b in enumerate(em.bones):
                    J.setdefault(b.split('/')[-1], em.joint[i])
        _every_joints = J
    return _every_joints


def smooth_segments():
    """per GROUPS entry its bone segment (a, b) on EVERY's skeleton, Right* mirrored."""
    global _smooth_segs
    if _smooth_segs is None:
        J = every_joints()
        segs = []
        for g in GROUPS:
            right = g.startswith('Right')
            m = np.array([-1.0, 1.0, 1.0]) if right else np.ones(3)
            a, b = SMOOTH_SEGMENTS['Left' + g[5:] if right else g]
            pa = np.asarray(J[a], float) * m
            pb = pa + np.array(b, float) * m if isinstance(b, tuple) else np.asarray(J[b], float) * m
            segs.append((pa, pb))
        _smooth_segs = segs
    return _smooth_segs


def smooth_weights(P, sigma):
    """(n, len(GROUPS)) weights of points P: Gaussian in the distance from each group's bone segment, relative to the nearest segment, normalized."""
    D = np.zeros((len(P), len(GROUPS)))
    for k, (a, b) in enumerate(smooth_segments()):
        ab = b - a
        t = np.clip(((P - a) @ ab) / max(float(ab @ ab), 1e-9), 0, 1)
        D[:, k] = np.linalg.norm(P - (a + t[:, None] * ab), axis=1)
    W = np.exp(-(D ** 2 - D.min(1, keepdims=True) ** 2) / (2 * sigma * sigma))
    return W / W.sum(1, keepdims=True)


def smooth_design(P, W):
    """design() for points blended by W instead of skin weights."""
    F = len(FREE_GROUPS)
    J = np.zeros((len(P), 3, 12 * F))
    for gi, g in enumerate(GROUPS):
        sel = W[:, gi] > 1e-6
        if not sel.any():
            continue
        mirror = g.startswith('Right')
        fi = FREE_GROUPS.index('Left' + g[5:] if mirror else g)
        x = P[sel] @ M.T if mirror else P[sel]
        ws = W[sel, gi]
        for r in range(3):
            sg = -1.0 if (mirror and r == 0) else 1.0
            for c in range(3):
                J[sel, r, 12 * fi + 3 * r + c] += sg * ws * x[:, c]
            J[sel, r, 12 * fi + 9 + r] += sg * ws
    return J.reshape(len(P) * 3, 12 * F)


class SmoothRefit:
    """the group maps of a Refit blended by smooth_weights (one smooth function of position)."""

    def __init__(self, theta, sigma):
        self.rf = refit_of(np.asarray(theta, float))
        self.sigma = float(sigma)
        self.As = [self.rf.affine(g) for g in GROUPS]

    def affine(self, g):
        return self.rf.affine(g)

    def map(self, P):
        W = smooth_weights(P, self.sigma)
        out = np.zeros_like(P)
        for gi, (L, t) in enumerate(self.As):
            m = W[:, gi] > 1e-9
            out[m] += W[m, gi, None] * (P[m] @ L.T + t)
        return out

    def apply(self, em, normals=False, eps=0.25):
        out = self.map(em.pos)
        if not normals:
            return out
        J = np.zeros((len(em.pos), 3, 3))
        for a in range(3):
            e = np.zeros(3)
            e[a] = eps
            J[:, :, a] = (self.map(em.pos + e) - self.map(em.pos - e)) / (2 * eps)
        n = np.einsum('nij,nj->ni', np.linalg.inv(J).transpose(0, 2, 1), em.normal)
        return out, n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def calibrate_smooth(girl, sigma=SMOOTH_SIGMA, agree=0.0, cats=('02', '01', '03'), iters=12, lam=300.0, grid=1.0,
                     log=print):
    """SmoothRefit parameters fitted as calibrate fits Refit's (closest NLPP surface points of the parts both games have, one shared change, then per group regularized towards it), from the skin-weight calibration."""
    data = []
    for w, r in shared_pairs(girl, cats):
        ems, tree, part = pair_data(w, r)
        P = np.vstack([em.pos for em in ems])
        _, k = np.unique(np.floor(P / grid).astype(np.int64), axis=0, return_index=True)
        P = P[np.sort(k)]
        data.append((smooth_design(P, smooth_weights(P, sigma)), tree))
    theta = theta_of(Refit(json.load(open(CALIB, encoding='utf-8'))[girl]['groups']))
    E = np.vstack([np.eye(12)] * len(FREE_GROUPS))
    S = np.vstack([np.vstack([em.pos for em in pair_data(w, r)[0]]) for w, r in shared_pairs(girl, cats)])
    _, k = np.unique(np.floor(S / SMOOTH_AGREE_GRID).astype(np.int64), axis=0, return_index=True)
    S = S[np.sort(k)]
    WS = smooth_weights(S, sigma)
    DW = smooth_design(S, WS)
    AG = np.zeros((len(theta), len(theta)))
    for gi in range(len(GROUPS)):
        on = np.zeros_like(WS)
        on[:, gi] = 1.0
        R = (smooth_design(S, on) - DW) * np.repeat(np.sqrt(WS[:, gi]), 3)[:, None]
        AG += R.T @ R
    AG *= agree / len(S)
    for stage in (1, 2):
        prior = theta.copy()
        for it in range(iters):
            tau = max(1.5, 8.0 * (0.75 ** it))
            rows, rhs = [], []
            for J, tree in data:
                d, i = tree.query((J @ theta).reshape(-1, 3))
                keep = np.repeat(d < tau, 3)
                rows.append(J[keep])
                rhs.append(tree.data[i].ravel()[keep])
            A, b = np.vstack(rows), np.concatenate(rhs)
            if stage == 1:
                theta = theta + E @ np.linalg.lstsq(A @ E, b - A @ theta, rcond=None)[0]
            else:
                reg = lam * np.eye(len(theta))
                theta = np.linalg.solve(A.T @ A + reg + AG * len(b), A.T @ b + reg @ prior)
        d = np.concatenate([tree.query((J @ theta).reshape(-1, 3))[0] for J, tree in data])
        log('smooth stage %d: median %.2f cm, 90%% %.2f cm' % (stage, np.median(d), np.percentile(d, 90)))
    return theta


def bone_weights(em, pos, skel, skirt=False, joints=None):
    """EVERY weights -> NLPP (ids (N,4), weights (N,4)): mapped through JOINTS, EVERY's 'Spine' split between NLPP 19 and 20 by height, skirt joints to the nearest NLPP skirt bone (skirt=True) or to the hips."""
    y19, y20 = skel.pos(19)[1], skel.pos(20)[1]
    chain = [b for top, rest in SKIRT_CHAINS.items() for b in (top,) + rest if b in skel.index]
    chain_pos = np.array([skel.pos(b) for b in chain]) if chain else None
    ids = np.zeros((len(pos), 4), int)
    ws = np.zeros((len(pos), 4))
    for v in range(len(pos)):
        acc = {}
        for k in range(4):
            w = em.weight[v, k]
            if w <= 0:
                continue
            wmap = [(joints[em.bone[v, k]], 1.0)] if joints and em.bone[v, k] in joints else em.wmap[em.bone[v, k]]
            for tgt, share in wmap:
                if tgt == 'SPINE':
                    f = min(1.0, max(0.0, (pos[v, 1] - y19) / (y20 - y19)))
                    parts_ = [(19, 1 - f), (20, f)]
                elif tgt == 'SKIRT':
                    if skirt and chain_pos is not None:
                        parts_ = [(chain[int(np.argmin(np.linalg.norm(chain_pos - pos[v], axis=1)))], 1.0)]
                    else:
                        parts_ = [(12, 1.0)]
                else:
                    parts_ = [(tgt, 1.0)]
                for b, s in parts_:
                    if s > 0:
                        acc[b] = acc.get(b, 0.0) + w * share * s
        top = sorted(acc.items(), key=lambda kv: -kv[1])[:4]
        tot = sum(x for b, x in top) or 1.0
        for k, (b, x) in enumerate(top):
            ids[v, k] = b
            ws[v, k] = x / tot
    return ids, ws


BODY_PARTS = ('%s_01_002', '%s_hand')
SLEEVE_PAST_WRIST = 3.0
FIT_MARGIN = 0.5
ARM_ONLY_SLEEVES = False
KEEP_GLOVES = False
DROP_GLOVES = False
FIT_GLOVES = False
SMOOTH_SKIRT_REFIT = False
FIT_LENGTHS = False
ARM_SKIN_WEIGHTS = False
EVERY_LEG_JOINTS = (87.3, 47.3, 6.6)
NLPP_LEG_BONES = (13, 14, 15)
FIT_LENGTHS_BAND = 10.0
FIT_LENGTHS_SECTORS = 8
FREE_CLOTH = False
FREE_SIGMA = 3.0
FREE_FADE = 0.25
KIMONO_SLEEVES = False
SEAM_WEIGHTS = False
SEAM_WELD = 0.01
KIMONO_CHAINS = {'L': ((127, 24, 25, 128), (129, 26, 27, 130), (131, 29, 30, 132), (133, 134, 135, 136)),
                 'R': ((264, 36, 37, 265), (266, 38, 39, 267), (268, 41, 42, 269), (270, 271, 272, 273))}
SLEEVE_JOINT_LEVEL = {'00': 0, '01': 1, '02': 2, 'nouse': 3}


def sleeve_joint_map(em):
    """EVERY sleeve joint index -> NLPP kimono chain bone: per side the chains in |x| order of their first joint, the joints by level (_00 at the arm .. _nouse at the end)."""
    out = {}
    for side in 'LR':
        chains = {}
        for i, b in enumerate(em.bones):
            n = b.split('/')[-1]
            if n.startswith('sode_%s_sod_' % side):
                c, lv = n[len('sode_%s_sod_' % side):].split('_', 1)
                if lv in SLEEVE_JOINT_LEVEL:
                    chains.setdefault(c, {})[SLEEVE_JOINT_LEVEL[lv]] = i
        roots = sorted(chains, key=lambda c: abs(em.joint[chains[c][min(chains[c])]][0]))
        for c, nlpp in zip(roots, KIMONO_CHAINS[side]):
            for lv, i in chains[c].items():
                out[i] = nlpp[lv]
    return out


def sleeve_vertices(em):
    """the vertices with any weight on an EVERY sleeve joint."""
    sj = np.zeros(len(em.bones), bool)
    sj[list(sleeve_joint_map(em))] = True
    return ((em.weight > 0) & sj[em.bone]).any(1)


def kimono_sleeve_weights(ems, is_skin, skel):
    """see KIMONO_SLEEVES: the sleeve cloth's NLPP weights from EVERY's own, sleeve joints on the kimono chain, the other joints mapped as bone_weights maps them."""
    n = 0
    for em, pos, nrm, subs in ems:
        cv = np.unique(np.concatenate([t.ravel() for t, m in subs if not is_skin(m)] or [np.zeros(0, int)]))
        jm = sleeve_joint_map(em)
        if not jm or not len(cv):
            continue
        sel = cv[sleeve_vertices(em)[cv]]
        ids, ws = em.nlpp_weights
        si, sw = bone_weights(em, pos, skel, joints=jm)
        ids[sel], ws[sel] = si[sel], sw[sel]
        n += len(sel)
    return n


def weld_seam_weights(ems, is_skin):
    """cloth vertices on the same place in EVERY (the seams where EVERY sews its meshes together: a furisode's sleeve to the body's armhole) take one set of NLPP weights, their mean."""
    from scipy.spatial import cKDTree
    P, own = [], []
    for j, (em, pos, nrm, subs) in enumerate(ems):
        if not hasattr(em, 'nlpp_weights'):
            continue
        cv = np.unique(np.concatenate([t.ravel() for t, m in subs if not is_skin(m)] or [np.zeros(0, int)]))
        cv = cv[cv < len(em.pos)]
        P.append(em.pos[cv]), own.append((j, cv))
    if not P:
        return 0
    P = np.vstack(P)
    where = [(j, v) for j, cv in own for v in cv]
    pairs = cKDTree(P).query_pairs(SEAM_WELD, output_type='ndarray')
    if not len(pairs):
        return 0
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    A = sp.coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), (len(P), len(P)))
    _, comp = connected_components(A, directed=False)
    n = 0
    for c in np.unique(comp[np.unique(pairs.ravel())]):
        mem = np.nonzero(comp == c)[0]
        acc = {}
        for k in mem:
            j, v = where[k]
            ids, ws = ems[j][0].nlpp_weights
            for b, w in zip(ids[v], ws[v]):
                if w > 0:
                    acc[int(b)] = acc.get(int(b), 0.0) + float(w) / len(mem)
        top = sorted(acc.items(), key=lambda x: -x[1])[:4]
        tot = sum(w for b, w in top) or 1.0
        for k in mem:
            j, v = where[k]
            ids, ws = ems[j][0].nlpp_weights
            ids[v], ws[v] = 0, 0.0
            for q, (b, w) in enumerate(top):
                ids[v, q], ws[v, q] = b, w / tot
            n += 1
    return n


ALPHA_TEST_MATERIAL = (476, 0)


def alpha_test_stat(stat):
    """a cloth material's STAT with NLPP's alpha test."""
    parts, _ = nlpp_parts()
    ref = parts.parse_smat([d for t, n, d in read_part_cached(ALPHA_TEST_MATERIAL[0])[1] if t == 'SMAT'][0])
    r = bytes(ref[ALPHA_TEST_MATERIAL[1]].chunk('STAT'))
    out = bytearray(stat)
    out[0] |= r[0] & 1
    out[4:8] = r[4:8]
    return bytes(out)


def record_by_name(name):
    for rec, n in sorted(record_names().items()):
        if n == name:
            return rec
    raise SystemExit('no record named %s' % name)


def record_arg(s):
    """a record given on the command line: its number or its name (e.g. 1519 or r_face)."""
    return int(s) if s.isdigit() else record_by_name(s)


NO_SKIRT_OVER_HIPS = 4.3
UNDER_SKIN_OVER_HIPS = 24.3
CHAIN_CLOTH_OVER_PIVOT = 7.3
_marks = {}


def girl_marks(girl):
    if girl not in _marks:
        part = NlppPart(read_part_cached(record_by_name(BODY_PARTS[0] % girl))[1])
        sk = part.skel
        tops = [float(sk.pos(b)[1]) for b in SKIRT_CHAINS]
        if max(tops) - min(tops) > 1e-3:
            raise ValueError('girl %s: skirt chain tops at %s' % (girl, tops))
        comb = [len(m.chunk('COMB')) for m in part.mats]
        crotch = min(float(pos[:, 1].min()) for pos, tris, uv, ids, w, mat in part.triangles() if comb[mat] == 24)
        _marks[girl] = {'hips': round(float(sk.pos(12)[1]), 1), 'pivot': round(tops[0], 1),
                        'crotch': round(crotch, 1), 'wrist': round(float(sk.pos(31)[0]), 1)}
    return _marks[girl]


def part_surfaces(rec, cloth=None):
    """[(pos, tris, normals, bone ids, weights)] of an NLPP part's meshes in bind pose."""
    p, ents = read_part_cached(rec)
    part = NlppPart(ents)
    comb = [len(m.chunk('COMB')) for m in part.mats]
    out = []
    for k, (pos, tris, uv, ids, w, mat) in enumerate(part.triangles()):
        if cloth is not None and (comb[mat] == 24) != cloth:
            continue
        out.append((pos, tris, part.meshes[k].verts['nrm'].astype(float), ids, w))
    return out


BODY_SEGMENTS = ((12, 19), (19, 20), (20, 21), (21, 32), (32, 33), (21, 22), (22, 23), (23, 28), (28, 31),
                 (12, 13), (13, 14), (14, 15))


def outward(pos, skel):
    """unit direction away from the nearest body bone segment, per point (bind pose)."""
    segs = [(skel.pos(a), skel.pos(b)) for a, b in BODY_SEGMENTS]
    segs += [(a * [-1, 1, 1], b * [-1, 1, 1]) for a, b in segs]
    best_d = np.full(len(pos), np.inf)
    out = np.zeros_like(pos)
    for a, b in segs:
        ab = b - a
        t = np.clip(((pos - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
        r = pos - (a + t[:, None] * ab)
        d = np.linalg.norm(r, axis=1)
        sel = d < best_d
        best_d[sel] = d[sel]
        out[sel] = r[sel] / np.maximum(d[sel, None], 1e-9)
    return out


SPINE = (12, 19, 20, 21, 32)


def around_spine(pos, skel):
    """unit horizontal direction away from her spine (the line through the SPINE joints; below the hip joint the vertical through it) at each point's height (bind pose)."""
    sp = np.array([skel.pos(b) for b in SPINE])
    d = np.stack([pos[:, 0] - np.interp(pos[:, 1], sp[:, 1], sp[:, 0]), np.zeros(len(pos)),
                  pos[:, 2] - np.interp(pos[:, 1], sp[:, 1], sp[:, 2])], 1)
    return d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)


LEG_AXES = ((13, 14, 15), (16, 17, 18))


def away_from_segments(pos, segs):
    """unit direction from the nearest of the segments [(a, b)] to each point."""
    best_d = np.full(len(pos), np.inf)
    out = np.zeros_like(pos)
    for a, b in segs:
        ab = b - a
        t = np.clip(((pos - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
        r = pos - (a + t[:, None] * ab)
        d = np.linalg.norm(r, axis=1)
        sel = d < best_d
        best_d[sel] = d[sel]
        out[sel] = r[sel] / np.maximum(d[sel, None], 1e-9)
    return out


def body_around(skel):
    """around_body for skel as a direction function, with .limb (her arms, as around_body tells them)."""
    def f(p):
        return around_body(p, skel)
    f.limb = lambda p: np.abs(p[:, 0]) > abs(skel.pos(23)[0])
    return f


def around_body(pos, skel):
    """around_spine on her torso."""
    d = around_spine(pos, skel)
    xs = abs(skel.pos(23)[0])
    arm = np.abs(pos[:, 0]) > xs
    if arm.any():
        segs = [(skel.pos(a), skel.pos(b)) for a, b in ((23, 28), (28, 31))]
        segs += [(a * [-1, 1, 1], b * [-1, 1, 1]) for a, b in segs]
        d[arm] = away_from_segments(pos[arm], segs)
    return d


def around_legs(pos, skel):
    """unit direction away from the nearer of her two leg axes (hip, knee and ankle joints; above the hip joint the vertical through it) at each point (bind pose)."""
    best = np.full(len(pos), np.inf)
    out = np.zeros_like(pos)
    for chain in LEG_AXES:
        j = [skel.pos(b) for b in chain]
        for a, b in zip([j[0] + [0.0, 100.0, 0.0]] + j[:-1], j):
            ab = b - a
            t = np.clip(((pos - a) @ ab) / (ab @ ab), 0.0, 1.0)
            d = pos - (a + t[:, None] * ab)
            n = np.linalg.norm(d, axis=1)
            near = n < best
            best[near], out[near] = n[near], d[near]
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def drop_linings(surfs, skel):
    """removes inner-lining triangles (normals facing the bone they wrap, e.g. the inside of a bikini cup): they are not the body's outer surface."""
    out = []
    for pos, tris, nrm, ids, w in surfs:
        inward = np.einsum('nd,nd->n', nrm, outward(pos, skel)) < -0.2
        out.append((pos, tris[~inward[tris].all(1)], nrm, ids, w))
    return out


def body_surfaces(girl, cloth=None, linings=False):
    """the girl's body (bind pose): her swimsuit (without the cup linings) and hands."""
    out = []
    for nm in BODY_PARTS:
        rec = record_by_name(nm % girl)
        s = part_surfaces(rec, None if nm.endswith('hand') else cloth)
        if not (linings or nm.endswith('hand')):
            s = drop_linings(s, NlppPart(read_part_cached(rec)[1]).skel)
        out += s
    return out


LEG_PACK = '%s_04_000_00'


def pack_models(ents):
    """every model of a pack -> [(pos, tris, normals, bone ids, weights, material)] in bind pose."""
    parts, _ = nlpp_parts()
    by_name = {n: d for t, n, d in ents}
    tag = {n: t for t, n, d in ents}
    names = [n for t, n, d in ents]
    out = []
    for t, n, d in ents:
        if t != 'MDL ':
            continue
        stem = n[:-4]
        smes, bone = by_name.get(stem + '.smes'), by_name.get(stem + '.bone')
        if smes is None or bone is None:
            continue
        skel = Skel(bone)
        meshes, table = parts.parse_smes(smes)
        for m in meshes:
            v = m.verts
            ids = np.zeros((len(v), 4), int)
            tris = []
            for g in m.groups:
                used = np.unique(g.idx)
                pal = np.array([table[b] for b in g.boni])
                ids[used] = pal[np.minimum(v['idx'][used], len(pal) - 1)]
                tris.append(g.idx.reshape(-1, 3))
            out.append((v['pos'].astype(float), np.concatenate(tris).astype(int), v['nrm'].astype(float),
                        ids, v['w'].astype(float), m.material))
    return out


def leg_surfaces(girl):
    """[(pos, tris, normals, bone ids, weights)] of all bands of the girl's bare legs."""
    ents = read_part_cached(record_by_name(LEG_PACK % girl))[1]
    return [(p, t, n, i, w) for p, t, n, i, w, m in pack_models(ents)]


def surface_samples(surfs, step=0.6, weights=True):
    """points about `step` cm apart on the triangles (plus the vertices), with interpolated unit normals and (weights=True) dense skin weights -> (pts, nrm, W (n, nb), bone ids)."""
    bones = sorted({int(b) for pos, tris, nrm, ids, w in surfs for b in ids[w > 0]}) if weights else []
    col = {b: k for k, b in enumerate(bones)}
    rng = np.random.default_rng(1)
    P, N, D = [], [], []
    for pos, tris, nrm, ids, w in surfs:
        if weights:
            dv = np.zeros((len(pos), len(bones)))
            for k in range(4):
                for v in np.nonzero(w[:, k] > 0)[0]:
                    dv[v, col[int(ids[v, k])]] += w[v, k]
        a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        n = np.maximum(1, np.ceil(area / (step * step))).astype(int)
        ti = np.repeat(np.arange(len(tris)), n)
        r1, r2 = rng.random(len(ti)), rng.random(len(ti))
        s = np.sqrt(r1)
        l = np.stack([1 - s, s * (1 - r2), s * r2], 1)
        corner = tris[ti]
        used = np.unique(tris.ravel())
        P += [np.einsum('nk,nkd->nd', l, pos[corner]), pos[used]]
        N += [np.einsum('nk,nkd->nd', l, nrm[corner]), nrm[used]]
        if weights:
            D += [np.einsum('nk,nkb->nb', l, dv[corner]), dv[used]]
    pts = np.vstack(P)
    nrm = np.vstack(N)
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    return pts, nrm, (np.vstack(D) if weights else None), bones


def welded_adjacency(pos, tris, eps=1e-3):
    """sparse vertex adjacency over triangle edges, with UV-seam duplicates (same position) welded together."""
    import scipy.sparse as sp
    key = np.round(pos / eps).astype(np.int64)
    _, grp = np.unique(key, axis=0, return_inverse=True)
    grp = grp.ravel()
    e = np.vstack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    g = grp[e]
    ng = grp.max() + 1
    A = sp.coo_matrix((np.ones(2 * len(g)), (np.r_[g[:, 0], g[:, 1]], np.r_[g[:, 1], g[:, 0]])), (ng, ng)).tocsr()
    A.data[:] = 1.0
    deg = np.asarray(A.sum(1)).ravel()
    A = sp.diags(1.0 / np.maximum(deg, 1)) @ A
    return A, grp


def smooth_per_vertex(values, A, grp, iters=2, alpha=0.5):
    """Laplacian smoothing of per-vertex rows over the welded mesh (seam copies stay equal)."""
    ng = grp.max() + 1
    cnt = np.bincount(grp, minlength=ng)[:, None]
    g = np.zeros((ng, values.shape[1]))
    np.add.at(g, grp, values)
    g /= np.maximum(cnt, 1)
    for _ in range(iters):
        g = (1 - alpha) * g + alpha * (A @ g)
    return g[grp]


def transfer_weights(pos, nrm, tris, src, k=16, min_dot=0.3):
    """skin weights from the nearest point of an NLPP surface whose normal faces the same way (so a sleeve does not pick the torso under it), smoothed over the mesh -> (ids, ws)."""
    from scipy.spatial import cKDTree
    pts, snrm, D, bones = src
    d, i = cKDTree(pts).query(pos, k)
    ok = np.einsum('nkd,nd->nk', snrm[i], nrm) > min_dot
    first = np.where(ok.any(1), ok.argmax(1), 0)
    W = D[i[np.arange(len(pos)), first]]
    A, grp = welded_adjacency(pos, tris)
    W = smooth_per_vertex(W, A, grp)
    order = np.argsort(-W, axis=1)[:, :4]
    top = np.take_along_axis(W, order, 1)
    top[top < 0.01] = 0
    ws = top / np.maximum(top.sum(1, keepdims=True), 1e-9)
    return np.array(bones)[order], ws


def shorten_sleeves(pos, skel, cloth):
    """sleeves ending past the wrist (EVERY's arms are longer, its sweaters cover the palms) are compressed along the arm between the elbow and the cuff, so the cuff ends SLEEVE_PAST_WRIST past NLPP's wrist and the hands stay outside."""
    out = pos.copy()
    xe, xw = skel.pos(28)[0], skel.pos(31)[0]
    target = xw + SLEEVE_PAST_WRIST
    ax = np.abs(pos[cloth, 0])
    end = ax.max() if len(ax) else 0
    if end <= target:
        return out, 1.0
    k = (target - xe) / (end - xe)
    sel = np.zeros(len(pos), bool)
    sel[cloth] = True
    sel &= np.abs(pos[:, 0]) > xe
    out[sel, 0] = np.sign(pos[sel, 0]) * (xe + (np.abs(pos[sel, 0]) - xe) * k)
    return out, k


def recenter_cuffs(pos, skel, cloth, start=0.4, ramp=6.0, step=1.0):
    """loose EVERY sleeves hang below the arm at the cuff (vr_02_417: the cuff centre 2.2 cm under and 1.5 cm in front of NLPP's wrist axis), so the hand left through the upper wall of the cuff instead of its opening."""
    out = pos.copy()
    e, w = skel.pos(28), skel.pos(31)
    x0 = e[0] + start * (w[0] - e[0])
    cl = np.zeros(len(pos), bool)
    cl[cloth] = True
    worst = 0.0
    for sgn in (1.0, -1.0):
        sel = cl & (sgn * pos[:, 0] > x0)
        if not sel.any():
            continue
        ax = sgn * pos[sel, 0]
        edges = np.arange(x0, ax.max() + step, step)
        bins = np.clip(np.digitize(ax, edges) - 1, 0, len(edges) - 1)
        cen = np.full((len(edges), 2), np.nan)
        for b in np.unique(bins):
            q = pos[sel][bins == b][:, 1:]
            cen[b] = (q.min(0) + q.max(0)) / 2
        ok = ~np.isnan(cen[:, 0])
        mid = edges + step / 2
        cy = np.interp(ax, mid[ok], cen[ok, 0])
        cz = np.interp(ax, mid[ok], cen[ok, 1])
        t = (ax - e[0]) / (w[0] - e[0])
        ty, tz = e[1] + t * (w[1] - e[1]), e[2] + t * (w[2] - e[2])
        s = np.clip((ax - x0) / ramp, 0, 1)
        s = s * s * (3 - 2 * s)
        shift = np.stack([s * (ty - cy), s * (tz - cz)], 1)
        out[sel, 1:] += shift
        worst = max(worst, float(np.abs(shift).max()))
    return out, worst


PUSH_SIGMA = 2.0


def spread_push(out, used, need, dirs):
    from scipy.spatial import cKDTree
    import scipy.sparse as sp
    ut = cKDTree(out[used])
    D = ut.sparse_distance_matrix(ut, 3 * PUSH_SIGMA, output_type='coo_matrix')
    K = sp.coo_matrix((np.exp(-0.5 * (D.data / PUSH_SIGMA) ** 2), (D.row, D.col)), D.shape).tocsr()
    K = K + sp.identity(len(used), format='csr')
    wsum = np.asarray(K.sum(1)).ravel()
    blur = (K @ (need[used, None] * dirs[used])) / wsum[:, None]
    own = np.einsum('nd,nd->n', blur, dirs[used])
    blur += np.maximum(0.0, need[used] - own)[:, None] * dirs[used]
    out[used] += blur


OWN_SKIN_REACH = 2.0


def own_skin_margin(pos, own):
    """per vertex push-out margin: FIT_MARGIN, but cloth lying over the part's own skin (mapped with it, so their gap is EVERY's) needs only that gap, at least 0.1 cm: a necklace or a collar EVERY laid on the skin is not lifted off it and crumpled."""
    m = np.full(len(pos), FIT_MARGIN)
    if own is None:
        return m
    from scipy.spatial import cKDTree
    d, i = cKDTree(own[0]).query(pos)
    s = np.einsum('nd,nd->n', pos - own[0][i], own[1][i])
    on = (d < OWN_SKIN_REACH) & (s > -0.5 * d)
    m[on] = np.clip(s[on], 0.1, FIT_MARGIN)
    return m


def push_out(pos, tris, body, margin=FIT_MARGIN, rounds=4, reach=6.0):
    """moves cloth vertices that are inside the body (or closer than `margin` to it) out along the body normal."""
    from scipy.spatial import cKDTree
    pts, bn = body
    tree = cKDTree(pts)
    out = pos.copy()
    moved = np.zeros(len(pos), bool)
    used = np.unique(tris.ravel())
    for r in range(rounds + 4):
        d, i = tree.query(out)
        s = np.einsum('nd,nd->n', out - pts[i], bn[i])
        need = np.where(d < reach, np.maximum(0.0, margin - s), 0.0)
        inside = (s < 0) & (-s > 0.5 * d)
        near = (s >= 0) & (d < 2 * margin)
        need[~(inside | near)] = 0.0
        need[np.setdiff1d(np.arange(len(pos)), used)] = 0.0
        if not (need > 1e-3).any():
            break
        moved |= need > 1e-3
        if r == rounds + 3:
            out += need[:, None] * bn[i]
            break
        spread_push(out, used, need, bn[i])
    return out, int(moved.sum())


def boundary_loops(pos, tris, eps=1e-3):
    """open-edge loops of a mesh (UV-seam copies welded) -> [vertex index arrays], one representative vertex per welded position, unordered."""
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    A, grp = welded_adjacency(pos, tris, eps)
    e = np.sort(grp[np.vstack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])], axis=1)
    ue, cnt = np.unique(e, axis=0, return_counts=True)
    be = ue[cnt == 1]
    if not len(be):
        return []
    ng = grp.max() + 1
    G = sp.coo_matrix((np.ones(len(be)), (be[:, 0], be[:, 1])), (ng, ng))
    n, lab = connected_components(G, directed=False)
    rep = np.full(ng, -1)
    rep[grp[::-1]] = np.arange(len(grp))[::-1]
    on = np.unique(be.ravel())
    return [rep[on[lab[on] == c]] for c in np.unique(lab[on])]


def face_neck_seam(girl):
    """the open lower edge of NLPP's face/head part (the neck seam every top's neck skin meets): the face's boundary vertices weighted to the neck bone 32, ordered around the neck."""
    ents = read_part_cached(record_by_name('%s_face' % girl))[1]
    part = NlppPart(ents)
    P, N, I, Wt = [], [], [], []
    for k, (pos, tris, uv, ids, w, mat) in enumerate(part.triangles()):
        nrm = part.meshes[k].verts['nrm'].astype(float)
        for loop in boundary_loops(pos, tris):
            sel = loop[((ids[loop] == 32) & (w[loop] > 0)).any(1)]
            P.append(pos[sel]), N.append(nrm[sel]), I.append(ids[sel]), Wt.append(w[sel])
    P, N, I, Wt = (np.vstack(a) for a in (P, N, I, Wt))
    key = np.round(P / 1e-3).astype(np.int64)
    _, first = np.unique(key, axis=0, return_index=True)
    P, N, I, Wt = P[first], N[first], I[first], Wt[first]
    c = np.array([P[:, 0].mean(), P[:, 2].mean()])
    o = np.argsort(np.arctan2(P[:, 0] - c[0], P[:, 2] - c[1]))
    return P[o], N[o], I[o], Wt[o], c, (0, 2)


def hand_wrist_seams(girl):
    """the open wrist rings of NLPP's hands part (where bare-arm skin of sleeveless tops meets the hand): per side (pos, normals, bone ids, weights, centre (y, z), plane (1, 2))."""
    ents = read_part_cached(record_by_name('%s_hand' % girl))[1]
    part = NlppPart(ents)
    out = []
    for k, (pos, tris, uv, ids, w, mat) in enumerate(part.triangles()):
        nrm = part.meshes[k].verts['nrm'].astype(float)
        for L in boundary_loops(pos, tris):
            c = np.array([pos[L, 1].mean(), pos[L, 2].mean()])
            o = np.argsort(np.arctan2(pos[L, 1] - c[0], pos[L, 2] - c[1]))
            L = L[o]
            out.append((pos[L], nrm[L], ids[L], w[L], c, (1, 2)))
    return out


def snap_neck(pos, nrm, tris, ids, ws, seam, falloff=2.5, ring=None):
    sp_, sn, si, sw, c, (a_, b_) = seam
    if ring is None:
        ring = max(boundary_loops(pos, tris), key=lambda L: pos[L, 1].mean())
    ang_s = np.arctan2(sp_[:, a_] - c[0], sp_[:, b_] - c[1])
    n = len(sp_)
    bones = sorted({int(b) for b in si[sw > 0]} | {int(b) for b in ids[ws > 0]})
    col = {b: k for k, b in enumerate(bones)}

    def dense(i_, w_):
        D = np.zeros((len(i_), len(bones)))
        for k in range(4):
            for r in np.nonzero(w_[:, k] > 0)[0]:
                D[r, col[int(i_[r, k])]] += w_[r, k]
        return D
    SD = dense(si, sw)
    VD = dense(ids, ws)
    out, onrm = pos.copy(), nrm.copy()
    tgt_p = np.zeros((len(ring), 3))
    tgt_n = np.zeros((len(ring), 3))
    tgt_w = np.zeros((len(ring), len(bones)))
    ang_r = np.arctan2(pos[ring, a_] - c[0], pos[ring, b_] - c[1])
    m = len(ring)
    ro = np.argsort(ang_r)
    if m < n:
        raise ValueError('neck ring has %d vertices, the face seam %d' % (m, n))
    wrap = lambda x: np.abs((x + np.pi) % (2 * np.pi) - np.pi)
    best = (np.inf, None)
    for off in range(m):
        rr = np.roll(ro, -off)
        cost = wrap(ang_r[rr][None, :] - ang_s[:, None])
        dp = np.full((n, m), np.inf)
        arg = np.zeros((n, m), int)
        dp[0] = cost[0]
        for j in range(1, n):
            prev = np.concatenate([[np.inf], np.minimum.accumulate(dp[j - 1])[:-1]])
            parg = np.concatenate([[0], [int(np.argmin(dp[j - 1][:i])) for i in range(1, m)]])
            dp[j] = cost[j] + prev
            arg[j] = parg
        i = int(np.argmin(dp[n - 1]))
        if dp[n - 1, i] < best[0]:
            pick = [i]
            for j in range(n - 1, 0, -1):
                i = arg[j, i]
                pick.append(i)
            best = (dp[n - 1].min(), (rr, pick[::-1]))
    rr, pick = best[1]
    for j in range(n):
        i0, i1 = pick[j], pick[(j + 1) % n] + (m if j == n - 1 else 0)
        k = (j + 1) % n
        cnt = i1 - i0
        for q in range(cnt):
            r = rr[(i0 + q) % m]
            t = q / cnt
            tgt_p[r] = (1 - t) * sp_[j] + t * sp_[k]
            nn = (1 - t) * sn[j] + t * sn[k]
            tgt_n[r] = nn / max(np.linalg.norm(nn), 1e-9)
            tgt_w[r] = (1 - t) * SD[j] + t * SD[k]
    from scipy.spatial import cKDTree
    tr = cKDTree(pos[ring])
    dist, near = tr.query(pos)
    move = tgt_p[near] - pos[ring][near]
    f = np.clip(1 - dist / falloff, 0, 1)
    f = f * f * (3 - 2 * f)
    exact = dist < 1e-3
    out += f[:, None] * move
    out[exact] = tgt_p[near[exact]]
    used0 = np.unique(tris.ravel())
    band = (f > 0) & ~exact
    band[np.setdiff1d(np.arange(len(pos)), used0)] = False
    if band.any():
        A, grp = welded_adjacency(pos, tris)
        ng = grp.max() + 1
        free_g = np.zeros(ng, bool)
        free_g[grp[band]] = True
        g = np.zeros((ng, 3))
        cnt = np.bincount(grp, minlength=ng)[:, None]
        np.add.at(g, grp, out - pos)
        g /= np.maximum(cnt, 1)
        for _ in range(60):
            g[free_g] = (A @ g)[free_g]
        out[band] = pos[band] + g[grp[band]]
        fn = np.cross(out[tris[:, 1]] - out[tris[:, 0]], out[tris[:, 2]] - out[tris[:, 0]])
        vn = np.zeros((ng, 3))
        for c_ in range(3):
            np.add.at(vn, grp[tris[:, c_]], fn)
        vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9)
        onrm[band] = vn[grp[band]]
    onrm[exact] = tgt_n[near[exact]]
    D = (1 - f)[:, None] * VD + f[:, None] * tgt_w[near]
    D[exact] = tgt_w[near[exact]]
    order = np.argsort(-D, axis=1)[:, :4]
    top = np.take_along_axis(D, order, 1)
    top[top < 0.01] = 0
    nws = top / np.maximum(top.sum(1, keepdims=True), 1e-9)
    nids = np.array(bones)[order]
    if nids.shape[1] < 4:
        pad = 4 - nids.shape[1]
        nids = np.pad(nids, ((0, 0), (0, pad)), constant_values=nids[0, 0])
        nws = np.pad(nws, ((0, 0), (0, pad)))
    used = np.unique(tris.ravel())
    keep = np.zeros(len(pos), bool)
    keep[used] = True
    out[~keep], onrm[~keep], nids[~keep], nws[~keep] = pos[~keep], nrm[~keep], ids[~keep], ws[~keep]
    return out, onrm, nids, nws, ring, float(np.linalg.norm(move[exact & keep], axis=1).max())


def texels(im, uv):
    """RGB (n, 3) of a PIL image at UVs (v up, wrapped)."""
    T = np.asarray(im.convert('RGB'), float)
    h, w = T.shape[:2]
    px = np.clip((uv[:, 0] % 1.0) * w, 0, w - 1).astype(int)
    py = np.clip((1.0 - uv[:, 1] % 1.0) * h, 0, h - 1).astype(int)
    return T[py, px]


def texels_bilinear(im, uv):
    """RGB (n, 3) of a PIL image at UVs (v up, wrapped), bilinear between texel centres."""
    T = np.asarray(im.convert('RGB'), float)
    h, w = T.shape[:2]
    x = np.clip((uv[:, 0] % 1.0) * w - 0.5, 0, w - 1)
    y = np.clip((1.0 - uv[:, 1] % 1.0) * h - 0.5, 0, h - 1)
    x0, y0 = x.astype(int), y.astype(int)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    return (T[y0, x0] * (1 - fx) + T[y0, x1] * fx) * (1 - fy) + (T[y1, x0] * (1 - fx) + T[y1, x1] * fx) * fy


def face_seam_colour(girl):
    """mean texture colour of NLPP's face part along its neck seam."""
    rec = record_by_name('%s_face' % girl)
    p, ents = read_part_cached(rec)
    part = NlppPart(ents)
    texs = part_textures(p['strtab'], ents)
    seam = face_neck_seam(girl)[0]
    cols = []
    for pos, tris, uv, ids, w, mat in part.triangles():
        sel = np.linalg.norm(pos[:, None] - seam[None], axis=2).min(1) < 1e-3
        ti = part.mats[mat].texi()[0]
        if sel.any() and ti < len(texs) and texs[ti] is not None:
            c = texels(texs[ti], uv[sel])
            cols.append(c[c.mean(1) > 128])
    return np.vstack(cols).mean(0)


def hand_wrist_colour(girl):
    """mean texture colour of NLPP's hands part at its wrist rings."""
    p, ents = read_part_cached(record_by_name('%s_hand' % girl))
    part = NlppPart(ents)
    texs = part_textures(p['strtab'], ents)
    pos, tris, uv, ids, w, mat = part.triangles()[0]
    ring = np.concatenate(boundary_loops(pos, tris))
    return texels(texs[part.mats[mat].texi()[0]], uv[ring]).mean(0)


def body_skin_colour(girl):
    """mean texture colour of NLPP's body skin (the swimsuit's skin meshes)."""
    rec = record_by_name(BODY_PARTS[0] % girl)
    p, ents = read_part_cached(rec)
    part = NlppPart(ents)
    texs = part_textures(p['strtab'], ents)
    comb = [len(m.chunk('COMB')) for m in part.mats]
    cols = [texels(texs[part.mats[mat].texi()[0]], uv) for pos, tris, uv, ids, w, mat in part.triangles()
            if comb[mat] != 24]
    return np.vstack(cols).mean(0)


def skin_vertex_colours(pos, tris, fixed, base, iters=40):
    from scipy.spatial import cKDTree
    col = np.tile(np.asarray(base, float), (len(pos), 1))
    fix = np.zeros(len(pos), bool)
    for pts, c in fixed:
        d, _ = cKDTree(pts).query(pos)
        sel = d < 1e-3
        col[sel] = c
        fix |= sel
    A, grp = welded_adjacency(pos, tris)
    ng = grp.max() + 1
    g = np.zeros((ng, 3))
    cnt = np.bincount(grp, minlength=ng)[:, None]
    np.add.at(g, grp, col)
    g /= np.maximum(cnt, 1)
    fg = np.zeros(ng, bool)
    fg[grp[fix]] = True
    for _ in range(iters):
        g[~fg] = (A @ g)[~fg]
    return g[grp]


_BODY_SKIN_SAMPLES = {}


def body_skin_samples(girl, steps=8):
    """points on NLPP's body skin (her swimsuit's skin meshes, bind pose) with its texture colour there (bilinear): every skin triangle on a barycentric grid of `steps` per edge -> (points, colours, the surface area each point stands for)."""
    if girl not in _BODY_SKIN_SAMPLES:
        p, ents = read_part_cached(record_by_name(BODY_PARTS[0] % girl))
        part = NlppPart(ents)
        texs = part_textures(p['strtab'], ents)
        comb = [len(m.chunk('COMB')) for m in part.mats]
        i, j = np.meshgrid(np.arange(steps + 1), np.arange(steps + 1))
        on = i + j <= steps
        B = np.stack([i[on], j[on], steps - i[on] - j[on]], 1) / float(steps)
        pts, cols, area = [], [], []
        for pos, tris, uv, ids, w, mat in part.triangles():
            if comb[mat] == 24:
                continue
            pts.append(np.einsum('sk,tkd->tsd', B, pos[tris]).reshape(-1, 3))
            cols.append(texels_bilinear(texs[part.mats[mat].texi()[0]],
                                        np.einsum('sk,tkd->tsd', B, uv[tris]).reshape(-1, 2)))
            a = np.linalg.norm(np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]]), axis=1)
            area.append(np.repeat(a / (2.0 * len(B)), len(B)))
        _BODY_SKIN_SAMPLES[girl] = (np.vstack(pts), np.vstack(cols), np.concatenate(area))
    return _BODY_SKIN_SAMPLES[girl]


SKIN_REACH = (0.5, 1.5)
SEAM_BLEND = 1.5
SKIN_BLUR = 1.0


def paint_skin(size, uv, tris, pos, fixed, girl):
    """the converted skin texture."""
    from PIL import Image
    from scipy import ndimage
    from scipy.spatial import cKDTree
    base = body_skin_colour(girl)
    vcol = skin_vertex_colours(pos, tris, fixed, base)
    sp, sc, sa = body_skin_samples(girl)
    tree = cKDTree(sp)

    def swimsuit(q):
        d, k = tree.query(q, 256)
        g = np.exp(-0.5 * (d / SKIN_BLUR) ** 2) * sa[k]
        return d[:, 0], (sc[k] * g[..., None]).sum(1) / g.sum(1)[:, None]
    rp, rc = [], []
    for pts, c in fixed:
        sel = cKDTree(pts).query(pos)[0] < 1e-3
        rp.append(pos[sel])
        rc.append(np.asarray(c, float) - swimsuit(pos[sel])[1])
    rp, rc = np.vstack(rp), np.vstack(rc)
    ring = cKDTree(rp)

    def seam(q):
        """the correction at q: the nearest ring vertices' (inverse distance), faded out over SEAM_BLEND."""
        d, k = ring.query(q, 4)
        g = 1.0 / (d + 1e-3)
        c = (rc[k] * g[..., None]).sum(1) / g.sum(1)[:, None]
        return c * np.clip(1.0 - d[:, 0] / SEAM_BLEND, 0.0, 1.0)[:, None]
    w, h = size
    U = uv[:, 0] % 1.0 * w
    V = (1.0 - uv[:, 1] % 1.0) * h
    at, bary, tri = [], [], []
    for t, (a, b, c) in enumerate(tris):
        xs, ys = np.array([U[a], U[b], U[c]]), np.array([V[a], V[b], V[c]])
        x0, x1 = int(max(0, np.floor(xs.min()) - 1)), int(min(w - 1, np.ceil(xs.max()) + 1))
        y0, y1 = int(max(0, np.floor(ys.min()) - 1)), int(min(h - 1, np.ceil(ys.max()) + 1))
        det = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(det) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / det
        l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / det
        l2 = 1 - l0 - l1
        tol = 0.5 / max(1.0, abs(det)) ** 0.5
        ins = (l0 >= -tol) & (l1 >= -tol) & (l2 >= -tol)
        if not ins.any():
            continue
        at.append(np.stack([gy[ins], gx[ins]], 1).astype(int))
        bary.append(np.stack([l0[ins], l1[ins], l2[ins]], 1))
        tri.append(np.full(ins.sum(), t))
    at, bary, tri = np.vstack(at), np.vstack(bary), np.concatenate(tri)
    key = at[:, 0] * w + at[:, 1]
    last = len(key) - 1 - np.unique(key[::-1], return_index=True)[1]
    at, bary, T = at[last], bary[last], tris[tri[last]]
    q = np.einsum('nk,nkd->nd', bary, pos[T])
    d, col = swimsuit(q)
    a = np.clip((SKIN_REACH[1] - d) / (SKIN_REACH[1] - SKIN_REACH[0]), 0.0, 1.0)[:, None]
    col = a * (col + seam(q)) + (1 - a) * np.einsum('nk,nkd->nd', bary, vcol[T])
    out = np.zeros((h, w, 3))
    out[at[:, 0], at[:, 1]] = col
    free = np.ones((h, w), bool)
    free[at[:, 0], at[:, 1]] = False
    iy, ix = ndimage.distance_transform_edt(free, return_distances=False, return_indices=True)
    out = out[iy, ix]
    im = np.dstack([np.clip(np.round(out), 0, 255), np.full((h, w), 255.0)]).astype(np.uint8)
    return Image.fromarray(im, 'RGBA'), float((a[:, 0] == 1.0).mean())


CLOTH_REACH = 3.0
CLOTH_BLEND = 3.0


def blend_weights(ia, wa, ib, wb, t):
    """per-vertex blend (1 - t) a + t b of two top-4 weight sets -> top-4 (ids, ws)."""
    bones = sorted(set(np.unique(ia[wa > 0]).tolist()) | set(np.unique(ib[wb > 0]).tolist()))
    col = {b: k for k, b in enumerate(bones)}
    bones += [bones[0]] * (4 - len(bones))
    D = np.zeros((len(ia), len(bones)))
    for ids, ws, f in ((ia, wa, 1.0 - t), (ib, wb, t)):
        for k in range(4):
            sel = ws[:, k] > 0
            np.add.at(D, (np.nonzero(sel)[0], [col[int(b)] for b in ids[sel, k]]), ws[sel, k] * f[sel])
    order = np.argsort(-D, axis=1)[:, :4]
    top = np.take_along_axis(D, order, 1)
    top[top < 0.01] = 0
    return np.array(bones)[order], top / np.maximum(top.sum(1, keepdims=True), 1e-9)


HEM_BAND = 5.0
HEM_OVERLAP = 3.0


def lengthen_hem(ems, is_skin, overlap=HEM_OVERLAP, band=6.0):
    pieces = []
    for j, (em, pos, nrm, subs) in enumerate(ems):
        ct = [t for t, m in subs if not is_skin(m)]
        if ct:
            cv = np.unique(np.concatenate([t.ravel() for t in ct]))
            pieces.append((j, cv, float(pos[cv, 1].min()), float(pos[cv, 1].max())))
    if len(pieces) < 2:
        return 0.0
    jl, cvl, ylo, yhi = min(pieces, key=lambda p: p[2])
    pl = ems[jl][1][cvl]
    rim = pl[pl[:, 1] > yhi - 3.0]
    cz = float(rim[:, 2].mean())
    nsec = 24
    edges = np.linspace(-np.pi, np.pi, nsec + 1)
    centres = (edges[:-1] + edges[1:]) / 2
    sec = lambda p: np.clip(np.digitize(np.arctan2(p[:, 0], p[:, 2] - cz), edges) - 1, 0, nsec - 1)
    rim_y = np.full(nsec, np.nan)
    rs = sec(rim)
    for k in range(nsec):
        if (rs == k).any():
            rim_y[k] = rim[rs == k, 1].max()
    added = 0.0
    for j, cv, y0, y1 in pieces:
        if j == jl or y0 > yhi + band:
            continue
        pos = ems[j][1]
        low = cv[pos[cv, 1] < yhi + band]
        if not len(low):
            continue
        ls = sec(pos[low])
        delta = np.zeros(nsec)
        hem_y = np.full(nsec, np.nan)
        for k in range(nsec):
            if (ls == k).any() and not np.isnan(rim_y[k]):
                hem_y[k] = pos[low[ls == k], 1].min()
                delta[k] = max(0.0, hem_y[k] - (rim_y[k] - overlap))
        if not delta.any():
            continue
        ok = ~np.isnan(hem_y)
        ang = np.arctan2(pos[low, 0], pos[low, 2] - cz)
        xc, dv, hv = centres[ok], delta[ok], hem_y[ok]
        d_v = np.interp(ang, xc, dv, period=2 * np.pi)
        h_v = np.interp(ang, xc, hv, period=2 * np.pi)
        t = np.clip(1.0 - (pos[low, 1] - h_v) / band, 0.0, 1.0)
        pos[low, 1] -= d_v * t * t * (3 - 2 * t)
        added = max(added, float(delta.max()))
    return added


def bind_hem_to_waist(ems, is_skin, band=HEM_BAND, chest_y=None):
    """a top over a skirt in the same part (sailor suits: the blouse is one EVERY mesh, the skirt another)."""
    from scipy.spatial import cKDTree
    pieces = []
    for j, (em, pos, nrm, subs) in enumerate(ems):
        ct = [t for t, m in subs if not is_skin(m)]
        if ct:
            cv = np.unique(np.concatenate([t.ravel() for t in ct]))
            pieces.append((j, cv, float(pos[cv, 1].min()), float(pos[cv, 1].max())))
    if len(pieces) < 2:
        return 0
    low = min(pieces, key=lambda p: p[2])
    jl, cvl, ylo, yhi = low
    if chest_y is not None and yhi > chest_y:
        return 0
    rim = cvl[ems[jl][1][cvl, 1] > yhi - 2.0]
    if not len(rim):
        return 0
    li, lw = ems[jl][0].nlpp_weights
    tree = cKDTree(ems[jl][1][rim])
    n = 0
    for j, cv, y0, y1 in pieces:
        if j == jl or y0 > yhi + band:
            continue
        em, pos = ems[j][0], ems[j][1]
        sel = cv[pos[cv, 1] < yhi + band]
        if not len(sel):
            continue
        d, k = tree.query(pos[sel])
        t = np.clip((yhi + band - pos[sel, 1]) / band, 0.0, 1.0)
        t = t * t * (3 - 2 * t)
        ids, ws = em.nlpp_weights
        bi, bw = blend_weights(ids[sel], ws[sel], li[rim[k]], lw[rim[k]], t)
        ids, ws = ids.copy(), ws.copy()
        ids[sel], ws[sel] = bi, bw
        em.nlpp_weights = (ids, ws)
        n += int((t > 0).sum())
    return n


def remap_skirt_weights(ems, is_skin, template, marks, k=4, ring_r=15.0):
    from scipy.spatial import cKDTree
    chain = {b for top, rest in SKIRT_CHAINS.items() for b in (top,) + rest}
    TP, TI, TW = [], [], []
    for pos, tris, nrm, ids, w in part_surfaces(template, cloth=True):
        v = np.unique(tris.ravel())
        on = v[np.isin(ids[v], list(chain)).any(1) & (pos[v, 1] < marks['pivot'] + CHAIN_CLOTH_OVER_PIVOT)]
        TP.append(pos[on]), TI.append(ids[on]), TW.append(w[on])
    if not TP or not sum(len(p) for p in TP):
        return 0
    TP, TI, TW = np.vstack(TP), np.vstack(TI), np.vstack(TW)
    pieces = []
    for j, (em, pos, nrm, subs) in enumerate(ems):
        ct = [t for t, m in subs if not is_skin(m)]
        if ct:
            cv = np.unique(np.concatenate([t.ravel() for t in ct]))
            pieces.append((j, cv, float(pos[cv, 1].min()), float(pos[cv, 1].max())))
    j, cv, ylo, yhi = min(pieces, key=lambda p: p[2])
    t_lo, t_hi = float(TP[:, 1].min()), float(TP[:, 1].max())
    if ylo >= t_lo - 0.5:
        return 0
    cz = float(TP[:, 2].mean())
    feat = lambda x, y, z: np.stack([np.arctan2(x, z - cz) * ring_r, y], 1)
    F = feat(TP[:, 0], TP[:, 1], TP[:, 2])
    F3 = np.vstack([F, F + [2 * np.pi * ring_r, 0], F - [2 * np.pi * ring_r, 0]])
    tree = cKDTree(F3)
    em, pos = ems[j][0], ems[j][1]
    sel = cv[pos[cv, 1] < t_hi]
    ym = t_lo + (pos[sel, 1] - ylo) * (t_hi - t_lo) / max(t_hi - ylo, 1e-6)
    d, nn = tree.query(feat(pos[sel, 0], ym, pos[sel, 2]), k=k)
    nn = nn % len(TP)
    wk = 1.0 / np.maximum(d, 0.2)
    wk /= wk.sum(1, keepdims=True)
    bones = sorted(set(TI[TW > 0].tolist()))
    col = {b: i for i, b in enumerate(bones)}
    D = np.zeros((len(sel), len(bones)))
    for q in range(k):
        for c in range(4):
            bi, bw = TI[nn[:, q], c], TW[nn[:, q], c] * wk[:, q]
            ok = bw > 0
            np.add.at(D, (np.nonzero(ok)[0], [col[int(b)] for b in bi[ok]]), bw[ok])
    order = np.argsort(-D, axis=1)[:, :4]
    top = np.take_along_axis(D, order, 1)
    top[top < 0.01] = 0
    ids, ws = em.nlpp_weights
    ids, ws = ids.copy(), ws.copy()
    ids[sel] = np.array(bones)[order]
    ws[sel] = top / np.maximum(top.sum(1, keepdims=True), 1e-9)
    piv = min(float(marks['pivot']), t_hi)
    u = np.clip((pos[cv, 1] - (piv - 3.0)) / 4.0, 0.0, 1.0)
    u = u * u * (3 - 2 * u)
    if (u > 0).any():
        hi_ = cv[u > 0]
        hips = np.zeros((len(hi_), 4), int)
        hw = np.zeros((len(hi_), 4))
        hips[:, :] = 12
        hw[:, 0] = 1.0
        bi, bw = blend_weights(ids[hi_], ws[hi_], hips, hw, u[u > 0])
        on = (np.isin(ids[hi_], list(chain)) & (ws[hi_] > 0)).any(1)
        ids[hi_[on]], ws[hi_[on]] = bi[on], bw[on]
    em.nlpp_weights = (ids, ws)
    return len(sel)


def strip_chain_from_tops(ems, is_skin, marks):
    """only the skirt (the lowest cloth piece) may hang on the skirt chain."""
    chain = np.array(sorted({b for top, rest in SKIRT_CHAINS.items() for b in (top,) + rest}))
    pieces = []
    for j, (em, pos, nrm, subs) in enumerate(ems):
        ct = [t for t, m in subs if not is_skin(m)]
        if ct:
            cv = np.unique(np.concatenate([t.ravel() for t in ct]))
            pieces.append((j, cv, float(pos[cv, 1].min())))
    if len(pieces) < 2:
        return 0
    skirt_j = min(pieces, key=lambda p: p[2])[0]
    if pieces[[p[0] for p in pieces].index(skirt_j)][2] > marks['hips'] + NO_SKIRT_OVER_HIPS:
        return 0
    n = 0
    for j, cv, y0 in pieces:
        if j == skirt_j:
            continue
        em = ems[j][0]
        ids, ws = em.nlpp_weights
        ids, ws = ids.copy(), ws.copy()
        on = np.isin(ids, chain) & (ws > 0)
        rows = np.nonzero(on.any(1))[0]
        for r in rows:
            share = float(ws[r][on[r]].sum())
            ws[r][on[r]] = 0.0
            hip = np.nonzero(ids[r] == 12)[0]
            if len(hip):
                ws[r][hip[0]] += share
            else:
                k = int(np.argmin(ws[r]))
                ids[r][k], ws[r][k] = 12, ws[r][k] + share
            ws[r] /= max(ws[r].sum(), 1e-9)
        em.nlpp_weights = (ids, ws)
        n += len(rows)
    return n


SKIRT_PHYSICS = False
SKIRT_SPRING = {'constant': 160.0, 'damper': 40.0, 'bind': 1.0}
SKIRT_WORLD = {'attenuation': 0.08, 'gravity': 0.2}
SKIRT_RECOVER = 10.0
LEG_RADIUS = 10.0
SKIRT_YAML_BONES = tuple(b for top in (307, 314, 311, 303, 317, 320) for b in (top,) + SKIRT_CHAINS[top])


def skirt_clearance(skel):
    """{skirt chain bone: cm from the thighs' lines and the hip joint to it in the bind pose, less LEG_RADIUS}."""
    def line(p, a, b):
        t = np.clip(np.dot(p - a, b - a) / np.dot(b - a, b - a), 0.0, 1.0)
        return np.linalg.norm(p - a - t * (b - a))
    J = skel.pos
    return {b: float(min(line(J(b), J(13), J(14)), line(J(b), J(16), J(17)), np.linalg.norm(J(b) - J(12)))) - LEG_RADIUS
            for b in SKIRT_YAML_BONES}


def _skirt_yaml(st, data):
    """a skirt yaml -> (Seri, its 24 bones' and 54 springs' Seri views)."""
    import parts
    y = parts.seri_read(data)
    bones = [parts.Seri(m) for _, m in y.get(st, 'bone')[2]]
    springs = [parts.Seri(m) for _, m in y.get(st, 'spring')[2]]
    if len(bones) != len(SKIRT_YAML_BONES):
        raise ValueError('skirt yaml with %d bones' % len(bones))
    return y, bones, springs


def skirt_physics(st, data, skel):
    """see SKIRT_PHYSICS -> (the yaml's bytes, {bone: (template's radius, ours)} where it changed)."""
    import parts
    y, bones, springs = _skirt_yaml(st, data)
    for k, v in SKIRT_WORLD.items():
        y.set(st, k, v)
    room, changed = skirt_clearance(skel), {}
    for b, h in zip(SKIRT_YAML_BONES, bones):
        old = h.get(st, 'radius')
        r = min(old, max(room[b], 0.0))
        h.set(st, 'recover', SKIRT_RECOVER)
        h.set(st, 'radius', r)
        if r != old:
            changed[b] = (round(old, 2), round(r, 2))
    for h in springs:
        for k, v in SKIRT_SPRING.items():
            h.set(st, k, v)
    out = parts.seri_write(y)
    if len(out) != len(data):
        raise ValueError('skirt yaml: %d bytes became %d' % (len(data), len(out)))
    return out, changed


def skirt_physics_report(strtab, ents):
    """a converted pack's skirt yaml read back -> None without one, else the list of what would let the legs push the skirt at rest or the joints drift apart (SKIRT_PHYSICS)."""
    data = next((d for t, n, d in ents if n.endswith('_skirt.yaml')), None)
    if data is None:
        return None
    y, bones, springs = _skirt_yaml(strtab, bytes(data))
    room, probs = skirt_clearance(NlppPart(ents).skel), []
    for b, h in zip(SKIRT_YAML_BONES, bones):
        r = h.get(strtab, 'radius')
        if r > max(room[b], 0.0) + 1e-3:
            probs.append('bone %d radius %.2f, %.2f free at rest' % (b, r, room[b]))
    for k, v in SKIRT_SPRING.items():
        got = {round(h.get(strtab, k), 4) for h in springs}
        if got != {v}:
            probs.append('spring %s %s, not %g' % (k, sorted(got), v))
    return probs


COVER_GAP = 1.0
COVER_FALLOFF = 4.0


def pin_skirt_under_top(ems, is_skin, marks, gap=COVER_GAP, falloff=COVER_FALLOFF):
    """the part of a skirt that a top covers stays on the hips, as in NLPP's own uniforms (r_01_004: the jacket ends at y 87, the skirt above it has no chain weight; the chain starts below 84)."""
    pieces = []
    for j, (em, pos, nrm, subs) in enumerate(ems):
        ct = [t for t, m in subs if not is_skin(m)]
        if ct:
            cv = np.unique(np.concatenate([t.ravel() for t in ct]))
            pieces.append((j, cv, float(pos[cv, 1].min())))
    if len(pieces) < 2:
        return 0
    sj, scv, slo = min(pieces, key=lambda p: p[2])
    if slo > marks['hips'] + NO_SKIRT_OVER_HIPS:
        return 0
    tops = np.vstack([ems[j][1][cv] for j, cv, lo in pieces if j != sj])
    spos = ems[sj][1]
    cz = float(spos[scv, 2].mean())
    nsec = 24
    edges = np.linspace(-np.pi, np.pi, nsec + 1)
    sec = lambda p: np.clip(np.digitize(np.arctan2(p[:, 0], p[:, 2] - cz), edges) - 1, 0, nsec - 1)
    ts = sec(tops)
    hem = np.full(nsec, np.inf)
    for k in range(nsec):
        if (ts == k).any():
            hem[k] = tops[ts == k, 1].min()
    hy = hem[sec(spos[scv])]
    t = np.clip((spos[scv, 1] - (hy - gap - falloff)) / falloff, 0.0, 1.0)
    t = t * t * (3 - 2 * t)
    em = ems[sj][0]
    ids, ws = em.nlpp_weights
    chain = [b for top, rest in SKIRT_CHAINS.items() for b in (top,) + rest]
    t = t * (np.isin(ids[scv], chain) & (ws[scv] > 0)).any(1)
    sel = scv[t > 0]
    if not len(sel):
        return 0
    hips = np.full((len(sel), 4), 12)
    hw = np.zeros((len(sel), 4))
    hw[:, 0] = 1.0
    bi, bw = blend_weights(ids[sel], ws[sel], hips, hw, t[t > 0])
    ids, ws = ids.copy(), ws.copy()
    ids[sel], ws[sel] = bi, bw
    em.nlpp_weights = (ids, ws)
    return len(sel)


THIGH_BONES = (13, 16)


def skirt_thigh_follow(ems, is_skin, skel, amount, top_band=10.0):
    pieces = []
    for j, (em, pos, nrm, subs) in enumerate(ems):
        ct = [t for t, m in subs if not is_skin(m)]
        if ct:
            cv = np.unique(np.concatenate([t.ravel() for t in ct]))
            pieces.append((j, cv, float(pos[cv, 1].min()), float(pos[cv, 1].max())))
    if len(pieces) < 2 or amount <= 0:
        return 0
    j, cv, ylo, yhi = min(pieces, key=lambda p: p[2])
    em, pos = ems[j][0], ems[j][1]
    y0 = yhi - top_band
    sel = cv[pos[cv, 1] < y0]
    if not len(sel):
        return 0
    t = np.clip((y0 - pos[sel, 1]) / max(y0 - ylo, 1e-6), 0.0, 1.0)
    return thigh_blend(em, pos, sel, amount * t * t * (3 - 2 * t), skel)


def thigh_blend(em, pos, sel, t, skel):
    """em.nlpp_weights of the vertices sel blended by t (per vertex) with the thigh bones', the two thighs mixed by x across the middle (smoothstep over +-6 cm) -> number of vertices with t > 0."""
    a, b = THIGH_BONES
    left = a if skel.pos(a)[0] > 0 else b
    right = b if left == a else a
    u = np.clip((pos[sel, 0] + 6.0) / 12.0, 0.0, 1.0)
    u = u * u * (3 - 2 * u)
    ti = np.zeros((len(sel), 4), int)
    tw = np.zeros((len(sel), 4))
    ti[:, 0], tw[:, 0] = left, u
    ti[:, 1], tw[:, 1] = right, 1 - u
    ti[:, 2:] = left
    ids, ws = em.nlpp_weights
    bi, bw = blend_weights(ids[sel], ws[sel], ti, tw, t)
    ids, ws = ids.copy(), ws.copy()
    ids[sel], ws[sel] = bi, bw
    em.nlpp_weights = (ids, ws)
    return int((t > 0).sum())


LEG_FOLLOW_NEAR = 2.0
LEG_FOLLOW_FAR = 4.0
LEG_FOLLOW_ABOVE = 2.0
LEG_FOLLOW_FAR_OPT = None
LEG_FOLLOW_ABOVE_OPT = None


def leg_follow(ems, is_skin, girl, marks):
    from scipy.spatial import cKDTree
    pts, _, D, bones = surface_samples(leg_surfaces(girl))
    tree = cKDTree(pts)
    far = LEG_FOLLOW_FAR_OPT or LEG_FOLLOW_FAR
    above = LEG_FOLLOW_ABOVE_OPT or LEG_FOLLOW_ABOVE
    y0 = marks['crotch'] + above
    n = full = 0
    for em, pos, nrm, subs in ems:
        ct = [t for t, m in subs if not is_skin(m)]
        if not ct:
            continue
        cv = np.unique(np.concatenate([t.ravel() for t in ct]))
        cv = cv[pos[cv, 1] < y0]
        if not len(cv):
            continue
        d, j = tree.query(pos[cv])
        t = np.clip((far - d) / (far - LEG_FOLLOW_NEAR), 0.0, 1.0)
        h = np.clip((y0 - pos[cv, 1]) / (2 * above), 0.0, 1.0)
        t = t * t * (3 - 2 * t) * h * h * (3 - 2 * h)
        if hasattr(em, 'chain_share'):
            t = t * (1.0 - grow_vertices(em.chain_share, em)[cv])
        sel = t > 0
        if not sel.any():
            continue
        cv, t, j = cv[sel], t[sel], j[sel]
        order = np.argsort(-D[j], axis=1)[:, :4]
        lw = np.take_along_axis(D[j], order, 1)
        lw /= np.maximum(lw.sum(1, keepdims=True), 1e-9)
        li = np.array(bones)[order]
        ids, ws = em.nlpp_weights
        bi, bw = blend_weights(ids[cv], ws[cv], li, lw, t)
        ids, ws = ids.copy(), ws.copy()
        ids[cv], ws[cv] = bi, bw
        em.nlpp_weights = (ids, ws)
        n += len(cv)
        full += int((t > 0.999).sum())
    return n, full


SKIRT_WEIGHTS = None
SKIRT_WEIGHTS_RING = 15.0
SKIRT_WEIGHTS_FAR = None
SKIRT_WEIGHTS_FROM = None


def skirt_weights_from(ems, is_skin, rec, marks, girl, k=4):
    """the cloth below her crotch takes the weights of NLPP part rec's cloth at the same angle around her (about the vertical through the donor's cloth centre) and height, k nearest samples by inverse distance."""
    from scipy.spatial import cKDTree
    legs = cKDTree(surface_samples(leg_surfaces(girl), weights=False)[0]) if SKIRT_WEIGHTS_FAR else None
    pts, _, D, bones = surface_samples(part_surfaces(rec, cloth=True))
    if len(bones) < 4:
        D = np.hstack([D, np.zeros((len(D), 4 - len(bones)))])
        bones = list(bones) + [bones[0]] * (4 - len(bones))
    cx, cz = float(np.median(pts[:, 0])), float(np.median(pts[:, 2]))
    R = SKIRT_WEIGHTS_RING
    feat = lambda p: np.stack([np.arctan2(p[:, 0] - cx, p[:, 2] - cz) * R, p[:, 1]], 1)
    F = feat(pts)
    tree = cKDTree(np.vstack([F, F + [2 * np.pi * R, 0], F - [2 * np.pi * R, 0]]))
    y0 = marks['crotch'] + (SKIRT_WEIGHTS_FROM or LEG_FOLLOW_ABOVE)
    fade = SKIRT_WEIGHTS_FROM - LEG_FOLLOW_ABOVE if SKIRT_WEIGHTS_FROM else LEG_FOLLOW_ABOVE
    n = 0
    for em, pos, nrm, subs in ems:
        ct = [t for t, m in subs if not is_skin(m)]
        if not ct:
            continue
        cv = np.unique(np.concatenate([t.ravel() for t in ct]))
        cv = cv[pos[cv, 1] < y0]
        if not len(cv):
            continue
        d, j = tree.query(feat(pos[cv]), k=k)
        j = j % len(pts)
        wk = 1.0 / np.maximum(d, 0.2)
        wk /= wk.sum(1, keepdims=True)
        Dv = np.einsum('nk,nkb->nb', wk, D[j])
        order = np.argsort(-Dv, axis=1)[:, :4]
        lw = np.take_along_axis(Dv, order, 1)
        lw[lw < 0.01] = 0
        lw /= np.maximum(lw.sum(1, keepdims=True), 1e-9)
        li = np.array(bones)[order]
        t = np.clip((y0 - pos[cv, 1]) / fade, 0.0, 1.0)
        t = t * t * (3 - 2 * t)
        if hasattr(em, 'chain_share'):
            t = t * (1.0 - grow_vertices(em.chain_share, em)[cv])
        if legs is not None:
            u = np.clip((SKIRT_WEIGHTS_FAR - legs.query(pos[cv])[0]) / 4.0, 0.0, 1.0)
            t = t * u * u * (3 - 2 * u)
        ids, ws = em.nlpp_weights
        bi, bw = blend_weights(ids[cv], ws[cv], li, lw, t)
        ids, ws = ids.copy(), ws.copy()
        ids[cv], ws[cv] = bi, bw
        em.nlpp_weights = (ids, ws)
        n += len(cv)
    return n


SKIN_PULL = 1.2
CULL_BELOW_RIM = 0.0


def cull_skin_under_waistband(ems, is_skin, marks, below=CULL_BELOW_RIM):
    """the part's own skin (EVERY's base skin of a top: the waist, down to y 77) poked through the tight waistband of the skirt at her sides."""
    pieces = []
    for j, (em, pos, nrm, subs) in enumerate(ems):
        ct = [t for t, m in subs if not is_skin(m)]
        if ct:
            cv = np.unique(np.concatenate([t.ravel() for t in ct]))
            pieces.append((j, cv, float(pos[cv, 1].min()), float(pos[cv, 1].max())))
    if len(pieces) < 2:
        return 0
    jl, cvl, ylo, yhi = min(pieces, key=lambda p: p[2])
    pl = ems[jl][1][cvl]
    if ylo > marks['hips'] + NO_SKIRT_OVER_HIPS:
        return 0
    if yhi > marks['hips'] + UNDER_SKIN_OVER_HIPS:
        return 0
    cz = float(pl[pl[:, 1] > yhi - 4, 2].mean())
    nsec = 24
    edges = np.linspace(-np.pi, np.pi, nsec + 1)
    sec = lambda p: np.clip(np.digitize(np.arctan2(p[:, 0], p[:, 2] - cz), edges) - 1, 0, nsec - 1)
    top = np.full(nsec, np.nan)
    s_ = sec(pl)
    for k in range(nsec):
        if (s_ == k).any():
            top[k] = pl[s_ == k, 1].max()
    if np.isnan(top).any():
        return 0
    n = 0
    for e in ems:
        em, pos, nrm, subs = e
        sv = np.unique(np.concatenate([t.ravel() for t, m in subs if is_skin(m)] or [np.zeros(0, int)]))
        if len(sv):
            lim = top[sec(pos[sv])]
            f = np.clip((lim + 1.5 - pos[sv, 1]) / 2.5, 0.0, 1.0)
            f = f * f * (3 - 2 * f)
            nn = nrm[sv] / np.maximum(np.linalg.norm(nrm[sv], axis=1, keepdims=True), 1e-9)
            pos[sv] -= (SKIN_PULL * f)[:, None] * nn
        new = []
        for t, m in subs:
            if is_skin(m):
                c = pos[t].mean(1)
                lim = top[sec(c)] - below
                keep = ~(pos[t][:, :, 1].max(1) < lim)
                n += int((~keep).sum())
                t = t[keep]
            new.append((t, m))
        e[3] = new
    return n


UNDER_SKIN_REACH = 1.5


def keep_under_skin(ems, orig, is_skin, marks):
    """cloth that EVERY put just behind the part's own skin (the edges of a sailor suit's dickey and the collar lining around the neck) is hidden there by design."""
    from scipy.spatial import cKDTree
    S0, N0, S1, N1 = [], [], [], []
    for (em, pos, nrm, subs), (p0, n0) in zip(ems, orig):
        st = [t for t, m in subs if is_skin(m)]
        if st:
            sv = np.unique(np.concatenate([t.ravel() for t in st]))
            S0.append(p0[sv]), N0.append(n0[sv]), S1.append(pos[sv]), N1.append(nrm[sv])
    if not S0:
        return 0
    S0, N0, S1, N1 = (np.vstack(a) for a in (S0, N0, S1, N1))
    N0 = N0 / np.maximum(np.linalg.norm(N0, axis=1, keepdims=True), 1e-9)
    N1 = N1 / np.maximum(np.linalg.norm(N1, axis=1, keepdims=True), 1e-9)
    tree = cKDTree(S0)
    n_back = 0
    for (em, pos, nrm, subs), (p0, n0) in zip(ems, orig):
        ct = [t for t, m in subs if not is_skin(m)]
        if not ct:
            continue
        cv = np.unique(np.concatenate([t.ravel() for t in ct]))
        d0, i0 = tree.query(p0[cv])
        s0 = np.einsum('nd,nd->n', p0[cv] - S0[i0], N0[i0])
        s1 = np.einsum('nd,nd->n', pos[cv] - S1[i0], N1[i0])
        back = (d0 < UNDER_SKIN_REACH) & (s0 < 0) & (s1 > s0) & (p0[cv, 1] > marks['hips'] + UNDER_SKIN_OVER_HIPS)
        pos[cv[back]] -= (s1 - s0)[back, None] * N1[i0[back]]
        n_back += int(back.sum())
    return n_back


LAYER_REACH = 3.0
LAYER_GAPS = False
LAYER_GAPS_MARGIN = 0.05
LAYER_SIGMA = 1.0


def keep_cloth_layers(ems, orig, is_skin, reach=LAYER_REACH):
    """a cloth piece lying on another (the summer tie's ends on the blouse) can sink into it: the push-out moves each vertex by its own distance to NLPP's body, so the piece below may move out further than the one on it."""
    import scipy.sparse as sp
    from scipy.spatial import cKDTree
    rings = 4
    P0, N0, P1, gid, owner, near = [], [], [], [], [], []
    base = 0
    for j, ((em, pos, nrm, subs), (p0, n0)) in enumerate(zip(ems, orig)):
        ct = [t for t, m in subs if not is_skin(m)]
        if not ct or getattr(em, 'chain', False):
            continue
        tris = np.vstack(ct)
        cv = np.unique(tris.ravel())
        A, grp = welded_adjacency(p0, tris)
        B = (A > 0).astype(np.int8) + sp.identity(A.shape[0], dtype=np.int8, format='csr')
        R = B
        for _ in range(rings - 1):
            R = ((R @ B) > 0).astype(np.int8)
        near.append((base, R.tocsr()))
        P0.append(p0[cv]), N0.append(n0[cv]), P1.append(pos[cv])
        gid.append(grp[cv] + base)
        owner += [(j, v) for v in cv]
        base += A.shape[0]
    if not P0:
        return 0
    P0, N0, P1, gid = np.vstack(P0), np.vstack(N0), np.vstack(P1), np.concatenate(gid)
    N0 = N0 / np.maximum(np.linalg.norm(N0, axis=1, keepdims=True), 1e-9)

    def neighbours(ga, gb):
        for b0, R in near:
            if b0 <= ga < b0 + R.shape[0]:
                return b0 <= gb < b0 + R.shape[0] and R[ga - b0, gb - b0] > 0
        return False
    tree = cKDTree(P0)
    pairs = tree.query_ball_point(P0, reach)
    lift = np.zeros(len(P0))
    lift_dir = np.zeros((len(P0), 3))
    for a, nb in enumerate(pairs):
        for b in nb:
            if gid[b] == gid[a] or neighbours(gid[a], gid[b]):
                continue
            ab = N0[a] @ N0[b]
            if ab >= 0.3:
                n = N0[b]
            elif ab <= -0.3:
                n = N0[a]
            else:
                continue
            s0 = (P0[a] - P0[b]) @ n
            if s0 <= 0.05:
                continue
            s1 = (P1[a] - P1[b]) @ n
            if s0 - s1 > lift[a]:
                lift[a] = s0 - s1
                lift_dir[a] = n
    act = np.nonzero(lift > 1e-3)[0]
    if not len(act):
        return 0
    G = cKDTree(P1).sparse_distance_matrix(cKDTree(P1[act]), 3 * LAYER_SIGMA, output_type='coo_matrix')
    g = np.exp(-0.5 * (G.data / LAYER_SIGMA) ** 2) * lift[act][G.col]
    Gm = sp.coo_matrix((g, (G.row, G.col)), (len(P1), len(act))).tocsr()
    mag = np.asarray(Gm.max(axis=1).todense()).ravel()
    dirs = Gm @ lift_dir[act]
    dirs /= np.maximum(np.linalg.norm(dirs, axis=1, keepdims=True), 1e-12)
    moved = np.nonzero(mag > 1e-3)[0]
    for a in moved:
        j, v = owner[a]
        ems[j][1][v] += mag[a] * dirs[a]
    return len(moved)


TOP_OVER_BOTTOMS_MARGIN = 1.0
CLEAR_SHARED = 1.0
ONE_PIECE_OVER_LEGS_MARGIN = 0.1
CLEAR_FALLOFF = 3.0


def grow_vertices(arr, em):
    """a per-vertex array of em made before split_at_height or split_legs cut it, extended to the new vertices (each interpolated along its edge; an edge end may itself be a new vertex of an earlier cut)."""
    if not hasattr(em, 'n_orig'):
        return arr
    add = em.added[len(arr) - em.n_orig:]
    while add:
        n = len(arr)
        k = next((q for q, (i, j, t) in enumerate(add) if max(i, j) >= n), len(add))
        i, j, t = (np.array(x) for x in zip(*add[:k]))
        t = t.reshape((-1,) + (1,) * (arr.ndim - 1))
        arr = np.concatenate([arr, arr[i] * (1 - t) + arr[j] * t])
        add = add[k:]
    return arr


def split_at_height(ems, y, eps=1e-4):
    """every triangle crossing the level y (NLPP space, cloth and skin) is cut there: one new vertex per crossed edge, shared by the triangles on both sides, with position, normal, UV and EVERY weights interpolated along the edge."""
    n_new = 0
    for ent in ems:
        em, pos, nrm, subs = ent
        if not hasattr(em, 'n_orig'):
            em.n_orig, em.added, em.subs_orig = len(pos), [], [(t.copy(), m) for t, m in subs]
        side = np.where(pos[:, 1] > y + eps, 1, np.where(pos[:, 1] < y - eps, -1, 0))
        cut = {}

        def mid(a, b):
            key = (min(a, b), max(a, b))
            if key not in cut:
                i, j = key
                cut[key] = em.n_orig + len(em.added)
                em.added.append((i, j, float((y - pos[i, 1]) / (pos[j, 1] - pos[i, 1]))))
            return cut[key]
        new_subs = []
        for tris, mat in subs:
            s = side[tris]
            cross = ((s[:, 0] * s[:, 1] < 0) | (s[:, 1] * s[:, 2] < 0) | (s[:, 2] * s[:, 0] < 0))
            out = [tris[~cross]]
            for tri in tris[cross]:
                poly = {-1: [], 1: []}
                for k in range(3):
                    a, b = int(tri[k]), int(tri[(k + 1) % 3])
                    if side[a] == 0:
                        poly[-1].append(a), poly[1].append(a)
                    else:
                        poly[side[a]].append(a)
                    if side[a] * side[b] < 0:
                        m = mid(a, b)
                        poly[-1].append(m), poly[1].append(m)
                for pg in poly.values():
                    out += [np.array([[pg[0], pg[q], pg[q + 1]] for q in range(1, len(pg) - 1)], int).reshape(-1, 3)]
            new_subs.append((np.vstack(out), mat))
        if not cut:
            continue
        ent[3] = new_subs
        ent[1] = grow_vertices(pos, em)
        n2 = grow_vertices(nrm, em)
        ent[2] = n2 / np.maximum(np.linalg.norm(n2, axis=1, keepdims=True), 1e-12)
        em.pos = grow_vertices(em.pos, em)
        en = grow_vertices(em.normal, em)
        em.normal = en / np.maximum(np.linalg.norm(en, axis=1, keepdims=True), 1e-12)
        em.uv = grow_vertices(em.uv, em)
        em.bone, em.weight = edge_weights(em.bone, em.weight, em.added[len(em.bone) - em.n_orig:])
        n_new += len(cut)
    return n_new


SPLIT_LEGS = False
SPLIT_LEGS_X = 0.5


def split_legs(ems, marks, eps=1e-4):
    """cut every edge below her crotch (both ends) that crosses x = +-SPLIT_LEGS_X: one new vertex per edge, shared by the triangles on both sides, position, normal, UV and EVERY weights interpolated along it (as split_at_height)."""
    y_max = marks['crotch']
    n_new = 0
    for x in (SPLIT_LEGS_X, -SPLIT_LEGS_X):
        for ent in ems:
            em, pos, nrm, subs = ent
            if not hasattr(em, 'n_orig'):
                em.n_orig, em.added, em.subs_orig = len(pos), [], [(t.copy(), m) for t, m in subs]
            if not hasattr(em, 'legs_split'):
                em.legs_split = []
            side = np.where(pos[:, 0] > x + eps, 1, np.where(pos[:, 0] < x - eps, -1, 0))
            low = pos[:, 1] < y_max
            cut = {}

            def mid(a, b):
                key = (min(a, b), max(a, b))
                if key not in cut:
                    i, j = key
                    cut[key] = em.n_orig + len(em.added)
                    em.added.append((i, j, float((x - pos[i, 0]) / (pos[j, 0] - pos[i, 0]))))
                    em.legs_split.append((cut[key], i if np.sign(pos[i, 0]) == np.sign(x) else j))
                return cut[key]

            def cuts(a, b):
                return side[a] * side[b] < 0 and low[a] and low[b]
            new_subs = []
            for tris, mat in subs:
                hit = np.array([any(cuts(int(t[k]), int(t[(k + 1) % 3])) for k in range(3)) for t in tris], bool) \
                    if len(tris) else np.zeros(0, bool)
                out = [tris[~hit]]
                for tri in tris[hit]:
                    ks = [k for k in range(3) if cuts(int(tri[k]), int(tri[(k + 1) % 3]))]
                    if len(ks) == 1:
                        k = ks[0]
                        a, b, c = int(tri[k]), int(tri[(k + 1) % 3]), int(tri[(k + 2) % 3])
                        m = mid(a, b)
                        out.append(np.array([[a, m, c], [m, b, c]], int))
                        continue
                    poly = {-1: [], 1: []}
                    for k in range(3):
                        a, b = int(tri[k]), int(tri[(k + 1) % 3])
                        if side[a] == 0:
                            poly[-1].append(a), poly[1].append(a)
                        else:
                            poly[side[a]].append(a)
                        if k in ks:
                            m = mid(a, b)
                            poly[-1].append(m), poly[1].append(m)
                    for pg in poly.values():
                        out.append(np.array([[pg[0], pg[q], pg[q + 1]] for q in range(1, len(pg) - 1)], int).reshape(-1, 3))
                new_subs.append((np.vstack(out), mat))
            if not cut:
                continue
            ent[3] = new_subs
            ent[1] = grow_vertices(pos, em)
            n2 = grow_vertices(nrm, em)
            ent[2] = n2 / np.maximum(np.linalg.norm(n2, axis=1, keepdims=True), 1e-12)
            em.pos = grow_vertices(em.pos, em)
            en = grow_vertices(em.normal, em)
            em.normal = en / np.maximum(np.linalg.norm(en, axis=1, keepdims=True), 1e-12)
            em.uv = grow_vertices(em.uv, em)
            em.bone, em.weight = edge_weights(em.bone, em.weight, em.added[len(em.bone) - em.n_orig:])
            n_new += len(cut)
    return n_new


def split_legs_weights(ems):
    """the vertices split_legs added take the NLPP weights of their edge's end on the same side of her middle, in the order they were made (an end may itself be a new vertex) -> number of vertices."""
    n = 0
    for em, pos, nrm, subs in ems:
        if not getattr(em, 'legs_split', None):
            continue
        ids, ws = (a.copy() for a in em.nlpp_weights)
        for v, end in em.legs_split:
            ids[v], ws[v] = ids[end], ws[end]
            n += 1
        em.nlpp_weights = (ids, ws)
    return n


def edge_weights(bone, weight, added):
    """four-bone weights (bone, weight) extended to the vertices split_at_height added (i, j, t), in order: the two ends' influences merged, the four largest kept."""
    if not added:
        return bone, weight
    rows_b, rows_w = list(np.asarray(bone, int)), list(np.asarray(weight, float))
    for i, j, t in added:
        acc = {}
        for v, f in ((i, 1 - t), (j, t)):
            for b, w in zip(rows_b[v], rows_w[v]):
                if w > 0:
                    acc[int(b)] = acc.get(int(b), 0.0) + f * float(w)
        top = sorted(acc.items(), key=lambda kv: -kv[1])[:4]
        s = sum(w for b, w in top) or 1.0
        rows_b.append(np.array([b for b, w in top] + [top[0][0]] * (4 - len(top)), int))
        rows_w.append(np.array([w / s for b, w in top] + [0.0] * (4 - len(top)), float))
    return np.array(rows_b, int), np.array(rows_w, float)


def cut_weights(pos, nrm, subs, em, keep, src):
    """transfer_weights for the triangles of subs whose material passes keep."""
    if not hasattr(em, 'subs_orig'):
        return transfer_weights(pos, nrm, np.vstack([t for t, m in subs if keep(m)]), src)
    n0 = em.n_orig
    i_, w_ = transfer_weights(pos[:n0], nrm[:n0], np.vstack([t for t, m in em.subs_orig if keep(m)]), src)
    return edge_weights(i_, w_, em.added)


def her_bottoms(girl):
    """[(part, record)] of her stock bottoms (her fashion_cloth_param rows of the bottom kind)."""
    import new_parts
    parts, unpack_img = nlpp_parts()
    table = parts.part_table()
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    try:
        out = []
        for cat, row in new_parts.fsp_rows(img, 'mrn'.index(girl)):
            p = struct.unpack_from('<h', row)[0]
            if cat == 2 and p in table and (p, table[p]) not in out:
                out.append((p, table[p]))
        return out
    finally:
        img.f.close()


def her_legs(girl):
    """[(part, record)] of her legs parts (new_parts.LEGS: socks, tights, shoes), each record once."""
    import new_parts
    parts, _ = nlpp_parts()
    table = parts.part_table()
    out, seen = [], set()
    for p in new_parts.LEGS['mrn'.index(girl)]:
        if p in table and table[p] not in seen:
            seen.add(table[p])
            out.append((p, table[p]))
    return out


def template_kind(template, girl):
    """the fsp kind of the template's part in her rows (0 one-piece, 1 top, 2 bottom), or None."""
    import new_parts
    parts, unpack_img = nlpp_parts()
    pids = {p for p, rec in parts.part_table().items() if rec == template}
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    try:
        kinds = {row[4] for cat, row in new_parts.fsp_rows(img, 'mrn'.index(girl))
                 if struct.unpack_from('<h', row)[0] in pids}
    finally:
        img.f.close()
    return kinds.pop() if len(kinds) == 1 else None


HIDDEN_IN_BODY = 1.0
_in_body = {}


def in_body(girl):
    """-> f(points) = mask of the (bind pose) points more than HIDDEN_IN_BODY cm inside her body: the nearest surface sample says inside, as in push_out (the caps that close some tops and bottoms inside the waist)."""
    if girl not in _in_body:
        from scipy.spatial import cKDTree
        pts, nrm, _, _ = surface_samples(body_surfaces(girl), weights=False)
        _in_body[girl] = (cKDTree(pts), pts, nrm)
    tree, pts, nrm = _in_body[girl]

    def f(p):
        d, i = tree.query(p)
        s = np.einsum('nd,nd->n', p - pts[i], nrm[i])
        return (s < -HIDDEN_IN_BODY) & (-s > 0.5 * d)
    return f


def corner_push(need, tris, w, amount):
    """the pushes of a triangle's corners that move the point where a line crosses it (barycentric weights w) by `amount`, the smallest that do: corner i takes amount * w_i / sum(w^2)."""
    k = amount / np.maximum((w * w).sum(1), 1e-9)
    for c in range(3):
        np.maximum.at(need, tris[:, c], k * w[:, c])


def clear_bottoms(ems, is_skin, girl, skel, margin=TOP_OVER_BOTTOMS_MARGIN):
    """a top's cloth pushed out until it lies at least `margin` outside each of her bottoms (bind pose) along lines away from her spine (around_spine), the lines bottoms_cover checks along (clear_over)."""
    hidden = in_body(girl)
    bots = []
    for p, rec in her_bottoms(girl):
        b = outer_cloth(read_part_cached(rec)[1])
        bots.append((b['pos'], b['tris'], b['outer'] & ~hidden(b['pos']), b['dir']))
    return clear_over(ems, is_skin, girl, skel, bots, margin)


def clear_legs(ems, is_skin, girl, skel, margin=ONE_PIECE_OVER_LEGS_MARGIN):
    """a one-piece's cloth pushed out until it lies at least `margin` outside each of her legs parts (bind pose; their cloth and skin; clear_over along lines away from her legs, around_legs)."""
    hidden = in_body(girl)
    legs = []
    for p, rec in her_legs(girl):
        b = outer_cloth(read_part_cached(rec)[1], skin=None, around=around_legs)
        legs.append((b['pos'], b['tris'], b['outer'] & ~hidden(b['pos']), b['dir']))
    return clear_over(ems, is_skin, girl, skel, legs, margin, around=around_legs, steady=True, facing=True)


def _cloth_of(ems, is_skin, skel):
    """the garment's cloth vertices as one set -> (positions, normals, tris, [(ems index, vertex ids)])."""
    pos, nrm, tris, where, base = [], [], [], [], 0
    for j, (em, p, n, subs) in enumerate(ems):
        ct = [t for t, m in subs if not is_skin(m)]
        if not ct:
            continue
        cv = np.unique(np.vstack(ct).ravel())
        remap = np.full(len(p), -1)
        remap[cv] = np.arange(len(cv)) + base
        pos.append(p[cv])
        nrm.append(n[cv])
        tris.append(remap[np.vstack(ct)])
        where.append((j, cv))
        base += len(cv)
    if not pos:
        return None
    return np.vstack(pos), np.vstack(nrm), np.vstack(tris), where


def clear_over(ems, is_skin, girl, skel, covered, margin, reach=6.0, reach_b=4.0, rounds=8, around=None, steady=False,
               facing=False, falloff=CLEAR_FALLOFF):
    from scipy.spatial import cKDTree
    around = around or around_spine
    hidden = in_body(girl)
    bots = [(bpos, btris, bpos[keep], bdir[keep]) for bpos, btris, keep, bdir in covered]
    got = _cloth_of(ems, is_skin, skel)
    if got is None:
        return np.zeros(0), None, 0
    lo_g, hi_g = got[0].min(0) - reach, got[0].max(0) + reach
    tops = [bv[np.all((bv > lo_g) & (bv < hi_g), 1), 1] for bpos, btris, bv, bu in bots]
    tops = [t.max() for t in tops if len(t)]
    if not tops:
        return np.zeros(len(got[0])), None, 0
    y_top = float(max(tops)) + margin + falloff

    def setup():
        before, nrm, tris, where = _cloth_of(ems, is_skin, skel)
        lining = np.einsum('nd,nd->n', nrm, outward(before, skel)) < -0.2
        otris = tris[~lining[tris].all(1)]
        u0 = around(before, skel)
        tf = line_hits(before + 0.05 * u0, u0, before, otris, LAYER_REACH, 0.0)[0]
        act = np.zeros(len(before), bool)
        act[np.unique(otris.ravel())] = True
        act &= ~hidden(before) & np.isnan(tf)
        return before, tris, otris, where, u0, act

    def needs(out, u, otris, act):
        need = np.zeros(len(out))
        for bpos, btris, bv, bu in bots:
            lo, hi = bpos[:, 1].min() - reach, bpos[:, 1].max() + reach
            cand = np.nonzero(act & (out[:, 1] > lo) & (out[:, 1] < hi))[0]
            tf, sf, tb, sb = line_hits(out[cand], u[cand], bpos, btris, reach, margin)
            if facing:
                tf, tb = np.where(sf > 0, tf, np.nan), np.where(sb > 0, tb, np.nan)
            n_top = np.fmax(np.nan_to_num(tf, nan=-np.inf) + margin, np.nan_to_num(tb, nan=-np.inf) + margin)
            need[cand] = np.maximum(need[cand], np.maximum(n_top, 0.0))
            tf, sf, tb, sb, kf, kb, wf, wb = line_hits(bv, bu, out, otris, reach, reach_b, which=True)
            short = (sf > 0) & (tf < margin)
            through = ~(sf > 0) & (sb > 0)
            for sel, k, w, amount in ((short, kf, wf, margin - tf), (through, kb, wb, margin - tb)):
                corner_push(need, otris[k[sel]], w[sel], amount[sel])
        return need

    before, tris, otris, where, u0, act = setup()
    if not (needs(before, u0, otris, act) > 1e-3).any():
        return np.zeros(len(before)), y_top, 0
    n_cut = split_at_height(ems, y_top)
    if n_cut:
        before, tris, otris, where, u0, act = setup()
    used = np.unique(tris.ravel())
    fade = np.clip((y_top - before[:, 1]) / falloff, 0.0, 1.0)
    fade = fade * fade * (3 - 2 * fade)
    out = before.copy()
    for r in range(rounds):
        u = u0 if steady else around(out, skel)
        need = needs(out, u, otris, act) * fade
        if not (need > 1e-3).any():
            break
        own = need.copy()
        hot = np.nonzero(own > 1e-3)[0]
        for i, nb in zip(hot, cKDTree(out).query_ball_point(out[hot], CLEAR_SHARED)):
            need[nb] = np.maximum(need[nb], own[i])
        step = out.copy()
        spread_push(step, used, need, u)
        out += (step - out) * fade[:, None]
    k = 0
    for j, cv in where:
        ems[j][1][cv] = out[k:k + len(cv)]
        k += len(cv)
    return np.linalg.norm(out - before, axis=1), y_top, n_cut


def skin_onto_body(ems, is_skin, girl, skel):
    """a top's own skin (EVERY's base skin: the waist under vX_02_420, down to her hips) keeps EVERY's waist, up to 2.7 cm outside NLPP's body."""
    from scipy.spatial import cKDTree
    pts, nrm, _, _ = surface_samples(body_surfaces(girl), weights=False)
    tree = cKDTree(pts)
    y0, y1 = float(skel.pos(20)[1]), float(skel.pos(21)[1])
    moves = []
    for em, pos, n, subs in ems:
        st = [t for t, m in subs if is_skin(m)]
        if not st:
            continue
        sv = np.unique(np.vstack(st).ravel())
        _, i = tree.query(pos[sv])
        s = np.einsum('nd,nd->n', pos[sv] - pts[i], nrm[i])
        f = np.clip((y1 - pos[sv, 1]) / (y1 - y0), 0.0, 1.0)
        f = f * f * (3 - 2 * f)
        d = (np.maximum(s, 0.0) * f)[:, None] * nrm[i]
        pos[sv] -= d
        moves.append(np.linalg.norm(d, axis=1))
    return np.concatenate(moves) if moves else np.zeros(0)


SKIN_UNDER_BOTTOMS = 0.5


def skin_under_bottoms(ems, is_skin, girl, skel, margin=SKIN_UNDER_BOTTOMS, reach=6.0, rounds=8):
    """on her body a top's own skin still lay outside her bottoms: their waistbands sit up to 0.8 cm inside her body surface (swimsuit), as do NLPP's own waist skins (stock tops' skin under spine joint 20: median 0.24-0.73 cm inside)."""
    hidden = in_body(girl)
    bots = []
    for p, rec in her_bottoms(girl):
        b = outer_cloth(read_part_cached(rec)[1])
        keep = b['outer'] & ~hidden(b['pos'])
        bots.append((b['pos'], b['tris'][~hidden(b['pos'][b['tris']].mean(1))], b['pos'][keep], b['dir'][keep]))
    pos, tris, where, base = [], [], [], 0
    for j, (em, p, n, subs) in enumerate(ems):
        st = [t for t, m in subs if is_skin(m)]
        if not st:
            continue
        sv = np.unique(np.vstack(st).ravel())
        remap = np.full(len(p), -1)
        remap[sv] = np.arange(len(sv)) + base
        pos.append(p[sv])
        tris.append(remap[np.vstack(st)])
        where.append((j, sv))
        base += len(sv)
    if not pos:
        return np.zeros(0)
    before = np.vstack(pos)
    tris = np.vstack(tris)
    used = np.unique(tris.ravel())
    y0, y1 = float(skel.pos(20)[1]), float(skel.pos(21)[1])
    f = np.clip((y1 - before[:, 1]) / (y1 - y0), 0.0, 1.0)
    f = f * f * (3 - 2 * f)
    out = before.copy()
    for r in range(rounds):
        u = around_spine(out, skel)
        need = np.zeros(len(out))
        for bpos, btris, bv, bu in bots:
            lo, hi = bpos[:, 1].min() - reach, bpos[:, 1].max() + reach
            cand = np.nonzero((f > 0) & (out[:, 1] > lo) & (out[:, 1] < hi))[0]
            tf, sf, tb, sb = line_hits(out[cand], u[cand], bpos, btris, reach, reach)
            inside = sf > 0
            n_in = np.where(inside, margin - np.nan_to_num(tf), 0.0)
            n_out = np.where(~inside & (sb > 0), margin - np.nan_to_num(tb), 0.0)
            need[cand] = np.maximum(need[cand], np.maximum(np.maximum(n_in, n_out), 0.0))
            tf, sf, tb, sb, kf, kb, wf, wb = line_hits(bv, bu, out, tris, reach, reach, which=True)
            through = sf > 0
            short = ~through & (sb > 0) & (-np.nan_to_num(tb) < margin)
            for sel, k, w, amount in ((through, kf, wf, tf + margin), (short, kb, wb, margin + tb)):
                corner_push(need, tris[k[sel]], w[sel], amount[sel])
        need *= f
        if not (need > 1e-3).any():
            break
        spread_push(out, used, need, -u)
    k = 0
    for j, sv in where:
        ems[j][1][sv] = out[k:k + len(sv)]
        k += len(sv)
    return np.linalg.norm(out - before, axis=1)


EVERY_SPINE = ('Hips', 'Spine', 'Spine1', 'Neck', 'Head')
SKIN_UNDER_CLOTH = 0.3
SEAM_KEEP = 2.0


EVERY_ARM = ('Arm', 'Forearm', 'Hand')


def every_around(ems):
    """-> f(points) = level directions away from EVERY's spine (the polyline of its EVERY_SPINE joints, EVERY space), and past the shoulder joints away from its arm bones, as around_body in NLPP space."""
    pts = {}
    for em in ems:
        for i, b in enumerate(em.bones):
            n = b.split('/')[-1]
            if n in EVERY_SPINE or any(n == s + a for s in ('Left', 'Right') for a in EVERY_ARM):
                pts[n] = em.joint[i]
    axis = np.array([pts[n] for n in EVERY_SPINE if n in pts])
    o = np.argsort(axis[:, 1])
    segs = []
    for side in ('Left', 'Right'):
        j = [pts.get(side + a) for a in EVERY_ARM]
        segs += [(a, b) for a, b in zip(j, j[1:]) if a is not None and b is not None]
    xs = min((abs(pts[s + 'Arm'][0]) for s in ('Left', 'Right') if s + 'Arm' in pts), default=None)

    def f(p):
        d = p - np.stack([np.interp(p[:, 1], axis[o, 1], axis[o, 0]), p[:, 1],
                          np.interp(p[:, 1], axis[o, 1], axis[o, 2])], 1)
        d[:, 1] = 0.0
        d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
        if segs and xs is not None:
            arm = np.abs(p[:, 0]) > xs
            if arm.any():
                d[arm] = away_from_segments(p[arm], segs)
        return d
    if segs and xs is not None:
        f.limb = lambda p: np.abs(p[:, 0]) > xs
    return f


LIMB_REACH = 1.5


def skin_over_cloth(ems, is_skin, P, N, around, reach_f=12.0, reach_b=4.0, tol=0.05):
    cp, cn, ct, sv, base = [], [], [], [], 0
    for k, (em, pos, nrm, subs) in enumerate(ems):
        c = [t for t, m in subs if not is_skin(m)]
        s = [t for t, m in subs if is_skin(m)]
        if c:
            ct.append(np.vstack(c) + base)
        if s:
            sv += [(k, int(v)) for v in np.unique(np.vstack(s).ravel())]
        cp.append(P[k]), cn.append(N[k])
        base += len(P[k])
    if not ct or not sv:
        return sv, np.zeros(len(sv), bool), np.zeros(len(sv)), np.zeros(len(sv), bool), np.zeros(len(sv))
    cpos, cnrm, ctris = np.vstack(cp), np.vstack(cn), np.vstack(ct)
    lining = np.einsum('nd,nd->n', cnrm, around(cpos)) < -0.2
    ctris = ctris[~lining[ctris].all(1)]
    sp = np.array([P[k][v] for k, v in sv])
    tf, sf, tb, sb = line_hits(sp, around(sp), cpos, ctris, reach_f, reach_b)
    limb = getattr(around, 'limb', None)
    arm = limb(sp) if limb else np.zeros(len(sp), bool)
    if arm.any():
        r = line_hits(sp[arm], around(sp[arm]), cpos, ctris, reach_f, LIMB_REACH)
        for a, b in zip((tf, sf, tb, sb), r):
            a[arm] = b
    under = sf > 0
    over = ~under & (sb > 0) & (np.nan_to_num(tb) < -tol)
    return sv, over, -np.nan_to_num(tb), under, np.nan_to_num(tf)


def keep_skin_under_cloth(ems, is_skin, skel, margin=SKIN_UNDER_CLOTH, rounds=8, neck=None):
    from scipy.spatial import cKDTree
    sv, ev, _, _, _ = skin_over_cloth(ems, is_skin, [e[0].pos for e in ems], [e[0].normal for e in ems],
                                      every_around([e[0] for e in ems]))
    if not sv:
        return 0, np.zeros(0), 0, 0
    P = [e[1] for e in ems]
    _, now, _, _, _ = skin_over_cloth(ems, is_skin, P, [e[2] for e in ems], body_around(skel))
    todo = now & ~ev
    if not todo.any():
        return 0, np.zeros(len(sv)), 0, int((now & ev).sum())
    k_of = np.array([k for k, v in sv])
    v_of = np.array([v for k, v in sv])
    before = np.array([P[k][v] for k, v in sv])
    seams = np.array([P[k][v] for k in range(len(ems)) for v in getattr(ems[k][0], 'seams', [])]).reshape(-1, 3)
    fade = np.ones(len(sv))
    if len(seams):
        d, _ = cKDTree(seams).query(before)
        fade = np.clip(d / SEAM_KEEP, 0.0, 1.0)
        fade = fade * fade * (3 - 2 * fade)
    if neck is not None:
        fade = fade * (1.0 - neck(before))
    out = before.copy()
    used = np.arange(len(sv))
    for r in range(rounds):
        for k, v, p in zip(k_of, v_of, out):
            P[k][v] = p
        _, over, depth, under, clear = skin_over_cloth(ems, is_skin, P, [e[2] for e in ems], body_around(skel))
        todo |= over & ~ev
        target = np.nonzero(todo)[0]
        need = np.zeros(len(sv))
        need[target] = np.where(over[target], depth[target] + margin,
                                np.where(under[target] & (clear[target] < margin), margin - clear[target], 0.0))
        need *= fade
        if not (need > 1e-3).any():
            break
        step = out.copy()
        spread_push(step, used, need, -around_body(out, skel))
        out += (step - out) * fade[:, None]
    for k, v, p in zip(k_of, v_of, out):
        P[k][v] = p
    _, over, _, _, _ = skin_over_cloth(ems, is_skin, P, [e[2] for e in ems], body_around(skel))
    return int(todo.sum()), np.linalg.norm(out - before, axis=1), int((over & todo).sum()), int((over & ev).sum())


def own_skin_over_cloth(ents, girl):
    from scipy.spatial import cKDTree
    part = NlppPart(ents)
    comb = [len(m.chunk('COMB')) for m in part.mats]
    ems = []
    for k, (pos, tris, uv, ids, w, mat) in enumerate(part.triangles()):
        ems.append([None, pos, part.meshes[k].verts['nrm'].astype(float), [(tris, 'skin' if comb[mat] != 24 else 'cloth')]])
    sv, over, depth, _, _ = skin_over_cloth(ems, lambda m: m == 'skin', [e[1] for e in ems], [e[2] for e in ems],
                                           body_around(part.skel))
    if over.any():
        seam = np.vstack([face_neck_seam(girl)[0]] + [s_[0] for s_ in hand_wrist_seams(girl)])
        d, _ = cKDTree(seam).query(np.array([ems[k][1][v] for k, v in sv]))
        at_seam = over & (d <= SEAM_KEEP)
        over &= ~at_seam
        return int(over.sum()), round(float(depth[over].max()), 2) if over.any() else 0.0, int(at_seam.sum())
    return 0, 0.0, 0


def every_skin_over_cloth(wrapper):
    """the same for EVERY's own mesh of the prefab (EVERY space and spine) -> (vertices over, deepest cm)."""
    ev = load_every(wrapper)
    ems = []
    for me in ev['meshes']:
        em = EveryMesh(me)
        ems.append([em, em.pos, em.normal, [(t[:, ::-1].copy(), m) for t, m in em.subs]])
    sv, over, depth, _, _ = skin_over_cloth(ems, lambda m: '999_base' in m, [e[1] for e in ems], [e[2] for e in ems],
                                           every_around([e[0] for e in ems]))
    return int(over.sum()), round(float(depth[over].max()), 2) if over.any() else 0.0


NECK_FIT_MARGIN = 3.0
NECK_SHARE_FULL = 0.5
NECK_FIT_RELAX = 300


def neck_share(em):
    """each vertex's EVERY skin weight on joints of the neck and head groups."""
    ng = np.isin(em.group[em.bone], [GROUPS.index('Neck'), GROUPS.index('Head')])
    return (em.weight * ng).sum(1)


def _around(pts, c):
    """angle of points (n, 3) around the vertical axis through c = (x, z)."""
    return np.arctan2(pts[:, 0] - c[0], pts[:, 2] - c[1])


def _along_ring(ang_ring, vals, ang):
    """vals given at the ring's angles, linearly interpolated at the angles `ang` (wrapping round)."""
    o = np.argsort(ang_ring)
    a, v = ang_ring[o], vals[o]
    a = np.concatenate([a[-1:] - 2 * np.pi, a, a[:1] + 2 * np.pi])
    v = np.concatenate([v[-1:], v, v[:1]])
    return np.interp(ang, a, v)


def fit_neck_ring(ems, girl, skel, falloff, iters=3, log=print):
    """the neck of the garment moved onto her face seam before the fit."""
    seam = face_neck_seam(girl)
    sp, c = seam[0], seam[4]
    ang_s = _around(sp, c)
    neck_y = skel.pos(32)[1]
    found = None
    for j, (em, pos, nrm, subs) in enumerate(ems):
        for tris, mat in subs:
            if '999_base' in mat and pos[np.unique(tris.ravel()), 1].max() > neck_y:
                L = max(boundary_loops(pos, tris), key=lambda L_: em.pos[L_, 1].mean())
                if found is None or em.pos[L, 1].mean() > ems[found[0]][0].pos[found[1], 1].mean():
                    found = (j, L)
    if found is None:
        return None
    share = [neck_share(e[0]) for e in ems]
    LB, tB = load_calib(girl).affine('Neck')
    R = ems[found[0]][0].pos[found[1]] @ LB.T + tB
    R0 = ems[found[0]][1][found[1]].copy()

    def seam_at(ang):
        a = np.concatenate([ang_s[-1:] - 2 * np.pi, ang_s, ang_s[:1] + 2 * np.pi])
        P = np.concatenate([sp[-1:], sp, sp[:1]])
        k = np.clip(np.searchsorted(a, ang) - 1, 0, len(a) - 2)
        t = ((ang - a[k]) / np.maximum(a[k + 1] - a[k], 1e-9))[:, None]
        return (1 - t) * P[k] + t * P[k + 1]
    Lm, tv = np.eye(3), np.zeros(3)
    one = np.ones(len(R))
    for _ in range(iters):
        cur = R @ Lm.T + tv
        S = seam_at(_around(cur, cur[:, [0, 2]].mean(0)))
        sx, tx = np.linalg.lstsq(np.stack([R[:, 0], one], 1), S[:, 0], rcond=None)[0]
        sz, tz = np.linalg.lstsq(np.stack([R[:, 2], one], 1), S[:, 2], rcond=None)[0]
        kx, kz, ty = np.linalg.lstsq(np.stack([R[:, 0], R[:, 2], one], 1), S[:, 1] - R[:, 1], rcond=None)[0]
        Lm = np.array([[sx, 0, 0], [kx, 1, kz], [0, 0, sz]])
        tv = np.array([tx, ty, tz])
    after = R @ Lm.T + tv
    S = seam_at(_around(after, after[:, [0, 2]].mean(0)))
    resid = np.linalg.norm(after - S, axis=1)
    rc = R0[:, [0, 2]].mean(0)
    ang_r = _around(R0, rc)
    rad_r = np.hypot(R0[:, 0] - rc[0], R0[:, 2] - rc[1])
    Lt = Lm @ LB
    tt = Lm @ tB + tv
    moved = 0
    for ent, s in zip(ems, share):
        em, pos, nrm, subs = ent
        ang = _around(pos, rc)
        below = _along_ring(ang_r, R0[:, 1], ang) - pos[:, 1]
        out = np.hypot(pos[:, 0] - rc[0], pos[:, 2] - rc[1]) - _along_ring(ang_r, rad_r, ang) - NECK_FIT_MARGIN
        d = np.hypot(np.maximum(below, 0), np.maximum(out, 0))
        f = np.maximum(np.clip(1 - d / falloff, 0, 1), np.clip(s / NECK_SHARE_FULL, 0, 1))
        f = f * f * (3 - 2 * f)
        sel = f > 0
        if not sel.any():
            continue
        T = em.pos @ Lt.T + tt
        disp = (1 - f)[:, None] * (pos - T)
        tris = np.vstack([t for t, m in subs])
        A, grp = welded_adjacency(em.pos, tris)
        band = sel & (f < 1)
        if band.any():
            ng = grp.max() + 1
            g = np.zeros((ng, 3))
            np.add.at(g, grp, disp)
            g /= np.maximum(np.bincount(grp, minlength=ng), 1)[:, None]
            free = np.zeros(ng, bool)
            free[grp[band]] = True
            free[grp[~band]] = False
            for _ in range(NECK_FIT_RELAX):
                g[free] = (A @ g)[free]
            disp = g[grp]
        pos[sel] = T[sel] + disp[sel]
        carry_normals(em, pos, nrm, tris, sel)
        moved += int(sel.sum())
    move = np.linalg.norm(after - R0, axis=1)
    log('  neck fit: ring of %d moved onto the face seam (up to %.2f cm, %.2f cm left), %d vertices, falloff %.1f cm'
        % (len(R), move.max(), resid.max(), moved, falloff))
    return {'ring': len(R), 'move_cm': round(float(move.max()), 2), 'left_cm': round(float(resid.max()), 2),
            'vertices': moved, 'falloff_cm': falloff, '_ring': found}


NECK_COLLAR = False
NECK_ZONE_R = (7.0, 10.0)
NECK_ZONE_DY = (6.0, 9.0)
COLLAR_GAP = (3.0, 5.0)
COLLAR_SIGMA = 3.0
COLLAR_MIN_GAP = 0.1
NECK_SAMPLE_STEP = 0.25
NECK_SKIN_TOL = 0.2
COLLAR_INSIDE_TOL = 0.15
NECK_VIEWS = (0, 45, -45)
NECK_HIDE = 0.2
NECK_SCREEN = 0.2
NECK_TURN_DEG = 30.0


def _smooth01(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def neck_zone(girl):
    """the face seam's axis centre (x, z), its lowest y and the neck zone's weight of points (n, 3)."""
    seam = face_neck_seam(girl)[0]
    c = np.array([seam[:, 0].mean(), seam[:, 2].mean()])
    top = float(seam[:, 1].min())

    def w(p):
        r = np.hypot(p[:, 0] - c[0], p[:, 2] - c[1])
        return (_smooth01((NECK_ZONE_R[1] - r) / (NECK_ZONE_R[1] - NECK_ZONE_R[0]))
                * _smooth01((NECK_ZONE_DY[1] - (top - p[:, 1])) / (NECK_ZONE_DY[1] - NECK_ZONE_DY[0])))
    return c, top, w


def every_body_surfaces(girl):
    """EVERY's body (bind pose, NLPP handedness): its swimsuit prefab, skin and cloth."""
    out = []
    for me in load_every('v%s_01_002_prefab' % girl)['meshes']:
        em = EveryMesh(me)
        out += [(em.pos, t[:, ::-1], em.normal, None, None) for t, m in em.subs]
    return out


def every_neck_ring(girl):
    """EVERY's face seam: the top open loop of the skin of EVERY's swimsuit prefab -> (centre (x, z), lowest y)."""
    for me in load_every('v%s_01_002_prefab' % girl)['meshes']:
        em = EveryMesh(me)
        for t, m in em.subs:
            if '999_base' in m:
                L = max(boundary_loops(em.pos, t), key=lambda L_: em.pos[L_, 1].mean())
                return np.array([em.pos[L, 0].mean(), em.pos[L, 2].mean()]), float(em.pos[L, 1].min())
    raise ValueError('no skin in v%s_01_002_prefab' % girl)


def body_offset(surfs, top):
    """-> f(points) = (signed distance from the surface, > 0 outside; the surface normal there), from samples NECK_SAMPLE_STEP apart within NECK_ZONE_DY[1] + 6 cm below `top`."""
    from scipy.spatial import cKDTree
    pts, nrm, _, _ = surface_samples(surfs, step=NECK_SAMPLE_STEP, weights=False)
    keep = pts[:, 1] > top - NECK_ZONE_DY[1] - 6.0
    pts, nrm = pts[keep], nrm[keep]
    tree = cKDTree(pts)

    def f(p):
        _, i = tree.query(p)
        return np.einsum('nd,nd->n', p - pts[i], nrm[i]), nrm[i]
    return f


CHAIN_JOINTS = (('LeftShoulder', 22), ('RightShoulder', 34), ('LeftArm', 23), ('RightArm', 35))
CHAIN_UP = (0.3, 0.7)
CHAIN_MESHES = ()
CHAIN_ROUNDS = 4


def fit_chain(ems, girl, skel, log=print):
    """a necklace lying on her chest and shoulders (the EVERY meshes CHAIN_MESHES), instead of the neck fits."""
    from scipy.spatial import cKDTree
    sel = [j for j, e in enumerate(ems) if e[0].name in CHAIN_MESHES]
    missing = set(CHAIN_MESHES) - {ems[j][0].name for j in sel}
    if missing:
        raise SystemExit('--chain: no mesh %s in the part' % sorted(missing))
    joint = {}
    for em, pos, nrm, subs in ems:
        for i, b in enumerate(em.bones):
            joint[b.split('/')[-1]] = em.joint[i]
    off = np.zeros(3)
    off[1] = float(skel.pos(GROUP_MAIN['Neck'])[1]) - joint['Neck'][1]
    off[2] = float(np.mean([float(skel.pos(b)[2]) - joint[n][2] for n, b in CHAIN_JOINTS]))
    c, top, zone = neck_zone(girl)
    her = body_offset(body_surfaces(girl), top)
    ce, top_e = every_neck_ring(girl)
    every = body_offset(every_body_surfaces(girl), top_e)
    for j in sel:
        em, pos, nrm, subs = ems[j]
        pos[:] = em.pos + off
        nrm[:] = em.normal
        em.chain = True
    P0 = np.vstack([ems[j][1] for j in sel])
    P = P0.copy()
    s_e, _ = every(np.vstack([ems[j][0].pos for j in sel]))
    tree = cKDTree(P0)
    G = [(np.asarray(lst), None) for lst in tree.query_ball_point(P0, 3 * COLLAR_SIGMA)]
    G = [(lst, np.exp(-0.5 * (np.linalg.norm(P0[lst] - P0[k], axis=1) / COLLAR_SIGMA) ** 2)) for k, (lst, _) in enumerate(G)]
    for _ in range(CHAIN_ROUNDS):
        s_n, n = her(P)
        w = _smooth01((n[:, 1] - CHAIN_UP[0]) / (CHAIN_UP[1] - CHAIN_UP[0]))[:, None]
        u = w * np.array([0.0, 1.0, 0.0]) + (1.0 - w) * n
        u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-9)
        D = ((s_e - s_n) / np.maximum(np.einsum('nd,nd->n', u, n), 0.2))[:, None] * u
        P += np.array([(g[:, None] * D[lst]).sum(0) / g.sum() for lst, g in G])
    Ds = P - P0
    o = 0
    for j in sel:
        em, pos, nrm, subs = ems[j]
        pos += Ds[o:o + len(pos)]
        em.collar_gap = (np.arange(len(pos)), np.maximum(her(pos)[0], np.minimum(s_e[o:o + len(pos)], COLLAR_MIN_GAP)))
        o += len(pos)
        carry_normals(em, pos, nrm, np.vstack([t for t, m in subs]), np.ones(len(pos), bool))
    ln = np.linalg.norm(Ds, axis=1)
    log('  chain: %d vertices of %s moved by %s cm (her neck and shoulder joints off EVERY\'s), then to EVERY\'s '
        'gap off her body (max %.2f cm)' % (len(P), ', '.join(CHAIN_MESHES), np.round(off, 1).tolist(), float(ln.max())))
    return {'vertices': len(P), 'offset_cm': np.round(off, 2).tolist(), 'gap_move_cm': round(float(ln.max()), 2)}


CHAIN_STATIONS = 12


def chain_report(ems, girl, skel):
    sel = [e for e in ems if getattr(e[0], 'chain', False)]
    joint = {}
    for em, pos, nrm, subs in sel:
        for i, b in enumerate(em.bones):
            joint[b.split('/')[-1]] = em.joint[i]
    c, top, _ = neck_zone(girl)
    ce, top_e = every_neck_ring(girl)
    sides = [(np.vstack([e[0].pos for e in sel]), ce, np.mean([joint[n][1] for n, b in CHAIN_JOINTS[:2]]),
              body_offset(every_body_surfaces(girl), top_e)),
             (np.vstack([e[1] for e in sel]), c, np.mean([float(skel.pos(b)[1]) for n, b in CHAIN_JOINTS[:2]]),
              body_offset(body_surfaces(girl), top))]
    angles = [-180 + k * 360 // CHAIN_STATIONS for k in range(CHAIN_STATIONS)]
    out = {'stations': angles, 'size': {}}
    for name, (P, axis, clav, body) in zip(('every', 'ours'), sides):
        dx, dz = P[:, 0] - axis[0], P[:, 2] - axis[1]
        th, r, gap = np.degrees(np.arctan2(dx, dz)), np.hypot(dx, dz), body(P)[0]
        rows = {'height': [], 'axis': [], 'gap': []}
        for a in angles:
            m = np.abs((th - a + 180) % 360 - 180) < 180 / CHAIN_STATIONS
            rows['height'].append(round(float(P[m, 1].mean() - clav), 1) if m.any() else None)
            rows['axis'].append(round(float(r[m].mean()), 1) if m.any() else None)
            rows['gap'].append(round(float(np.median(gap[m])), 1) if m.any() else None)
        out[name] = rows
        out['size'][name] = [round(float(np.ptp(P[:, k])), 2) for k in (0, 2, 1)]
    return out


def fit_neck_collar(ems, girl, log=print):
    """her own neck under EVERY's collar, instead of fit_neck_ring."""
    from scipy.spatial import cKDTree
    c, top, zone = neck_zone(girl)
    her = body_offset(body_surfaces(girl), top)
    ce, top_e = every_neck_ring(girl)
    every = body_offset(every_body_surfaces(girl), top_e)
    is_skin = lambda m: '999_base' in m
    skin_mv, n_skin = 0.0, 0
    Z = []
    for j, (em, pos, nrm, subs) in enumerate(ems):
        sv = np.unique(np.concatenate([t.ravel() for t, m in subs if is_skin(m)] or [np.zeros(0, int)]))
        cv = np.unique(np.concatenate([t.ravel() for t, m in subs if not is_skin(m)] or [np.zeros(0, int)]))
        cv = np.setdiff1d(cv, sv)
        if len(sv):
            w = zone(pos[sv])
            s, n = her(pos[sv])
            d = (w * s)[:, None] * n
            pos[sv] -= d
            n_skin += int((w > 0).sum())
            skin_mv = max(skin_mv, float(np.linalg.norm(d, axis=1).max()))
        if len(cv) and not getattr(em, 'chain', False):
            w = zone(pos[cv])
            if (w > 0).any():
                Z.append((j, cv[w > 0], w[w > 0]))
    n_cl, cl_mv = 0, 0.0
    if Z:
        P = np.vstack([ems[j][1][cv] for j, cv, w in Z])
        Q0 = np.vstack([ems[j][0].pos[cv] for j, cv, w in Z])
        W = np.concatenate([w for j, cv, w in Z])
        s_n, n = her(P)
        s_e, _ = every(Q0)
        f = W * _smooth01((COLLAR_GAP[1] - s_e) / (COLLAR_GAP[1] - COLLAR_GAP[0]))
        D = (f * (s_e - s_n))[:, None] * n
        tree = cKDTree(P)
        Ds = np.zeros_like(D)
        for k, lst in enumerate(tree.query_ball_point(P, 3 * COLLAR_SIGMA)):
            lst = np.asarray(lst)
            g = np.exp(-0.5 * (np.linalg.norm(P[lst] - P[k], axis=1) / COLLAR_SIGMA) ** 2)
            Ds[k] = (g[:, None] * D[lst]).sum(0) / g.sum()
        o = 0
        for j, cv, w in Z:
            ems[j][1][cv] += Ds[o:o + len(cv)]
            ems[j][0].collar_gap = (cv, np.maximum(her(ems[j][1][cv])[0],
                                                   np.minimum(s_e[o:o + len(cv)], COLLAR_MIN_GAP)))
            o += len(cv)
        ln = np.linalg.norm(Ds, axis=1)
        n_cl, cl_mv = int((ln > 1e-3).sum()), float(ln.max())
    for em, pos, nrm, subs in ems:
        tris = np.vstack([t for t, m in subs])
        sel = np.zeros(len(pos), bool)
        sel[np.unique(tris.ravel())] = True
        sel &= zone(pos) > 0
        if sel.any():
            carry_normals(em, pos, nrm, tris, sel)
    log('  neck: %d own skin vertices put on her neck (max %.2f cm), %d cloth vertices moved to EVERY\'s gap off '
        'her body (max %.2f cm)' % (n_skin, skin_mv, n_cl, cl_mv))
    return {'skin': n_skin, 'skin_cm': round(skin_mv, 2), 'collar': n_cl, 'collar_cm': round(cl_mv, 2)}


def finish_neck_collar(ems, girl, log=print):
    from scipy.spatial import cKDTree
    c, top, zone = neck_zone(girl)
    her = body_offset(body_surfaces(girl), top)
    is_skin = lambda m: '999_base' in m
    skin_mv, n_skin = 0.0, 0
    P, ID, WS, where = [], [], [], []
    for j, (em, pos, nrm, subs) in enumerate(ems):
        sv_all = np.unique(np.concatenate([t.ravel() for t, m in subs if is_skin(m)] or [np.zeros(0, int)]))
        sv = sv_all
        if len(sv):
            seams = list(getattr(em, 'seams', []))
            if seams:
                d, _ = cKDTree(pos[seams]).query(pos[sv])
                sv = sv[d > 1e-3]
        if len(sv):
            w = zone(pos[sv])
            s, n = her(pos[sv])
            d = (w * s)[:, None] * n
            pos[sv] -= d
            n_skin += int((np.linalg.norm(d, axis=1) > 1e-3).sum())
            skin_mv = max(skin_mv, float(np.linalg.norm(d, axis=1).max()))
            tris = np.vstack([t for t, m in subs])
            sel = np.zeros(len(pos), bool)
            sel[sv[w > 0]] = True
            carry_normals(em, pos, nrm, tris, sel)
        cv = np.setdiff1d(np.unique(np.concatenate([t.ravel() for t, m in subs if not is_skin(m)]
                                                   or [np.zeros(0, int)])), sv_all)
        if len(cv) and hasattr(em, 'nlpp_weights'):
            ids, ws = em.nlpp_weights
            P.append(pos[cv]), ID.append(ids[cv]), WS.append(ws[cv]), where.append((j, cv))
    n_out, out_mv = 0, 0.0
    lift_cv = [(j, em.collar_gap) for j, (em, pos, nrm, subs) in enumerate(ems) if hasattr(em, 'collar_gap')]
    if lift_cv:
        Pl = np.vstack([ems[j][1][cv] for j, (cv, s0) in lift_cv])
        s_n, n = her(Pl)
        need = np.maximum(0.0, np.minimum(np.concatenate([s0 for j, (cv, s0) in lift_cv]), COLLAR_MIN_GAP) - s_n)
        act = np.nonzero(need > 1e-3)[0]
        if len(act):
            tree = cKDTree(Pl[act])
            M = np.zeros(len(Pl))
            Dir = np.zeros((len(Pl), 3))
            for k, lst in enumerate(tree.query_ball_point(Pl, 3 * COLLAR_SIGMA)):
                if not lst:
                    continue
                a_ = act[np.asarray(lst)]
                g = np.exp(-0.5 * (np.linalg.norm(Pl[a_] - Pl[k], axis=1) / COLLAR_SIGMA) ** 2) * need[a_]
                M[k] = g.max()
                Dir[k] = (g[:, None] * n[a_]).sum(0)
            Dir /= np.maximum(np.linalg.norm(Dir, axis=1, keepdims=True), 1e-12)
            o = 0
            for j, (cv, s0) in lift_cv:
                em, pos, nrm, subs = ems[j]
                pos[cv] += (M[o:o + len(cv)])[:, None] * Dir[o:o + len(cv)]
                sel = np.zeros(len(pos), bool)
                sel[cv[M[o:o + len(cv)] > 1e-3]] = True
                if sel.any():
                    carry_normals(em, pos, nrm, np.vstack([t for t, m in subs]), sel)
                o += len(cv)
            n_out, out_mv = int((M > 1e-3).sum()), float(M.max())
    n_w = 0
    if P:
        P, ID, WS = np.vstack(P), np.vstack(ID), np.vstack(WS)
        z = zone(P)
        act = np.nonzero(z > 0)[0]
        if len(act):
            bones = np.unique(ID[WS > 0])
            col = np.minimum(np.searchsorted(bones, ID), len(bones) - 1)
            D = np.zeros((len(P), len(bones)))
            for k in range(4):
                np.add.at(D, (np.arange(len(P)), col[:, k]), np.where(WS[:, k] > 0, WS[:, k], 0.0))
            tree = cKDTree(P)
            new = D.copy()
            for k, lst in zip(act, tree.query_ball_point(P[act], 3 * COLLAR_SIGMA)):
                lst = np.asarray(lst)
                g = np.exp(-0.5 * (np.linalg.norm(P[lst] - P[k], axis=1) / COLLAR_SIGMA) ** 2)
                new[k] = (1 - z[k]) * D[k] + z[k] * (g[:, None] * D[lst]).sum(0) / g.sum()
            top4 = np.argsort(-new[act], axis=1)[:, :4]
            w4 = np.take_along_axis(new[act], top4, 1)
            w4 /= np.maximum(w4.sum(1, keepdims=True), 1e-9)
            ID[act], WS[act] = bones[top4], w4
            n_w = len(act)
            o = 0
            for j, cv in where:
                em = ems[j][0]
                ids, ws = em.nlpp_weights
                ids, ws = ids.copy(), ws.copy()
                ids[cv], ws[cv] = ID[o:o + len(cv)], WS[o:o + len(cv)]
                em.nlpp_weights = (ids, ws)
                o += len(cv)
    log('  neck: %d own skin vertices back on her neck after the seam snap (max %.2f cm); %d collar vertices back '
        'out to their gap off her body (max %.2f cm); %d collar vertices on blurred weights'
        % (n_skin, skin_mv, n_out, out_mv, n_w))
    return {'skin_back': n_skin, 'skin_back_cm': round(skin_mv, 2), 'collar_out': n_out,
            'collar_out_cm': round(out_mv, 2), 'collar_weights': n_w}


def _open_edge_neighbours(P0, T):
    """open edges of triangles T over positions P0 (UV-seam copies welded) -> ({welded id: [neighbour ids]}, welded id per vertex, a representative vertex per welded id)."""
    _, grp = np.unique(np.round(P0 / 1e-3).astype(np.int64), axis=0, return_inverse=True)
    grp = grp.ravel()
    e = np.sort(grp[np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])], axis=1)
    ue, cnt = np.unique(e, axis=0, return_counts=True)
    rep = np.zeros(grp.max() + 1, int)
    rep[grp[::-1]] = np.arange(len(grp))[::-1]
    nb = {}
    for a, b in ue[cnt == 1]:
        nb.setdefault(a, []).append(b)
        nb.setdefault(b, []).append(a)
    return nb, grp, rep


def neck_report(ems, girl):
    c, top, zone = neck_zone(girl)
    her = body_offset(body_surfaces(girl), top)
    is_skin = lambda m: '999_base' in m
    P0s, P1s, Ts, Ss, off = [], [], [], [], 0
    for em, pos, nrm, subs in ems:
        n = len(em.pos)
        for t, m in subs:
            t = t[(t < n).all(1)] + off
            (Ss if is_skin(m) else Ts).append(t)
        P0s.append(em.pos)
        P1s.append(pos[:n])
        off += n
    P0, P1 = np.vstack(P0s), np.vstack(P1s)
    T = np.vstack(Ts) if Ts else np.zeros((0, 3), int)
    S = np.vstack(Ss) if Ss else np.zeros((0, 3), int)
    out = {}
    sv = np.unique(S.ravel())
    sv = sv[zone(P1[sv]) > 0.99]
    out['skin_off_cm'] = round(float(np.abs(her(P1[sv])[0]).max()), 2) if len(sv) else 0.0
    missing = 0
    for em, pos, nrm, subs in ems:
        n = len(em.pos)
        have = {tuple(sorted(t)) for tt, m in subs if is_skin(m) for t in tt.tolist()}
        for tt, m in em.subs:
            if not is_skin(m):
                continue
            for t in tt.tolist():
                if tuple(sorted(t)) in have:
                    continue
                q = pos[t]
                if zone(q.mean(0)[None])[0] > 0.5 and np.linalg.norm(np.cross(q[1] - q[0], q[2] - q[0])) > 1e-6:
                    missing += 1
    out['skin_missing'] = missing
    cv = np.setdiff1d(np.unique(T.ravel()), np.unique(S.ravel()))
    cv = cv[zone(P1[cv]) > 0.5]
    shown, over, seen = [], [], np.zeros(len(cv), bool)
    for yaw in NECK_VIEWS:
        a = np.radians(yaw)
        dv = np.array([np.sin(a), 0.0, np.cos(a)])
        d = np.tile(dv, (len(cv), 1))
        offs = [np.zeros(3)] + [NECK_SCREEN * q for q in (np.array([np.cos(a), 0.0, -np.sin(a)]), np.array([0.0, 1.0, 0.0]))
                                for q in (q, -q)]
        hid = {}
        for k, P in enumerate((P0, P1)):
            for nm, X in (('skin', S), ('cloth', T)):
                h = [np.isfinite(line_hits(P[cv] + NECK_HIDE * d + o, d, P, X, 40.0, 0.0, min_cos=0.0)[0]) if len(X)
                     else np.zeros(len(cv), bool) for o in (offs if nm == 'skin' else offs[:1])]
                hid[k, nm] = h[0]
                hid[k, nm, 'all'] = np.all(h, 0)
                hid[k, nm, 'any'] = np.any(h, 0)
        seen_e = ~hid[0, 'skin'] & ~hid[0, 'cloth']
        seen_n = ~hid[1, 'skin'] & ~hid[1, 'cloth']
        seen |= seen_e | seen_n
        shown.append(int((seen_n & ~hid[1, 'skin', 'any'] & hid[0, 'skin', 'all'] & ~hid[0, 'cloth']).sum()))
        over.append(int((seen_e & ~hid[0, 'skin', 'any'] & hid[1, 'skin', 'all']).sum()))
    out['collar_shown'] = shown
    out['neck_over_collar'] = over
    s = her(P1[cv])[0] if len(cv) else np.zeros(0)
    ce, top_e = every_neck_ring(girl)
    s_e = body_offset(every_body_surfaces(girl), top_e)(P0[cv])[0] if len(cv) else np.zeros(0)
    ins = (s < np.minimum(s_e, 0.0) - COLLAR_INSIDE_TOL) & seen
    out['cloth_inside'] = [int(ins.sum()), round(float(-s[ins].min()), 2) if ins.any() else 0.0]
    seen_v = set(cv[seen].tolist())
    nb, grp, rep = _open_edge_neighbours(P0, T) if len(T) else ({}, None, None)
    turns, worst = 0, 0.0
    for g, ns in nb.items():
        if len(ns) != 2:
            continue
        v, a_, b_ = rep[g], rep[ns[0]], rep[ns[1]]
        if v not in seen_v:
            continue
        ang = []
        for P in (P0, P1):
            e1, e2 = P[v] - P[a_], P[b_] - P[v]
            cs = np.dot(e1, e2) / max(np.linalg.norm(e1) * np.linalg.norm(e2), 1e-12)
            ang.append(np.degrees(np.arccos(np.clip(cs, -1.0, 1.0))))
        worst = max(worst, ang[1] - ang[0])
        turns += int(ang[1] - ang[0] > NECK_TURN_DEG)
    out['edge_turns'] = turns
    out['edge_turn_worst_deg'] = round(float(worst), 1)
    out['ok'] = bool(out['skin_off_cm'] <= NECK_SKIN_TOL and missing == 0 and out['cloth_inside'][0] == 0
                     and shown[0] == 0 and not any(over) and turns == 0)
    return out


UNTANGLE_GROW = 2
UNTANGLE_ROUNDS = 10
UNTANGLE_RELAX = 200


def turned_over(em, pos, tris):
    """triangles whose orientation at pos is reversed against the same triangle in EVERY."""
    a = np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]])
    b = np.cross(em.pos[tris[:, 1]] - em.pos[tris[:, 0]], em.pos[tris[:, 2]] - em.pos[tris[:, 0]])
    return np.einsum('ij,ij->i', a, b) < 0


def carry_normals(em, pos, nrm, tris, sel):
    def vertex_normals(p):
        fn = np.cross(p[tris[:, 1]] - p[tris[:, 0]], p[tris[:, 2]] - p[tris[:, 0]])
        g = np.zeros((len(p), 3))
        for k in range(3):
            np.add.at(g, tris[:, k], fn)
        return (g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-12))[sel]
    a, b = vertex_normals(em.pos), vertex_normals(pos)
    v, c = np.cross(a, b), np.einsum('ij,ij->i', a, b)
    n = em.normal[sel]
    r = n + np.cross(v, n) + np.cross(v, np.cross(v, n)) / np.maximum(1 + c, 1e-6)[:, None]
    nrm[sel] = r / np.maximum(np.linalg.norm(r, axis=1, keepdims=True), 1e-9)


def untangle(ems, ref=None, log=print):
    """cloth triangles turned over against EVERY, untangled."""
    before = after = moved = 0
    for j, (em, pos, nrm, subs) in enumerate(ems):
        base = em.pos if ref is None else ref[j]
        ct = [t for t, m in subs if '999_base' not in m]
        if not ct:
            continue
        tris = np.vstack(ct)
        bad = turned_over(em, pos, tris)
        before += int(bad.sum())
        if not bad.any():
            continue
        A, grp = welded_adjacency(em.pos, tris)
        ng = grp.max() + 1
        off = np.zeros((ng, 3))
        np.add.at(off, grp, pos - base)
        off /= np.maximum(np.bincount(grp, minlength=ng), 1)[:, None]
        region = np.zeros(ng, bool)
        for _ in range(UNTANGLE_ROUNDS):
            region[grp[tris[bad]].ravel()] = True
            for _ in range(UNTANGLE_GROW):
                region |= (A @ region.astype(float)) > 0
            for _ in range(UNTANGLE_RELAX):
                off[region] = (A @ off)[region]
            sel = region[grp]
            new = pos.copy()
            new[sel] = base[sel] + off[grp[sel]]
            bad = turned_over(em, new, tris)
            if not bad.any():
                break
        pos[sel] = new[sel]
        carry_normals(em, pos, nrm, tris, sel)
        after += int(bad.sum())
        moved += int(sel.sum())
    log('  untangle: %d turned-over triangles -> %d, %d vertices moved' % (before, after, moved))
    return {'turned_over': before, 'left': after, 'vertices': moved}


def fit_on_body(ems, girl, template, skel, log=print, extra_body=(), hem_overlap=0.0, thigh_follow=0.0,
                neck_ring=None):
    """tops: [em, pos, nrm, subs] entries (pos updated in place) -> info dict."""
    is_skin = lambda m: '999_base' in m
    marks = girl_marks(girl)
    cloth_src = surface_samples(part_surfaces(template, cloth=True))
    skin_src = surface_samples(body_surfaces(girl, cloth=False))
    body_s = body_surfaces(girl)
    low = min(float(e[1][:, 1].min()) for e in ems)
    if low < marks['crotch']:
        body_s = body_s + leg_surfaces(girl)
    bpts, bnrm, _, _ = surface_samples(body_s, weights=False)
    info = {}
    skin_pts = []
    for ent in ems:
        em, pos, nrm, subs = ent
        cv = np.unique(np.concatenate([t.ravel() for t, m in subs if not is_skin(m)] or [np.zeros(0, int)]))
        if ARM_ONLY_SLEEVES:
            cv = cv[pos[cv, 1] > skel.pos(20)[1]]
        if KEEP_GLOVES:
            cv = cv[:0]
        if KIMONO_SLEEVES:
            cv = cv[~sleeve_vertices(em)[cv]]
        ent[1], k = shorten_sleeves(pos, skel, cv)
        if k < 1:
            info['sleeve_scale'] = round(float(k), 3)
            log('  sleeves: elbow..cuff scaled by %.3f (cuff at |x| %.1f cm)' % (k, np.abs(ent[1][cv, 0]).max()))
        ent[1], sh = recenter_cuffs(ent[1], skel, cv)
        if sh > 0:
            info['cuff_shift_cm'] = round(sh, 2)
            log('  cuffs: moved onto the wrist axis (max %.2f cm)' % sh)
        st = [t for t, m in subs if is_skin(m)]
        if st:
            sv = np.unique(np.concatenate([t.ravel() for t in st]))
            skin_pts.append((ent[1][sv], nrm[sv]))
    own = (np.vstack([p for p, n in skin_pts]), np.vstack([n for p, n in skin_pts])) if skin_pts else None
    skin_pts += [(p, n) for p, n in extra_body]
    body = (np.vstack([bpts] + [p for p, n in skin_pts]), np.vstack([bnrm] + [n for p, n in skin_pts]))
    added = lengthen_hem(ems, is_skin, overlap=hem_overlap) if hem_overlap else 0.0
    if added > 0:
        info['hem_lengthened_cm'] = round(added, 2)
        log('  hem: the top lengthened by %.1f cm to overlap the skirt\'s waistband' % added)
    orig = [(e[1].copy(), e[2].copy()) for e in ems]
    moved = 0
    order = sorted(range(len(ems)), key=lambda j: float(ems[j][1][:, 1].min()))
    layers = None
    for j in order:
        em, pos, nrm, subs = ems[j]
        ct = [t for t, m in subs if not is_skin(m)]
        if ct and not getattr(em, 'chain', False):
            new, n = push_out(pos, np.vstack(ct), body, margin=own_skin_margin(pos, own))
            if LAYER_GAPS and layers is not None:
                new, n2 = push_out(new, np.vstack(ct), layers, margin=LAYER_GAPS_MARGIN)
                n += n2
            cv = np.unique(np.concatenate([t.ravel() for t in ct]))
            pos[cv] = new[cv]
            moved += n
            if LAYER_GAPS:
                layers = (pos[cv].copy(), nrm[cv].copy()) if layers is None else (
                    np.vstack([layers[0], pos[cv]]), np.vstack([layers[1], nrm[cv]]))
            else:
                body = (np.vstack([body[0], pos[cv]]), np.vstack([body[1], nrm[cv]]))
    n_lift = keep_cloth_layers(ems, orig, is_skin)
    if n_lift:
        info['layer_lift'] = n_lift
        log('  layers: %d cloth vertices lifted to keep their gap over the piece below' % n_lift)
    kind = template_kind(template, girl)
    is_top = kind == 1
    if kind == 0:
        d, y_band, n_cut = clear_legs(ems, is_skin, girl, skel)
        mv = d > 1e-3
        if mv.any():
            info['cleared_over_legs'] = [int(mv.sum()), round(float(d.max()) * 10, 1), round(float(d[mv].mean()) * 10, 1)]
            info['clear_band'] = [round(y_band, 2), n_cut]
            log('  hem: %d cloth vertices moved to >= %.1f cm outside all her legs parts (max %.1f mm, mean %.1f mm); '
                'nothing above y %.1f (cut there: %d vertices)' % ((info['cleared_over_legs'][0], ONE_PIECE_OVER_LEGS_MARGIN)
                                                                    + tuple(info['cleared_over_legs'][1:]) + (y_band, n_cut)))
        if SPLIT_LEGS:
            n_sp = split_legs(ems, marks)
            info['split_legs'] = n_sp
            log('  legs: %d vertices added on the cloth\'s edges at x = +-%.1f cm below her crotch' % (n_sp, SPLIT_LEGS_X))
    if is_top:
        d, y_band, n_cut = clear_bottoms(ems, is_skin, girl, skel)
        mv = d > 1e-3
        if mv.any():
            info['clear_band'] = [round(y_band, 2), n_cut]
            log('  hem: nothing moved above y %.1f (cut there: %d vertices)' % (y_band, n_cut))
        n_clear = int(mv.sum())
        info['cleared_over_bottoms'] = [n_clear, round(float(d.max()) * 10, 1) if n_clear else 0.0,
                                        round(float(d[mv].mean()) * 10, 1) if n_clear else 0.0]
        log('  hem: %d cloth vertices moved to >= %.1f cm outside all her bottoms (max %.1f mm, mean %.1f mm)'
            % ((n_clear, TOP_OVER_BOTTOMS_MARGIN) + tuple(info['cleared_over_bottoms'][1:])))
        s0 = [e[1].copy() for e in ems]
        skin_onto_body(ems, is_skin, girl, skel)
        skin_under_bottoms(ems, is_skin, girl, skel)
        d = np.concatenate([np.linalg.norm(e[1] - p0, axis=1) for e, p0 in zip(ems, s0)])
        mv = d > 1e-3
        if mv.any():
            info['skin_under_bottoms'] = [int(mv.sum()), round(float(d.max()) * 10, 1), round(float(d[mv].mean()) * 10, 1)]
            log('  skin: %d own skin vertices moved onto her body and %.1f cm inside all her bottoms (max %.1f mm, '
                'mean %.1f mm)' % ((info['skin_under_bottoms'][0], SKIN_UNDER_BOTTOMS) + tuple(info['skin_under_bottoms'][1:])))
    from scipy.spatial import cKDTree
    cloth_tree = cKDTree(cloth_src[0])
    for ent in ems:
        em, pos, nrm, subs = ent
        ids = np.zeros((len(pos), 4), int)
        ws = np.zeros((len(pos), 4))
        for skin, src in ((False, cloth_src), (True, skin_src)):
            tl = [t for t, m in subs if is_skin(m) == skin]
            if not tl:
                continue
            tris = np.vstack(tl)
            v = np.unique(tris.ravel())
            keep = (lambda m, skin=skin: is_skin(m) == skin)
            i_, w_ = cut_weights(pos, nrm, subs, em, keep, src)
            if not skin:
                d, _ = cloth_tree.query(pos)
                t = np.clip((d - CLOTH_REACH) / CLOTH_BLEND, 0.0, 1.0)
                if ARM_SKIN_WEIGHTS:
                    t[:] = 1.0
                t[(np.abs(pos[:, 0]) < skel.pos(23)[0]) | (pos[:, 1] < skel.pos(21)[1])] = 0.0
                if (t[v] > 0).any():
                    si, sw = cut_weights(pos, nrm, subs, em, keep, skin_src)
                    i_, w_ = blend_weights(i_, w_, si, sw, t)
                    info['cloth_on_skin_weights'] = int((t[v] > 0).sum())
                    log('  cloth weights: %d vertices more than %.1f cm from the template cloth take body skin weights'
                        % ((t[v] > 0).sum(), CLOTH_REACH))
            ids[v], ws[v] = i_[v], w_[v]
            if skin and pos[v, 1].max() > skel.pos(32)[1]:
                own = neck_ring[1] if neck_ring is not None and ems[neck_ring[0]] is ent else None
                p2, n2, ids, ws, ring, mv = snap_neck(pos, nrm, tris, ids, ws, face_neck_seam(girl), ring=own)
                pos[:], nrm[:] = p2, n2
                em.seams = list(ring)
                def solid(t_):
                    return t_[np.linalg.norm(np.cross(pos[t_[:, 1]] - pos[t_[:, 0]], pos[t_[:, 2]] - pos[t_[:, 0]]), axis=1) > 1e-6]
                fixed = [(pos[ring], face_seam_colour(girl))]
                for seam in hand_wrist_seams(girl):
                    sx = seam[0][:, 0].mean()
                    near_l = [L for L in boundary_loops(pos, tris) if abs(pos[L, 0].mean() - sx) < 2.0]
                    if not near_l or len(near_l[0]) < len(seam[0]):
                        continue
                    p2, n2, ids, ws, wring, wmv = snap_neck(pos, nrm, tris, ids, ws, seam, falloff=2.0, ring=near_l[0])
                    pos[:], nrm[:] = p2, n2
                    em.seams = em.seams + list(wring)
                    info.setdefault('wrist_snap_cm', []).append(round(wmv, 2))
                    fixed.append((pos[wring], hand_wrist_colour(girl)))
                    log('  wrist (x %+.0f): %d skin vertices snapped onto the hand seam (max move %.2f cm)' % (sx, len(wring), wmv))
                ent[3] = subs = [(solid(t_) if is_skin(m_) else t_, m_) for t_, m_ in subs]
                info['neck_ring'] = len(ring)
                ent[3] = subs
                info['_skin_paint'] = (em.uv, np.vstack([t_ for t_, m_ in subs if is_skin(m_)]), pos.copy(), fixed)
                info['neck_snap_cm'] = round(mv, 2)
                log('  neck: %d top-edge skin vertices snapped onto the face seam (max move %.2f cm)' % (len(ring), mv))
        em.nlpp_weights = (ids, ws)
    n_hem = bind_hem_to_waist(ems, is_skin, chest_y=float(skel.pos(21)[1]))
    if n_hem:
        info['hem_on_skirt_weights'] = n_hem
        log('  hem: %d top vertices above the skirt rim take the skirt\'s weights' % n_hem)
    n_st = strip_chain_from_tops(ems, is_skin, marks)
    if n_st:
        info['top_chain_weights_removed'] = n_st
        log('  tops: %d vertices off the skirt chain (to the hips)' % n_st)
    n_rm = remap_skirt_weights(ems, is_skin, template, marks)
    if n_rm:
        info['skirt_weights_remapped'] = n_rm
        log('  skirt: %d vertices take the template skirt weights by relative height' % n_rm)
    n_pin = pin_skirt_under_top(ems, is_skin, marks)
    if n_pin:
        info['skirt_pinned_under_top'] = n_pin
        log('  skirt: %d vertices under the top stay on the hips' % n_pin)
    n_th = skirt_thigh_follow(ems, is_skin, skel, thigh_follow)
    if n_th:
        info['skirt_thigh_follow'] = [thigh_follow, n_th]
        log('  skirt: %d vertices follow the thighs (up to %.2f at the hem)' % (n_th, thigh_follow))
    if SKIRT_WEIGHTS is not None:
        n_sw = skirt_weights_from(ems, is_skin, SKIRT_WEIGHTS, marks, girl)
        info['skirt_weights'] = [SKIRT_WEIGHTS, n_sw]
        log('  skirt: %d cloth vertices below her crotch take the weights of NLPP part %d' % (n_sw, SKIRT_WEIGHTS))
    n_lf, n_lf_full = leg_follow(ems, is_skin, girl, marks)
    if n_lf:
        info['leg_follow'] = [n_lf, n_lf_full]
        log('  legs: %d cloth vertices near her legs take the legs\' weights (%d fully)' % (n_lf, n_lf_full))
    if FREE_CLOTH:
        n_fw = smooth_free_weights(ems, is_skin)
        if n_fw:
            info['free_weights'] = n_fw
            log('  free cloth: %d cloth vertices on weights blurred over %.0f cm' % (n_fw, FREE_SIGMA))
    if SPLIT_LEGS:
        n_slw = split_legs_weights(ems)
        log('  legs: %d split vertices on the weights of their own side\'s edge end' % n_slw)
    n_cull = cull_skin_under_waistband(ems, is_skin, marks)
    if n_cull:
        info['skin_culled_under_waistband'] = n_cull
        log('  skin: %d triangles of the own skin culled under the skirt waistband' % n_cull)
    if any(getattr(e[0], 'added', None) for e in ems):
        orig = [(grow_vertices(p0, e[0]), grow_vertices(n0, e[0])) for (p0, n0), e in zip(orig, ems)]
    n_back = keep_under_skin(ems, orig, is_skin, marks)
    if n_back:
        info['kept_under_skin'] = n_back
        log('  layers: %d cloth vertices kept under the part\'s own skin, as in EVERY' % n_back)
    if KIMONO_SLEEVES:
        n_sl = kimono_sleeve_weights(ems, is_skin, skel)
        info['kimono_sleeve_vertices'] = n_sl
        log('  sleeves: %d cloth vertices on the kimono sleeve chains' % n_sl)
    info['pushed_vertices'] = moved
    log('  push-out: %d cloth vertices moved to >= %.1f cm outside the body' % (moved, FIT_MARGIN))
    return info


def split_groups(tris, ids, ws, table_index, limit=MAX_PALETTE):
    """partition triangles so each group uses at most `limit` bones."""
    tri_bones = [set(int(b) for k in range(4) for vtx in t for b in [ids[vtx, k]] if ws[vtx, k] > 0) for t in tris]
    order = sorted(range(len(tris)), key=lambda i: (min(tri_bones[i]) if tri_bones[i] else 0, len(tri_bones[i])))
    groups = []
    for i in order:
        bs = tri_bones[i]
        for g in groups:
            if len(g[1] | bs) <= limit:
                g[0].append(i)
                g[1].update(bs)
                break
        else:
            groups.append(([i], set(bs)))
    out = []
    for tl, bs in groups:
        pal = sorted(bs, key=lambda b: table_index[b])
        run, verts = [], set()
        for i in tl:
            new = set(int(v) for v in tris[i]) - verts
            if run and (len(verts) + len(new) > MAX_GROUP_VERTS or 3 * (len(run) + 1) > MAX_GROUP_INDICES):
                out.append((np.array(run), pal))
                run, verts = [], set()
                new = set(int(v) for v in tris[i])
            run.append(i)
            verts |= new
        out.append((np.array(run), pal))
    return out


def build_mesh(pos, nrm, uv, ids, ws, tris, table, material):
    """one SMES mesh from per-vertex arrays (bone ids are global) and triangles."""
    parts, _ = nlpp_parts()
    tindex = {b: i for i, b in enumerate(table)}
    verts = []
    groups = []
    base = 0
    for tsel, bones in split_groups(tris, ids, ws, tindex):
        gt = tris[tsel]
        used, inv = np.unique(gt.ravel(), return_inverse=True)
        pal = {b: k for k, b in enumerate(bones)}
        v = np.zeros(len(used), parts.VERTEX)
        v['pos'] = pos[used]
        v['nrm'] = nrm[used]
        v['tan'] = (0.0, 1.0, 0.0)
        v['uv'] = uv[used]
        for k in range(4):
            w = ws[used, k]
            v['idx'][:, k] = [pal[b] if x > 0 else 0 for b, x in zip(ids[used, k], w)]
            v['w'][:, k] = w
        verts.append(v)
        groups.append(parts.Group([tindex[b] for b in bones], inv.reshape(-1) + base))
        base += len(used)
    allv = np.concatenate(verts)
    if len(allv) > 0xFFFF:
        raise ValueError('mesh too large: %d vertices' % len(allv))
    return parts.Mesh(allv, groups, material)


def tone_gamma(im, gamma):
    """RGB tone curve out = in ** gamma (0..1), alpha kept: gamma < 1 lifts the darks and keeps white white."""
    from PIL import Image
    if not gamma or gamma == 1.0:
        return im
    lut = [int(round(255.0 * (i / 255.0) ** gamma)) for i in range(256)]
    im = im.convert('RGBA')
    r, g, b, a = im.split()
    return Image.merge('RGBA', [c.point(lut) for c in (r, g, b)] + [a])


def fit_texture(im, size):
    from PIL import Image
    return im.convert('RGBA').resize(size, Image.LANCZOS)


ATLAS_PAD = 3


def sharp_resize(im, size, amount=0.6):
    """Lanczos resize + a light unsharp mask when shrinking (EVERY's 1-2 texel piping lines stay crisp instead of smearing into the cloth colour)."""
    from PIL import Image, ImageFilter
    out = im.resize(size, Image.LANCZOS)
    if size[0] < im.width or size[1] < im.height:
        rgb = out.convert('RGB').filter(ImageFilter.UnsharpMask(radius=0.8, percent=int(100 * amount), threshold=1))
        if out.mode == 'RGBA':
            rgb.putalpha(out.getchannel('A'))
        out = rgb
    return out


def uv_charts(entries, src_size):
    """cloth (pos, uv, tris) entries sharing one texture -> charts: rectangles of the source texture in pixels (x0, y0, x1, y1), one per group of UV islands whose boxes overlap, and per chart the mean bind position of its triangles."""
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    W_, H_ = src_size
    boxes, cents, tri_isl = [], [], []
    for pos, uv, tris in entries:
        n = len(uv)
        e = np.vstack([tris[:, [0, 1]], tris[:, [1, 2]]])
        A = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n))
        nc, lab = connected_components(A, directed=False)
        tl = lab[tris[:, 0]]
        base = len(boxes)
        px = np.stack([uv[:, 0] * W_, (1.0 - uv[:, 1]) * H_], 1)
        for c in range(nc):
            sel = tl == c
            if not sel.any():
                continue
            v = np.unique(tris[sel].ravel())
            lo, hi = px[v].min(0), px[v].max(0)
            boxes.append([lo[0], lo[1], hi[0], hi[1]])
            cents.append(pos[tris[sel]].mean(1))
        order = {}
        k = base
        for c in range(nc):
            if (tl == c).any():
                order[c] = k
                k += 1
        tri_isl.append(np.array([order[c] for c in tl]))
    boxes = np.array(boxes, float)
    from PIL import Image, ImageDraw
    q = 4
    masks = []
    for (pos, uv, tris), tl in zip(entries, tri_isl):
        px = np.stack([uv[:, 0] * W_ / q, (1.0 - uv[:, 1]) * H_ / q], 1)
        for isl in np.unique(tl):
            m = Image.new('1', (W_ // q, H_ // q), 0)
            d = ImageDraw.Draw(m)
            for t in tris[tl == isl]:
                d.polygon([tuple(px[v]) for v in t], fill=1)
            masks.append((isl, np.asarray(m, bool)))
    masks = [mk for isl, mk in sorted(masks, key=lambda x: x[0])]
    n_i = len(masks)
    rows, cols = [], []
    for i in range(n_i):
        for j in range(i + 1, n_i):
            b1, b2 = boxes[i], boxes[j]
            if b1[0] <= b2[2] and b2[0] <= b1[2] and b1[1] <= b2[3] and b2[1] <= b1[3]:
                if (masks[i] & masks[j]).sum() > 4:
                    rows.append(i), cols.append(j)
    nc2, grp = connected_components(sp.coo_matrix((np.ones(len(rows)), (rows, cols)), (n_i, n_i)), directed=False)
    members = [list(np.nonzero(grp == c)[0]) for c in range(nc2)]
    cur = [[boxes[m, 0].min(), boxes[m, 1].min(), boxes[m, 2].max(), boxes[m, 3].max()] for m in members]
    ccent = [np.vstack([cents[i] for i in m]) for m in members]
    return np.array(cur), ccent, [grp[t] for t in tri_isl]


def chart_priority(cents, marks):
    x, y, z = cents[:, 0], cents[:, 1], cents[:, 2]
    front = (y > marks['hips'] + 28.3) & (np.abs(x) < 16) & (z > 0)
    cuff = np.abs(x) > marks['wrist'] - 4.9
    skirt = y < marks['hips'] + 16.3
    if (front | cuff).mean() > 0.4:
        return 1.3, 1.3
    if skirt.mean() > 0.6:
        return 1.0, 0.8
    return 1.0, 1.0


def maxrects_pack(sizes, W_, H_):
    """[(w, h)] -> [(x, y)] or None: MaxRects, best short side fit, largest area first."""
    free = [(0, 0, W_, H_)]
    out = [None] * len(sizes)
    for i in sorted(range(len(sizes)), key=lambda i: -sizes[i][0] * sizes[i][1]):
        w, h = sizes[i]
        best = None
        for fx, fy, fw, fh in free:
            if w <= fw and h <= fh:
                key = (min(fw - w, fh - h), max(fw - w, fh - h))
                if best is None or key < best[0]:
                    best = (key, fx, fy)
        if best is None:
            return None
        _, x, y = best
        out[i] = (x, y)
        nf = []
        for fx, fy, fw, fh in free:
            if x >= fx + fw or x + w <= fx or y >= fy + fh or y + h <= fy:
                nf.append((fx, fy, fw, fh))
                continue
            if x > fx:
                nf.append((fx, fy, x - fx, fh))
            if x + w < fx + fw:
                nf.append((x + w, fy, fx + fw - x - w, fh))
            if y > fy:
                nf.append((fx, fy, fw, y - fy))
            if y + h < fy + fh:
                nf.append((fx, y + h, fw, fy + fh - y - h))
        free = [a for a in nf if not any(a != b and a[0] >= b[0] and a[1] >= b[1] and a[0] + a[2] <= b[0] + b[2]
                                         and a[1] + a[3] <= b[1] + b[3] for b in nf)]
    return out


def shelf_pack(sizes, W_, H_):
    """[(w, h)] -> [(x, y)] or None (shelves, tallest first)."""
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i][1])
    out = [None] * len(sizes)
    x = y = shelf = 0
    for i in order:
        w, h = sizes[i]
        if w > W_:
            return None
        if x + w > W_:
            y += shelf
            x = shelf = 0
        if y + h > H_:
            return None
        out[i] = (x, y)
        x += w
        shelf = max(shelf, h)
    return out


def repack_atlas(entries, src, size, marks, pad=ATLAS_PAD, log=print):
    from PIL import Image
    from scipy.ndimage import distance_transform_edt
    src = src.convert('RGBA')
    W_, H_ = size
    charts, cents, tri_chart = uv_charts(entries, src.size)
    wts = np.array([chart_priority(c, marks) for c in cents])
    dims = np.stack([charts[:, 2] - charts[:, 0], charts[:, 3] - charts[:, 1]], 1) + 2
    lo, hi = 0.05, 2.0
    best = None
    for _ in range(30):
        k = (lo + hi) / 2
        sizes = [(int(np.ceil(d[0] * k * w[0])) + 2 * pad, int(np.ceil(d[1] * k * w[1])) + 2 * pad) for d, w in zip(dims, wts)]
        pl = maxrects_pack(sizes, W_, H_) or shelf_pack(sizes, W_, H_)
        if pl is None:
            hi = k
        else:
            lo, best = k, (k, sizes, pl)
    k, sizes, pl = best
    out = Image.new('RGBA', size, (0, 0, 0, 0))
    filled = np.zeros((H_, W_), bool)
    tgt = []
    for c, ((x0, y0, x1, y1), (tw, th), (px, py)) in enumerate(zip(charts, sizes, pl)):
        sx0, sy0 = max(0, int(np.floor(x0)) - 1), max(0, int(np.floor(y0)) - 1)
        sx1, sy1 = min(src.width, int(np.ceil(x1)) + 1), min(src.height, int(np.ceil(y1)) + 1)
        iw, ih = tw - 2 * pad, th - 2 * pad
        crop = src.crop((sx0, sy0, sx1, sy1))
        piece = sharp_resize(crop, (max(1, iw), max(1, ih)))
        out.paste(piece, (px + pad, py + pad))
        filled[py + pad:py + pad + ih, px + pad:px + pad + iw] = True
        tgt.append((sx0, sy0, sx1, sy1, px + pad, py + pad, iw, ih))
    a = np.asarray(out).copy()
    _, (iy, ix) = distance_transform_edt(~filled, return_indices=True)
    a[~filled] = a[iy[~filled], ix[~filled]]
    out = Image.fromarray(a, 'RGBA')
    new_uvs = []
    for (pos, uv, tris), tc in zip(entries, tri_chart):
        nu = uv.copy()
        vc = np.full(len(uv), -1)
        vc[tris.ravel()] = np.repeat(tc, 3)
        for v in np.nonzero(vc >= 0)[0]:
            sx0, sy0, sx1, sy1, ox, oy, iw, ih = tgt[vc[v]]
            px_ = uv[v, 0] * src.width
            py_ = (1.0 - uv[v, 1]) * src.height
            tx = ox + (px_ - sx0) / (sx1 - sx0) * iw
            ty = oy + (py_ - sy0) / (sy1 - sy0) * ih
            nu[v] = (tx / W_, 1.0 - ty / H_)
        new_uvs.append(nu)
    used = sum(s[0] * s[1] for s in sizes) / float(W_ * H_)
    info = dict(charts=len(charts), scale=round(k, 3), plain_scale=round(W_ / src.width, 3),
                density_gain=round(k / (W_ / src.width), 3), atlas_fill=round(used, 3))
    log('  atlas: %d charts repacked, %.2fx the plain downscale\'s texel density (%.0f %% of %dx%d used)'
        % (len(charts), info['density_gain'], 100 * used, W_, H_))
    return out, new_uvs, info


def encode_tex_p(im, fmt, mip=2):
    """TEX bytes (mip levels concatenated) with the perceptual ETC1 encoder etc1p (never worse than tex3ds per block under its luma-weighted error)."""
    parts, _ = nlpp_parts()
    if fmt != 12:
        return parts.encode_tex(im, fmt, mip)
    import etc1p
    from PIL import Image
    out = b''
    cur = im.convert('RGB')
    for lv in range(mip):
        if lv:
            cur = im.convert('RGB').resize((im.width >> lv, im.height >> lv), Image.LANCZOS)
        out += etc1p.encode(np.asarray(cur))
    want = parts.tex_size(im.width, im.height, mip, fmt)
    if len(out) != want:
        raise ValueError('etc1p: %d bytes, expected %d' % (len(out), want))
    return out


def variant_targets(template, look=8):
    """entry numbers of the template's pack that its colour-variant records replace: the records right after it without an MDL whose index.yaml tex_change names template << 16 | entry."""
    parts, unpack_img = nlpp_parts()
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    out = set()
    for rec in range(template + 1, template + 1 + look):
        try:
            p, ents = parts.read_part(img, rec)
        except Exception:
            break
        if any(t == 'MDL ' for t, n, d in ents):
            break
        for t, n, d in ents:
            if n == 'index.yaml':
                y = parts.seri_read(d)
                tc = y.get(p['strtab'], 'tex_change')
                for item in (tc[2] if tc else []):
                    mem = {parts.s_at(p['strtab'], k): v for k, ty, v in item[1]}
                    f = mem.get('filename')
                    if isinstance(f, int) and f >> 16 == template:
                        out.add(f & 0xffff)
    return out


SLEEVE_NEAR_WRIST = 2.0


def template_candidates(wrapper, girl=None):
    """her NLPP parts that can carry a converted EVERY top (category 02) or one-piece (01), best first."""
    import arm_leaf
    import new_parts
    parts, unpack_img = nlpp_parts()
    girl = girl or wrapper[1]
    cat = wrapper[3:5]
    if cat not in ('01', '02'):
        raise SystemExit('templates: one-pieces (01) and tops (02) only, not %s' % wrapper)
    marks = girl_marks(girl)
    rf = load_calib(girl)
    ys, xs = [], []
    for me in load_every(wrapper)['meshes']:
        em = EveryMesh(me)
        pos = rf.apply(em)
        for tris, mat in em.subs:
            if '999_base' not in mat:
                v = np.unique(tris.ravel())
                ys.append(pos[v, 1].min())
                xs.append(np.abs(pos[v, 0]).max())
    hem, sleeve = float(min(ys)), float(max(xs))
    gi = new_parts.GIRLS.index(girl)
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    rows = new_parts.fsp_rows(img, gi)
    img.f.close()
    by_rec = {}
    for pid, rec in parts.part_table().items():
        by_rec.setdefault(rec, []).append(pid)
    new_asset = {fn: arm_leaf.run(fn, [0x7fff0001]) for fn in new_parts.ASSET_SWITCHES.values()}
    out = []
    for rec, name in sorted(record_names().items()):
        if not re.match(r'%s_%s_\d{3}$' % (girl, cat), name):
            continue
        pids = [pid for pid in sorted(by_rec.get(rec, [])) if pid < 996
                and [w for w, fn in new_parts.CLASSIFIERS.items() if arm_leaf.run(fn, [pid, gi])] == ['top']
                and len([r for c, r in rows if struct.unpack_from('<h', r)[0] == pid and r[6] == 0]) == 1]
        if not pids or any(arm_leaf.run(fn, [rec << 16 | 1]) != v for fn, v in new_asset.items()):
            continue
        p, ents = read_part_cached(rec)
        part = NlppPart(ents)
        mdl = parts.seri_read(next(d for t, n, d in ents if t == 'MDL '))
        yamls = [n for t, n, d in ents if t == 'YAML' and n != 'index.yaml']
        if 1373 not in mdl.get(p['strtab'], 'meshname')[2]:
            continue
        if yamls != ([] if cat == '02' else ['%s_skirt.yaml' % name]):
            continue
        comb = [len(m.chunk('COMB')) for m in part.mats]
        cloth = [pos for pos, tris, uv, ids, w, mat in part.triangles() if comb[mat] == 24]
        t_hem = min(float(c[:, 1].min()) for c in cloth)
        t_sleeve = max(float(np.abs(c[:, 0]).max()) for c in cloth)
        if sleeve >= marks['wrist'] - SLEEVE_NEAR_WRIST and t_sleeve < marks['wrist']:
            continue
        if cat == '01' and t_hem < hem:
            continue
        out.append((round(abs(t_hem - hem), 2), rec, name, pids[0], round(t_hem, 1), round(t_sleeve, 1)))
    return hem, sleeve, sorted(out)


def convert(wrapper, template, girl=None, cloth_size=(512, 256), skin_size=(128, 128), log=print,
            keep=(), hem_overlap=0.0, atlas='plain', encoder='tex3ds', mag_linear=False, thigh_follow=0.0,
            cloth_gamma=1.0, neck_fit=0.0, untangle_on=False):
    """EVERY part -> a new PACK (bytes) built on the template record's pack."""
    import repack_img
    parts, _ = nlpp_parts()
    from PIL import Image
    girl = girl or wrapper[1]
    tname = record_names().get(template, '')
    if not tname.startswith(girl + '_'):
        raise SystemExit('template %d (%s) is not a part of girl %r' % (template, tname, girl))
    rf = load_calib(girl)
    ev = load_every(wrapper)
    p, ents = read_pack(template)
    st = p['strtab']
    tpart = NlppPart(ents)
    skel, table = tpart.skel, tpart.table
    names = [n for t, n, d in ents]
    tags = [t for t, n, d in ents]
    mdl_i = tags.index('MDL ')
    mdl = parts.seri_read(ents[mdl_i][2])
    tmeshname = mdl.get(st, 'meshname')[2]
    tmatname = mdl.get(st, 'matname')[2]
    comb = [len(m.chunk('COMB')) for m in tpart.mats]
    cloth_mat = next(i for i, c in enumerate(comb) if c == 24)
    skin_mat = next((tpart.meshes[k].material for k, n in enumerate(tmeshname) if n == 1373), None)
    if skin_mat is None:
        skin_mat = next((i for i, c in enumerate(comb) if c != 24), cloth_mat)
    skirt = wrapper[3:5] in ('01', '03')
    ems = []
    for me in ev['meshes']:
        em = EveryMesh(me)
        pos, nrm = rf.apply(em, normals=True)
        if SMOOTH_SKIRT_REFIT and skirt:
            pos = smooth_skirt_refit(em, pos, skel)
        if FIT_LENGTHS:
            pos, n_fit, d_fit = fit_lengths(em, pos, skel)
            if n_fit:
                log('  lengths: %d cloth vertices of %s moved to EVERY\'s place on her legs (max %.1f cm)'
                    % (n_fit, em.name, d_fit))
        subs = [(tris[:, ::-1].copy(), mat) for tris, mat in em.subs]
        if DROP_GLOVES:
            subs = drop_gloves(em, subs, log)
        ems.append([em, pos, nrm, subs])
    gloves = []
    if FIT_GLOVES:
        import glove_fit
        gloves = glove_fit.take(ems, girl, skel, lambda m: '999_base' in m)
    kept = [k for k, n in enumerate(tmeshname) if n in keep]
    if keep and not kept:
        raise SystemExit('template %d has no mesh named %s (meshname %s)' % (template, list(keep), tmeshname))
    extra_body = [(tpart.meshes[k].verts['pos'].astype(float), tpart.meshes[k].verts['nrm'].astype(float))
                  for k in kept]
    if FIT_WIDTHS:
        n_w, k_w = fit_widths(ems, girl, skel)
        log('  widths: %d cloth vertices scaled to EVERY\'s width and depth over her body (factor off 1 by up to %.2f)'
            % (n_w, k_w))
    if FREE_CLOTH:
        n_fc, d_fc, a_fc = free_cloth(ems, rf, girl, skel)
        if n_fc:
            log('  free cloth: %d cloth vertices on EVERY\'s skirt joints moved by up to %.1f cm to one map from her '
                'hips (width, height and depth factors %s)' % (n_fc, d_fc, a_fc))
    step = None if SPLIT_LEGS else close_rings(ems, girl, skel)
    if step and step['moved']:
        log('  legs: %d rings below her crotch between her legs; the rings below her crotch moved out as a shear '
            '(%d cloth vertices, max %.1f cm; %d left between them)' % (
                step['between'], step['moved'], step['max_cm'], step['left']))
    neck_info = fit_neck_ring(ems, girl, skel, neck_fit, log=log) if neck_fit else None
    chain_info = fit_chain(ems, girl, skel, log=log) if CHAIN_MESHES else None
    collar_info = fit_neck_collar(ems, girl, log=log) if NECK_COLLAR else None
    if untangle_on:
        untangle_info = untangle(ems, log=log)
        untangled = [e[1].copy() for e in ems]
    fit_info = fit_on_body(ems, girl, template, skel, log, extra_body=extra_body, hem_overlap=hem_overlap,
                           thigh_follow=thigh_follow, neck_ring=neck_info.pop('_ring') if neck_info else None)
    if neck_info and fit_info is not None:
        fit_info['neck_fit'] = neck_info
    if collar_info and fit_info is not None:
        collar_info.update(finish_neck_collar(ems, girl, log=log))
        fit_info['neck_collar'] = collar_info
    if chain_info and fit_info is not None:
        fit_info['chain'] = chain_info
    if (KIMONO_SLEEVES or SEAM_WEIGHTS) and fit_info is not None:
        fit_info['seam_weights'] = weld_seam_weights(ems, lambda m: '999_base' in m)
        log('  seams: %d cloth vertices on one place in EVERY share their weights' % fit_info['seam_weights'])
    if untangle_on and fit_info is not None:
        fit_info['untangle'] = [untangle_info, untangle(ems, ref=[grow_vertices(u, e[0]) if hasattr(e[0], 'n_orig') else u
                                                                 for u, e in zip(untangled, ems)], log=log)]
    if RIGID_PIECES:
        n_rp, n_mi = rigid_pieces(ems)
        if fit_info is not None:
            fit_info['rigid_pieces'] = n_rp
        log('  pieces: %d small cloth pieces moved as one similarity each (EVERY\'s shape), %d pressed inside out by the fit '
            'turned back' % (n_rp, n_mi))
    n_sk, d_sk, left_sk, ev_sk = keep_skin_under_cloth(ems, lambda m: '999_base' in m, skel,
                                                       neck=neck_zone(girl)[2] if NECK_COLLAR else None)
    if n_sk:
        mv = d_sk > 1e-3
        if fit_info is not None:
            fit_info['skin_under_cloth'] = {'pressed': n_sk, 'moved': int(mv.sum()), 'max_mm': round(float(d_sk.max()) * 10, 1),
                                            'left': left_sk, 'over_as_in_every': ev_sk}
        log('  skin: %d own skin vertices over the cloth (under it in EVERY) pressed %.1f cm inside it (%d moved, '
            'max %.1f mm; %d left over it, on the face / hand seams; %d over it as in EVERY)' % (
                n_sk, SKIN_UNDER_CLOTH, mv.sum(), d_sk.max() * 10, left_sk, ev_sk))
    shape = shape_report(ems, skel)
    if shape and fit_info is not None:
        fit_info['shape'] = shape
        log('  shape: %d cloth triangles; locally %.1f%% changed in area by over 25%%, %.1f%% stretched over 1.5x one way '
            '(99th percentile %.2f); %d notches on the edges at her neck' % (
                shape['triangles'], 100 * shape['area_off_25pct'], 100 * shape['aniso_over_1_5'], shape['aniso_p99'],
                shape['neck_edge_notches']))
        if 'blend' in shape:
            b = shape['blend']
            log('  shape, blend band of free cloth: %d triangles; %.1f%% changed in area by over 25%%, %.1f%% stretched '
                'over 1.5x one way (99th percentile %.2f)' % (
                    b['triangles'], 100 * b['area_off_25pct'], 100 * b['aniso_over_1_5'], b['aniso_p99']))
    prop = proportion_report(ems, girl, skel)
    if fit_info is not None:
        fit_info['proportions'] = prop
    log("  proportions: %d of %d levels off EVERY's width or depth over the body by over %d%% (worst %+.1f%% at level %.2f; "
        "%d levels of free cloth left out); %d of %d small pieces off EVERY's aspect by over %d%%%s" % (
            prop['levels_failed'], prop['levels'], round(100 * PROP_TOL), 100 * prop['worst_level'][0],
            prop['worst_level'][1] or 0, prop['levels_free'], prop['pieces_failed'], prop['pieces'], round(100 * PROP_TOL),
            ''.join(' [%+.0f%% at %s, %.0f cm]' % (100 * d, c, sz) for d, c, sz in prop['worst_pieces'][:3])))
    rings = ring_report(ems, girl, skel, step)
    if rings['tube']:
        if fit_info is not None:
            fit_info['rings'] = rings
        log('  rings: lowest point per direction off EVERY\'s by up to %s cm (at %d degrees, mean %s); %d of %d rings '
            'below her crotch not outside her legs in every direction -> %s' % (
                rings['lowest_off_cm'], rings['lowest_off_at_deg'], rings['lowest_off_mean_cm'], rings['gap_rings'],
                rings['rings'],
                'ok' if rings['ok'] else 'FAILS'))
    free = free_report(ems, rf, girl, skel)
    if fit_info is not None:
        fit_info['free'] = free
    if free['free']:
        log('  free cloth: %d vertices; outline off EVERY\'s under the one map by up to %+.1f cm (at %s); after the '
            'best single affine map a remainder of RMS %.2f cm, its local part RMS %.2f cm (max %.1f); that map\'s '
            'width, height, depth factors %s -> %s' % (
                free['vertices'], free['outline_off_cm'], free['outline_off_at'], free['remainder_rms_cm'],
                free['local_rms_cm'], free['local_max_cm'], free['factors'], 'ok' if free['ok'] else 'FAILS'))
    neck = neck_report(ems, girl)
    if fit_info is not None:
        fit_info['neck'] = neck
    log('  neck check: own skin up to %.2f cm off her body, %d of EVERY\'s skin triangles not drawn, %d cloth vertices '
        'inside it (max %.2f cm); collar shown where the neck hides it in EVERY %s, neck over the collar %s (views %s); '
        '%d edge turns sharper than EVERY\'s by over %d degrees (worst %+.0f) -> %s' % (
            neck['skin_off_cm'], neck['skin_missing'], neck['cloth_inside'][0], neck['cloth_inside'][1], neck['collar_shown'],
            neck['neck_over_collar'], list(NECK_VIEWS), neck['edge_turns'], NECK_TURN_DEG, neck['edge_turn_worst_deg'],
            'ok' if neck['ok'] else 'FAIL'))
    if CHAIN_MESHES and fit_info is not None:
        ch = fit_info['chain']['check'] = chain_report(ems, girl, skel)
        log('  chain check (ours / EVERY, stations %s deg): height over the clavicles %s / %s, off the neck axis %s / %s, '
            'gap off the body %s / %s; width, depth, height %s / %s cm' % (
                ch['stations'], ch['ours']['height'], ch['every']['height'], ch['ours']['axis'], ch['every']['axis'],
                ch['ours']['gap'], ch['every']['gap'], ch['size']['ours'], ch['size']['every']))
    hem = min(float(pos[np.unique(t.ravel()), 1].min()) for em, pos, nrm, subs in ems for t, m in subs
              if '999_base' not in m)
    t_hem = min(float(pos[:, 1].min()) for pos, tris, nrm, ids, w in part_surfaces(template, cloth=True))
    fit_info['hem'] = {'converted': round(hem, 1), 'template': round(t_hem, 1)}
    if wrapper[3:5] == '01' and hem > t_hem + 0.5:
        log('  note: the one-piece ends at y %.1f, %.1f cm above the slot\'s hem (%.1f)' % (hem, hem - t_hem, t_hem))
    by_mat = {}
    for em, pos, nrm, subs in ems:
        if fit_info is None:
            ids, ws = bone_weights(em, pos, skel, skirt)
        else:
            ids, ws = em.nlpp_weights
        for tris, mat in subs:
            by_mat.setdefault(mat, []).append((pos, nrm, em.uv, ids, ws, tris))
    for mat, *piece in glove_fit.finish(gloves, ems, girl, lambda m: '999_base' in m, log=log) if gloves else ():
        by_mat[mat].append(tuple(piece))
    mats_order = sorted(by_mat, key=lambda m: ('999_base' in m, m))
    cloth_names = [m for m in mats_order if '999_base' not in m]
    if len(cloth_names) != 1:
        log('note: %d cloth materials %s; all use the first texture slot' % (len(cloth_names), cloth_names))
    atlas_img, atlas_info = None, None
    if atlas == 'repack' and cloth_names:
        ents_ = [(m, k) for m in cloth_names for k in range(len(by_mat[m]))]
        src_tex = tone_gamma(every_texture(cloth_names[0]), cloth_gamma)
        atlas_img, nuvs, atlas_info = repack_atlas([(by_mat[m][k][0], by_mat[m][k][2], by_mat[m][k][5]) for m, k in ents_],
                                                   src_tex, cloth_size, girl_marks(girl), log=log)
        for (m, k), nu in zip(ents_, nuvs):
            pos_, nrm_, uv_, ids_, ws_, tris_ = by_mat[m][k]
            by_mat[m][k] = (pos_, nrm_, nu, ids_, ws_, tris_)
    texi_idx = [i for i, t in enumerate(tags) if t == 'TEXI']
    targets = variant_targets(template)
    n_tx = max([4, len(texi_idx)] + [e - 1 for e in targets])
    free = [e for e in range(2, n_tx + 2) if e not in targets]
    while len(free) < 2:
        n_tx += 1
        free.append(n_tx + 1)
    cloth_e, skin_e = free[0], free[1]
    ttexi = list(mdl.get(st, 'texi')[2])
    keep_slots = {}
    for k in kept:
        for ti in tpart.mats[tpart.meshes[k].material].texi():
            e_src = ttexi[ti]
            if e_src not in keep_slots:
                n_tx += 1
                keep_slots[e_src] = n_tx + 1
    cloth_tex = tone_gamma(every_texture(cloth_names[0]), cloth_gamma) if cloth_names else None
    skin_tex = every_texture(next((m for m in mats_order if m.endswith('_02_999_base')), 'v%s_02_999_base' % wrapper[1]))
    if cloth_tex is None:
        raise SystemExit('cloth texture %s not in the cache' % cloth_names)
    alpha = cloth_tex.getchannel('A').getextrema()[0] < 250
    cfmt = 13 if alpha else 12
    new_mats = []
    m0 = parts.Material(list(tpart.mats[cloth_mat].chunks))
    m0.set_texi(0, cloth_e - 2)
    if alpha:
        m0.set_chunk('STAT', alpha_test_stat(m0.chunk('STAT')))
    if mag_linear:
        tu = bytearray(m0.chunk('TEXU'))
        for u in range(struct.unpack_from('<I', tu, 0)[0]):
            tu[4 + 20 * u + 9] = 1
        m0.set_chunk('TEXU', bytes(tu))
    new_mats.append(m0)
    m1 = parts.Material(list(tpart.mats[skin_mat].chunks))
    m1.set_texi(0, skin_e - 2)
    new_mats.append(m1)
    meshes, meshname = [], []
    stats = []
    for mat in mats_order:
        is_skin = '999_base' in mat
        for pos, nrm, uv, ids, ws, tris in by_mat[mat]:
            used = np.unique(tris.ravel())
            remap = -np.ones(len(pos), int)
            remap[used] = np.arange(len(used))
            mesh = build_mesh(pos[used], nrm[used], uv[used], ids[used], ws[used], remap[tris], table,
                              1 if is_skin else 0)
            meshes.append(mesh)
            meshname.append(1373 if is_skin else 438)
            stats.append((mat, len(mesh.verts), len(tris), [len(g.boni) for g in mesh.groups]))
    keep_matnames = []
    for k in kept:
        tm_i = tpart.meshes[k].material
        m_ = parts.Material(list(tpart.mats[tm_i].chunks))
        for unit, ti in enumerate(tpart.mats[tm_i].texi()):
            m_.set_texi(unit, keep_slots[ttexi[ti]] - 2)
        new_mats.append(m_)
        keep_matnames.append(tmatname[tm_i])
        tm = tpart.meshes[k]
        meshes.append(parts.Mesh(tm.verts.copy(), tm.groups, len(new_mats) - 1, tm.box))
        meshname.append(tmeshname[k])
        stats.append(('template mesh %d (kept)' % tmeshname[k], len(tm.verts),
                      sum(len(g.idx) for g in tm.groups) // 3, [len(g.boni) for g in tm.groups]))
    for s in stats:
        log('  mesh %-26s %5d verts %5d tris, groups %s' % s)
    smes = parts.write_smes(meshes, table)
    smat = parts.write_smat(new_mats)
    placeholder = (Image.new('RGBA', (32, 32), (128, 128, 128, 255)), 12)
    skin_img = fit_texture(skin_tex, skin_size) if skin_tex is not None else \
        Image.new('RGBA', (64, 64), tuple(int(round(c)) for c in body_skin_colour(girl)) + (255,))
    paint = fit_info.pop('_skin_paint', None) if fit_info else None
    if paint is not None:
        skin_img, share = paint_skin(skin_size, *paint, girl)
        fit_info['skin_paint'] = {'from_swimsuit': round(share, 3)}
        log('  skin texture painted from her swimsuit\'s skin (%.0f%% of its texels), face / hand seam colours '
            'at the rings' % (100 * share))
    slots = {e: placeholder for e in range(2, n_tx + 2)}
    slots[cloth_e] = (atlas_img if atlas_img is not None else fit_texture(cloth_tex, cloth_size), cfmt)
    slots[skin_e] = (skin_img, 12)
    for e_src, e_new in keep_slots.items():
        s_src = parts.seri_read(ents[e_src - 1][2])
        slots[e_new] = ('raw', s_src, ents[s_src.get(st, 'tex') - 1][2])
    stem = names[texi_idx[0]].rsplit('_', 1)[0]
    tex_names = [names[e - 1] if e - 1 < len(tags) and tags[e - 1] == 'TEXI' else
                 stem + ('_sk.texi' if e == skin_e else '_x%d.texi' % e) for e in range(2, n_tx + 2)]
    others = [(t, n, d) for t, n, d in ents if t not in ('MDL ', 'TEXI', 'TEX ', 'SMES', 'SMAT', 'BONE')]
    chain = {b for top, rest in SKIRT_CHAINS.items() for b in (top,) + rest}
    kimono = {b for side in KIMONO_CHAINS.values() for ch in side for b in ch}
    used = set()
    for em, pos, nrm, subs in ems:
        ids, ws = em.nlpp_weights if fit_info is not None else bone_weights(em, pos, skel, skirt)
        used |= set(ids[ws > 0].ravel().tolist())
    on_chain, on_kimono = bool(used & chain), KIMONO_SLEEVES and bool(used & kimono)
    dropped = [n for t, n, d in others if n != 'index.yaml' and not (n.endswith('_skirt.yaml') and on_chain)
               and not (n.endswith('_kimono.yaml') and on_kimono)]
    others = [(t, n, d) for t, n, d in others if n not in dropped]
    if dropped:
        log('  physics yamls dropped: %s' % dropped)
    skirt_radii = None
    if SKIRT_PHYSICS and on_chain:
        for k, (t, n, d) in enumerate(others):
            if n.endswith('_skirt.yaml'):
                d, skirt_radii = skirt_physics(st, bytes(d), skel)
                others[k] = (t, n, d)
                log('  %s: default springs; bone radii brought within the room at rest: %s' % (n, skirt_radii))
    n_texi = list(range(2, n_tx + 2))
    n_tex = list(range(n_tx + 2, 2 * n_tx + 2))
    n_smes, n_smat, n_bone = 2 * n_tx + 2, 2 * n_tx + 3, 2 * n_tx + 4
    template_texi = parts.seri_read(ents[texi_idx[0]][2])
    texi_blobs, tex_blobs = [], []
    for k, e in enumerate(n_texi):
        if slots[e][0] == 'raw':
            s_ = slots[e][1]
            s_.set(st, 'tex', n_tex[k])
            texi_blobs.append(parts.seri_write(s_))
            tex_blobs.append(slots[e][2])
            continue
        im, fmt = slots[e]
        data = encode_tex_p(im, fmt, 2) if (encoder == 'etc1p' and e == cloth_e) else parts.encode_tex(im, fmt, 2)
        s_ = parts.Seri(list(template_texi.members))
        s_.set(st, 'w', im.width)
        s_.set(st, 'h', im.height)
        s_.set(st, 'mipmap', 2)
        s_.set(st, 'format', fmt)
        s_.set(st, 'tex', n_tex[k])
        texi_blobs.append(parts.seri_write(s_))
        tex_blobs.append(data)
    mdl.set(st, 'bone', n_bone)
    mdl.set(st, 'smes', n_smes)
    mdl.set(st, 'smat', n_smat)
    mdl.set(st, 'meshname', ('a', 'i', meshname))
    mdl.set(st, 'matname', ('a', 'i', [tmatname[cloth_mat], tmatname[skin_mat]] + keep_matnames))
    mdl.set(st, 'texi', ('a', 'i', n_texi))
    gpu = next(e['memflags'] for e in p['entries'] if e['tag'] == b'TEX ')
    mesh_flags = next(e['memflags'] for e in p['entries'] if e['tag'] == b'SMES')
    mat_flags = next(e['memflags'] for e in p['entries'] if e['tag'] == b'SMAT')
    bone_flags = next(e['memflags'] for e in p['entries'] if e['tag'] == b'BONE')
    E = repack_img.Entry
    new = [E('MDL ', names[mdl_i], parts.seri_write(mdl), 0, False)]
    new += [E('TEXI', tex_names[k], texi_blobs[k], 0, False) for k in range(n_tx)]
    new += [E('TEX ', tex_names[k], tex_blobs[k], gpu, True) for k in range(n_tx)]
    new += [E('SMES', names[tags.index('SMES')], smes, mesh_flags, True),
            E('SMAT', names[tags.index('SMAT')], smat, mat_flags, True),
            E('BONE', names[tags.index('BONE')], ents[tags.index('BONE')][2], bone_flags, True)]
    old_names = {i + 1: n for i, (t, n, d) in enumerate(ents)}
    new_numbers = {e.name: i + 1 for i, e in enumerate(new)}
    new_numbers.update({n: len(new) + 1 + k for k, (t, n, d) in enumerate(others)})
    for t, n, d in others:
        if n == 'index.yaml':
            y = parts.seri_read(d)
            mem = []
            for key, ty, val in y.members:
                if ty == 'a' and val[1] == 'i':
                    nums = [new_numbers[old_names[x]] for x in val[2] if old_names.get(x) in new_numbers]
                    if not nums:
                        continue
                    val = ('a', 'i', nums)
                mem.append((key, ty, val))
            y.members = mem
            d = parts.seri_write(y)
        new.append(E(t, n, d, 0, False))
    pk = repack_img.Pack(p['kind'], new, st, p['version'])
    built = repack_img.build_pack(pk)
    info = {'wrapper': wrapper, 'template': template, 'fit': fit_info, 'variant_entries': sorted(targets),
            'texi_entries': {'cloth': cloth_e, 'skin': skin_e}, 'skirt_chain': on_chain, 'physics_dropped': dropped, 'skirt_radii': skirt_radii,
            'meshes': stats, 'cloth_format': cfmt, 'kept_template_meshes': [tmeshname[k] for k in kept],
            'bytes': len(built[0]), 'unpacked_bytes': built[1], 'atlas': atlas_info or atlas,
            'encoder': encoder, 'mag_linear': bool(mag_linear), 'cloth_gamma': cloth_gamma}
    return built, new, info


def pack_entries(pack_bytes):
    """entries of a PACK file -> (strtab, [(tag, name, data)])."""
    import zlib
    n = struct.unpack_from('<H', pack_bytes, 6)[0]
    nameoff, stroff = struct.unpack_from('<II', pack_bytes, 8)
    out = []
    for e in range(n):
        tag, _z, rs, ro, mf, fl, ss, so = struct.unpack_from('<4s7I', pack_bytes, 0x20 + 32 * e)
        no = struct.unpack_from('<I', pack_bytes, nameoff + 4 * e)[0]
        end = pack_bytes.find(b'\0', stroff + no)
        name = pack_bytes[stroff + no:end].decode('utf-8', 'replace')
        data = zlib.decompress(pack_bytes[so:so + ss]) if fl & 1 else pack_bytes[ro:ro + rs]
        out.append((tag.decode('latin-1'), name, data))
    return pack_bytes[stroff:nameoff], out


def part_textures(strtab, ents, model=None):
    parts, _ = nlpp_parts()
    mdl = parts.seri_read(next(d for t, n, d in ents if t == 'MDL ' and (model is None or n == model + '.mdl')))
    out = []
    for ti in mdl.get(strtab, 'texi')[2]:
        s = parts.seri_read(ents[ti - 1][2])
        w, h, mip, fmt, tex = (s.get(strtab, k) for k in ('w', 'h', 'mipmap', 'format', 'tex'))
        out.append(parts.decode_tex(ents[tex - 1][2], w, h, fmt) if fmt in parts.TEXI_FORMATS else None)
    return out


def posed_triangles(strtab, ents, mot_path=None, frame=0):
    """[(pos, tris, uv, texture, None)] of every model of a pack (one for a part; seven bands for her bare legs X_04_000_00), skinned to a .mot frame (or bind pose)."""
    models = [n[:-4] for t, n, d in ents if t == 'MDL ']
    tl = []
    for model in (models if len(models) > 1 else [None]):
        part = NlppPart(ents, model)
        texs = part_textures(strtab, ents, model)
        pose = mot_pose(part.skel, mot_path, frame) if mot_path else None
        for pos, tris, uv, ids, w, mat in part.triangles():
            if pose is not None:
                pos = skin_positions(pos, ids, w, part.skel, pose)
            ti = part.mats[mat].texi()[0]
            tl.append((pos, tris, uv, texs[ti] if ti < len(texs) else None, None))
    return tl


def render_part(strtab, ents, out_png, mot_path=None, frame=0, views=('front', 'side', 'back'), size=(300, 480),
                extra=(), poses=None, cull=True, labels=None):
    from PIL import Image, ImageDraw
    poses = poses or [(mot_path, frame)]
    rows = []
    for mp, fr in poses:
        tl = []
        for st_, en_ in ((strtab, ents),) + tuple(extra):
            tl += posed_triangles(st_, en_, mp, fr)
        allp = np.vstack([t[0] for t in tl])
        box = (allp.min(0), allp.max(0))
        rows.append([raster(tl, v, size, box, cull=cull) for v in views])
    sheet = Image.new('RGB', (size[0] * len(views), size[1] * len(rows)))
    dr = ImageDraw.Draw(sheet)
    for r, ims in enumerate(rows):
        for k, im in enumerate(ims):
            sheet.paste(im, (size[0] * k, size[1] * r))
        if labels:
            dr.text((4, size[1] * r + 4), labels[r], fill=(255, 255, 255))
    sheet.save(out_png)
    return sheet


def skin_normals(nrm, ids, w, skel, pose):
    R, T = pose
    out = np.zeros_like(nrm)
    for k in range(4):
        for bid in np.unique(ids[:, k]):
            sel = (ids[:, k] == bid) & (w[:, k] > 0)
            if sel.any():
                i = skel.index[bid]
                out[sel] += w[sel, k, None] * ((nrm[sel] @ skel.R[i]) @ R[i].T)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def posed_surfaces(ents, mot_path, frame, cloth=None):
    """[(pos, tris, normals)] of a part's meshes, skinned to a .mot frame (or bind pose)."""
    part = NlppPart(ents)
    comb = [len(m.chunk('COMB')) for m in part.mats]
    pose = mot_pose(part.skel, mot_path, frame) if mot_path else None
    out = []
    for k, (pos, tris, uv, ids, w, mat) in enumerate(part.triangles()):
        if cloth is not None and (comb[mat] == 24) != cloth:
            continue
        nrm = part.meshes[k].verts['nrm'].astype(float)
        if pose is not None:
            pos, nrm = skin_positions(pos, ids, w, part.skel, pose), skin_normals(nrm, ids, w, part.skel, pose)
        out.append((pos, tris, nrm))
    return out


def _morton_order(p, cell=2.0):
    """indices of the points p in Z order over a `cell` cm grid (near points end up near each other)."""
    q = np.clip(((p - p.min(0)) / cell).astype(np.int64), 0, 1023)
    key = np.zeros(len(p), np.int64)
    for bit in range(10):
        for ax in range(3):
            key |= ((q[:, ax] >> bit) & 1) << (3 * bit + ax)
    return np.argsort(key, kind='stable')


def line_hits(orig, dirs, pos, tris, reach_f, reach_b, min_cos=0.3, chunk=64, which=False):
    """the nearest triangle crossed by each line orig + t dir (unit) in front (0 < t <= reach_f) and behind (-reach_b <= t < 0)."""
    a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    e1, e2 = b - a, c - a
    fn = np.cross(e1, e2)
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    tlo, thi = np.minimum(np.minimum(a, b), c) - 1e-6, np.maximum(np.maximum(a, b), c) + 1e-6
    res = [np.full(len(orig), np.nan) for _ in range(4)]
    tri = [np.full(len(orig), -1) for _ in range(2)]
    bary = [np.full((len(orig), 3), np.nan) for _ in range(2)]
    order = _morton_order(orig) if len(orig) else np.zeros(0, int)
    for s in range(0, len(orig), chunk):
        idx = order[s:s + chunk]
        ends = np.concatenate([orig[idx] + reach_f * dirs[idx], orig[idx] - reach_b * dirs[idx]])
        cand = np.nonzero(np.all(thi >= ends.min(0), 1) & np.all(tlo <= ends.max(0), 1))[0]
        if not len(cand):
            continue
        ca, c1, c2, cn = a[cand], e1[cand], e2[cand], fn[cand]
        o, d = orig[idx, None, :], dirs[idx, None, :]
        p = np.cross(d, c2[None])
        det = np.einsum('nkd,kd->nk', p, c1)
        ok = np.abs(det) > 1e-9
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        tv = o - ca[None]
        u = np.einsum('nkd,nkd->nk', tv, p) * inv
        q = np.cross(tv, c1[None])
        v = np.einsum('nkd,nkd->nk', d, q) * inv
        t = np.einsum('kd,nkd->nk', c2, q) * inv
        cos = np.einsum('nkd,kd->nk', np.broadcast_to(d, p.shape), cn)
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (np.abs(cos) >= min_cos)
        rows = np.arange(t.shape[0])
        for j, (lo, hi) in enumerate(((0.0, reach_f), (-reach_b, 0.0))):
            h = hit & (t > lo) & (t < hi) if j == 0 else hit & (t >= lo) & (t < hi)
            tt = np.where(h, np.abs(t), np.inf)
            k = np.argmin(tt, axis=1)
            found = np.isfinite(tt[rows, k])
            res[2 * j][idx] = np.where(found, t[rows, k], np.nan)
            res[2 * j + 1][idx] = np.where(found, np.sign(cos[rows, k]), np.nan)
            tri[j][idx] = np.where(found, cand[k], -1)
            uk, vk = u[rows, k], v[rows, k]
            bary[j][idx] = np.where(found[:, None], np.stack([1 - uk - vk, uk, vk], 1), np.nan)
    return res + tri + bary if which else res


def penetration(garment_ents, girl, poses, bottoms=None, reach_f=12.0, reach_b=4.0, tol=0.05, flip=False):
    groups = [('body', record_by_name(BODY_PARTS[0] % girl)), ('hands', record_by_name(BODY_PARTS[1] % girl))]
    if bottoms:
        groups.append(('bottoms', bottoms))
    if min(float(p[:, 1].min()) for p, t, n in posed_surfaces(garment_ents, None, 0, cloth=True)) < girl_marks(girl)['crotch']:
        groups.append(('legs', 'LEGS'))
    leg_ents = read_part_cached(record_by_name(LEG_PACK % girl))[1]
    gpart = NlppPart(garment_ents)
    lining = np.concatenate([np.einsum('nd,nd->n', n, outward(p, gpart.skel)) < -0.2
                             for p, t, n in posed_surfaces(garment_ents, None, 0, cloth=True)])
    from scipy.spatial import cKDTree
    body_rec = groups[0][1]

    def gaps(mp, fr):
        bv = np.vstack([p for p, t, n in posed_surfaces(read_part_cached(body_rec)[1], mp, fr)])
        cv = np.vstack([p for p, t, n in posed_surfaces(garment_ents, mp, fr, cloth=True)])
        return cKDTree(bv).query(cv)[0]
    gap0 = gaps(None, 0)
    near = gap0 < 6.0
    rows = []
    for mp, fr in poses:
        surf = posed_surfaces(garment_ents, mp, fr, cloth=True)
        gpos = np.vstack([p for p, t, n in surf])
        offs = np.cumsum([0] + [len(p) for p, t, n in surf])
        gtris = np.vstack([t + o for (p, t, n), o in zip(surf, offs)])
        gtris = gtris[~lining[gtris].all(1)]
        if flip:
            gtris = gtris[:, ::-1]
        row = {'pose': '%s:%d' % (os.path.basename(mp) if mp else 'rest', fr)}
        for name, rec in groups:
            if rec == 'LEGS':
                pose = mot_pose(gpart.skel, mp, fr) if mp else None
                ms = pack_models(leg_ents)
                verts = np.vstack([skin_positions(p, i_, w_, gpart.skel, pose) if pose else p for p, t, n, i_, w_, m in ms])
                vn = np.vstack([skin_normals(n, i_, w_, gpart.skel, pose) if pose else n for p, t, n, i_, w_, m in ms])
            else:
                ents = read_part_cached(rec)[1]
                ps = posed_surfaces(ents, mp, fr)
                keep = np.concatenate([np.isin(np.arange(len(p)), t) for p, t, n, i_, w_ in
                                       drop_linings(part_surfaces(rec), NlppPart(ents).skel)])
                verts = np.vstack([p for p, t, n in ps])[keep]
                vn = np.vstack([n for p, t, n in ps])[keep]
            tf, sf, tb, sb = line_hits(verts, vn, gpos, gtris, reach_f, reach_b)
            inside = sf > 0
            out = ~inside & (sb > 0) & (np.nan_to_num(tb) < -tol)
            row[name] = (int(out.sum()), int((inside | out).sum()), round(float(-tb[out].min()), 2) if out.any() else 0.0)
        dg = np.abs(gaps(mp, fr) - gap0)[near]
        row['drift'] = (round(float(np.median(dg)), 2), round(float(np.percentile(dg, 95)), 2))
        rows.append(row)
    return rows


def outer_cloth(ents, mot_path=None, frame=0, skin=False, around=None):
    part = NlppPart(ents)
    comb = [len(m.chunk('COMB')) for m in part.mats]
    pose = mot_pose(part.skel, mot_path, frame) if mot_path else None
    P, N, U, T, L, B, off = [], [], [], [], [], [], 0
    for k, (pos, tris, uv, ids, w, mat) in enumerate(part.triangles()):
        if skin is not None and (comb[mat] != 24) != skin:
            continue
        nrm = part.meshes[k].verts['nrm'].astype(float)
        L.append(np.einsum('nd,nd->n', nrm, outward(pos, part.skel)) < -0.2)
        u = (around or around_spine)(pos, part.skel)
        B.append(pos)
        if pose is not None:
            pos = skin_positions(pos, ids, w, part.skel, pose)
            nrm, u = (skin_normals(x, ids, w, part.skel, pose) for x in (nrm, u))
        P.append(pos), N.append(nrm), U.append(u), T.append(tris + off)
        off += len(pos)
    if not P:
        return None
    lining = np.concatenate(L)
    tris = np.vstack(T)
    return {'pos': np.vstack(P), 'nrm': np.vstack(N), 'dir': np.vstack(U), 'tris': tris[~lining[tris].all(1)],
            'outer': ~lining, 'bind': np.vstack(B)}


def covered_through(top, b, hidden, reach_f=12.0, reach_b=4.0, tol=0.05):
    keep = b['outer'] & ~hidden(b['bind'])
    tf, sf, tb, sb = line_hits(b['pos'][keep], b['dir'][keep], top['pos'], top['tris'], reach_f, reach_b)
    inside = sf > 0
    through = ~inside & (sb > 0) & (np.nan_to_num(tb) < -tol)
    return (int(through.sum()), int((inside | through).sum()),
            round(float(-tb[through].min()), 2) if through.any() else 0.0,
            round(float(tf[inside].min()), 2) if inside.any() else None)


def legs_cover(dress_ents, girl, mot_path=None, frame=0):
    dress = outer_cloth(dress_ents, mot_path, frame)
    hidden = in_body(girl)
    lo, hi = dress['pos'].min(0) - 1.0, dress['pos'].max(0) + 1.0
    out = []
    for p, rec in her_legs(girl):
        b = outer_cloth(read_part_cached(rec)[1], mot_path, frame, skin=None, around=around_legs)
        b['outer'] &= np.all((b['pos'] > lo) & (b['pos'] < hi), 1)
        out.append((p,) + covered_through(dress, b, hidden))
    return out


def bottoms_cover(top_ents, girl, mot_path=None, frame=0, reach_f=12.0, reach_b=4.0, tol=0.05):
    """a top over each of her stock bottoms: the bottom's outer cloth vertices that come through the top's cloth where it covers them."""
    top = outer_cloth(top_ents, mot_path, frame)
    skin = outer_cloth(top_ents, mot_path, frame, skin=True)
    hidden = in_body(girl)
    out = []
    for p, rec in her_bottoms(girl):
        b = outer_cloth(read_part_cached(rec)[1], mot_path, frame)
        row = (p,) + covered_through(top, b, hidden, reach_f, reach_b, tol)
        n_skin, d_skin = 0, 0.0
        if skin is not None:
            btris = b['tris'][~hidden(b['bind'][b['tris']].mean(1))]
            tf, sf, tb, sb = line_hits(skin['pos'], skin['dir'], b['pos'], btris, reach_f, reach_b)
            st = ~(sf > 0) & (sb > 0) & (np.nan_to_num(tb) < -tol)
            n_skin, d_skin = int(st.sum()), (round(float(-tb[st].min()), 2) if st.any() else 0.0)
        out.append(row + (n_skin, d_skin))
    return out


def package(replace, out_dir, src=None, log=print):
    """replace: {record: pack bytes}."""
    import repack_img
    src = src or repack_img.DEFAULT_IMG
    dst = os.path.join(out_dir, 'romfs', 'img.bin')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    placed = repack_img.write_img(src, dst, replace, [], log=log)
    return dst, placed


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return
    cmd, args = argv[1], argv[2:]

    def opt(name, default=None):
        for i, x in enumerate(args):
            if x == name and i + 1 < len(args):
                return args[i + 1]
        return default
    if cmd == 'dump':
        cmd_dump(args)
    elif cmd == 'calibrate' and '--smooth' in args:
        girl = args[0]
        sigma = float(opt('--smooth'))
        agree = float(opt('--agree', '0'))
        theta = calibrate_smooth(girl, sigma, agree)
        data = json.load(open(CALIB, encoding='utf-8'))
        data[girl]['smooth'] = {'sigma': sigma, 'agree': agree, 'theta': [round(float(x), 6) for x in theta]}
        json.dump(data, open(CALIB, 'w', encoding='utf-8'), indent=1)
        print('wrote', CALIB)
    elif cmd == 'calibrate':
        girl = args[0]
        cats = tuple((opt('--pairs', '02,01,03')).split(','))
        rf, per = calibrate(girl, cats, int(opt('--holdout', '4')))
        for w, r, med, p90, ho in per:
            print('  %-18s %5d  median %5.2f cm  90%% %5.2f cm %s' % (w, r, med, p90, '(held out)' if ho else ''))
        data = json.load(open(CALIB, encoding='utf-8')) if os.path.exists(CALIB) else {}
        ho = [x for x in per if x[4]]
        data[girl] = {'groups': rf.to_json(), 'pairs': len(per),
                      'held_out_median_cm': round(float(np.median([x[2] for x in ho])), 3) if ho else None}
        json.dump(data, open(CALIB, 'w', encoding='utf-8'), indent=1)
        print('wrote', CALIB)
    elif cmd == 'convert':
        wrapper = args[0]
        template = record_arg(opt('--template'))
        out = opt('--out', os.path.join(W, 'nlpp', 'outfits', '%s_as_%d.pack' % (wrapper, template)))
        cs = tuple(int(x) for x in opt('--cloth-size', '512x256').split('x'))
        ss = tuple(int(x) for x in opt('--skin-size', '128x128').split('x'))
        keep = tuple(int(x) for x in opt('--keep', '').split(',') if x)
        global ARM_ONLY_SLEEVES, KEEP_GLOVES, DROP_GLOVES, FIT_GLOVES, SMOOTH_SKIRT_REFIT, KIMONO_SLEEVES, SEAM_WEIGHTS, SKIRT_WEIGHTS
        global FIT_LENGTHS, SMOOTH_MAP, ARM_SKIN_WEIGHTS, FIT_WIDTHS, RIGID_PIECES, LAYER_GAPS, NECK_COLLAR
        SMOOTH_MAP = '--smooth-map' in args
        FIT_WIDTHS = '--fit-widths' in args
        RIGID_PIECES = '--rigid-pieces' in args
        LAYER_GAPS = '--layer-gaps' in args
        NECK_COLLAR = '--neck-collar' in args
        global CHAIN_MESHES
        CHAIN_MESHES = tuple(x for x in opt('--chain', '').split(',') if x)
        ARM_SKIN_WEIGHTS = '--arm-skin-weights' in args
        global SKIRT_WEIGHTS_FAR, SKIRT_WEIGHTS_FROM, SPLIT_LEGS, LEG_FOLLOW_FAR_OPT, LEG_FOLLOW_ABOVE_OPT
        SPLIT_LEGS = '--split-legs' in args
        LEG_FOLLOW_FAR_OPT = float(opt('--leg-follow-far')) if opt('--leg-follow-far') else None
        LEG_FOLLOW_ABOVE_OPT = float(opt('--leg-follow-above')) if opt('--leg-follow-above') else None
        SKIRT_WEIGHTS = record_arg(opt('--skirt-weights')) if opt('--skirt-weights') else None
        SKIRT_WEIGHTS_FAR = float(opt('--skirt-weights-far')) if opt('--skirt-weights-far') else None
        SKIRT_WEIGHTS_FROM = float(opt('--skirt-weights-from')) if opt('--skirt-weights-from') else None
        if SKIRT_WEIGHTS_FROM is not None and SKIRT_WEIGHTS_FROM <= LEG_FOLLOW_ABOVE:
            sys.exit('--skirt-weights-from must be over %g cm' % LEG_FOLLOW_ABOVE)
        ARM_ONLY_SLEEVES = '--arm-only-sleeves' in args
        KIMONO_SLEEVES = '--kimono-sleeves' in args
        SEAM_WEIGHTS = '--seam-weights' in args
        KEEP_GLOVES = '--keep-gloves' in args
        DROP_GLOVES = '--drop-gloves' in args
        FIT_GLOVES = '--fit-gloves' in args
        SMOOTH_SKIRT_REFIT = '--smooth-skirt-refit' in args
        FIT_LENGTHS = '--fit-lengths' in args
        global FREE_CLOTH
        FREE_CLOTH = '--free-cloth' in args
        global SKIRT_PHYSICS
        SKIRT_PHYSICS = '--skirt-physics' in args
        built, new, info = convert(wrapper, template, cloth_size=cs, skin_size=ss,
                                   keep=keep, hem_overlap=float(opt('--hem-overlap', '0')),
                                   neck_fit=float(opt('--neck-fit', '0')), untangle_on='--untangle' in args)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, 'wb').write(built[0])
        json.dump(info, open(out + '.json', 'w'), indent=1)
        print('wrote %s (%d bytes)' % (out, len(built[0])))
    elif cmd == 'templates':
        hem, sleeve, cands = template_candidates(args[0], opt('--girl'))
        print('%s: hem y %.1f, sleeves to |x| %.1f (wrist %.1f)' % (args[0], hem, sleeve, girl_marks(opt('--girl') or args[0][1])['wrist']))
        for d, rec, name, pid, t_hem, t_sleeve in cands[:int(opt('--top', '8'))]:
            print('  %5d %-10s part %3d  hem %5.1f (%4.1f cm off)  sleeves to |x| %4.1f' % (rec, name, pid, t_hem, d, t_sleeve))
    elif cmd == 'render':
        src, out_png = args[0], args[1]
        mot_path = opt('--mot')
        frame = int(opt('--frame', '0'))
        poses = None
        if opt('--poses'):
            poses = []
            for spec in opt('--poses').split(','):
                path, _, fr = spec.rpartition(':') if ':' in spec[2:] else (spec, '', '0')
                poses.append((None if path == 'rest' else path, int(fr or 0)))
        if not os.path.isfile(src):
            p, ents = read_pack(record_arg(src))
            st = p['strtab']
        else:
            st, ents = pack_entries(open(src, 'rb').read())
        extra = []
        for e in (opt('--with', '') or '').split(','):
            if e:
                p2, en2 = read_pack(record_arg(e))
                extra.append((p2['strtab'], en2))
        views = tuple(opt('--views', 'front,side,back').split(','))
        render_part(st, ents, out_png, mot_path, frame, views=views, extra=tuple(extra), poses=poses,
                    cull='--no-cull' not in args)
        print('wrote', out_png)
    elif cmd == 'check':
        src = args[0]
        if not os.path.isfile(src):
            ents = read_pack(record_arg(src))[1]
        else:
            ents = pack_entries(open(src, 'rb').read())[1]
        poses = []
        for spec in (opt('--poses') or 'rest').split(','):
            path, _, fr = spec.rpartition(':') if ':' in spec[2:] else (spec, '', '0')
            poses.append((None if path == 'rest' else path, int(fr or 0)))
        b = opt('--bottoms')
        girl = opt('--girl') or next(n for t, n, d in ents if t == 'MDL ')[0]
        if girl not in ('m', 'r', 'n'):
            raise SystemExit('check: name the girl with --girl m|r|n')
        for row in penetration(ents, girl, poses, record_arg(b) if b else None, flip='--flip' in args):
            drift = row.pop('drift')
            print('%-34s' % row.pop('pose') + '  '.join('%s %d/%d out (max %.2f)' % ((k,) + v) for k, v in row.items())
                  + '  drift %.2f/%.2f cm' % drift)
    elif cmd == 'package':
        rep = {}
        for spec in [args[i + 1] for i, x in enumerate(args) if x == '--replace']:
            rec, path = spec.split('=', 1)
            rep[record_arg(rec)] = open(path, 'rb').read()
        dst, placed = package(rep, opt('--out'))
        for rec, (sec, size) in sorted(placed.items()):
            print('record %d -> sector %d, %d bytes' % (rec, sec, size))
        print('wrote', dst)
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv)
