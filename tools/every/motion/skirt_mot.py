# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Skirt companion motions (`*_skirt.mot`) for converted body motions."""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import mot

SKIRT_CHAINS = {303: (304, 305, 306), 307: (308, 309, 310), 311: (84, 312, 313), 314: (85, 315, 316),
                317: (86, 318, 319), 320: (87, 321, 322)}
SKIRT_TRACKS = (303, 304, 305, 307, 308, 309, 311, 84, 312, 314, 85, 315, 317, 86, 318, 320, 87, 321)
THIGHS = ((13, 14), (16, 17))

PARAMS = {'THIGH_R': 9.0, 'KNEE_R': 5.0, 'MARGIN': 2.0, 'BUTT': 5.0, 'GRAVITY': 1.0, 'LAT': 1.0, 'CAP0': 0.35,
          'SEAT_R': 60.0, 'KNEE_SEAT': 3.0, 'SIT_DEG0': 35.0, 'SIT_DEG1': 60.0}
FLOOR_Y = 0.5
TOL_ROT = 0.01
NEED_SIT = 0.3


def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else v


def rot_between(a, b):
    """the minimal rotation taking unit vector a to unit vector b."""
    a, b = _unit(a), _unit(b)
    v = np.cross(a, b)
    c = float(np.dot(a, b))
    s = np.linalg.norm(v)
    if s < 1e-9:
        if c > 0:
            return np.eye(3)
        ax = _unit(np.cross(a, [1.0, 0, 0] if abs(a[0]) < 0.9 else [0, 1.0, 0]))
        return 2 * np.outer(ax, ax) - np.eye(3)
    k = v / s
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    ang = math.atan2(s, c)
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * (K @ K)


def slerp_dir(a, b, t):
    """direction between unit vectors a and b (t = 0 -> a, 1 -> b)."""
    if t <= 0:
        return a
    if t >= 1:
        return b
    ang = math.acos(max(-1.0, min(1.0, float(np.dot(_unit(a), _unit(b))))))
    if ang < 1e-6:
        return b
    k = _unit(np.cross(a, b))
    if np.linalg.norm(k) < 1e-9:
        return b
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    a2 = ang * t
    Rt = np.eye(3) + math.sin(a2) * K + (1 - math.cos(a2)) * (K @ K)
    return Rt @ a


def smoothstep(x0, x1, x):
    t = min(1.0, max(0.0, (x - x0) / (x1 - x0)))
    return t * t * (3 - 2 * t)


class Solver:
    def __init__(self, nsk, params=None):
        self.nsk = nsk
        self.p = dict(PARAMS, **(params or {}))
        self.rest_t = {b[0]: np.array(b[2], float) for b in nsk.bones}

    def sit_weight(self, R, T):
        """0 standing .. 1 sitting, from the thigh elevation (degrees from hanging)."""
        ws = []
        for hip, knee in THIGHS:
            d = _unit(T[self.nsk.index[knee]] - T[self.nsk.index[hip]])
            elev = math.degrees(math.acos(max(-1.0, min(1.0, -d[1]))))
            ws.append(smoothstep(self.p['SIT_DEG0'], self.p['SIT_DEG1'], elev))
        return sum(ws) / len(ws)

    def solve(self, R, T):
        """world pose of the body (every_mot.NlppSkeleton.pose) -> ({skirt bone: local 3x3}, sit weight)."""
        nsk, p = self.nsk, self.p
        ix = nsk.index
        Rh, Th = R[ix[12]], T[ix[12]]
        fwd = Rh[:, 2].copy()
        fwd[1] = 0.0
        if np.linalg.norm(fwd) < 1e-6:
            fwd = Rh[:, 1] * np.array([1.0, 0, 1.0])
        fwd = _unit(fwd)
        Ryaw = np.column_stack([np.cross([0, 1.0, 0], fwd), [0, 1.0, 0], fwd])
        caps = []
        for hip, knee in THIGHS:
            ha, kb = T[ix[hip]], T[ix[knee]]
            caps.append((ha + p['CAP0'] * (kb - ha), kb, _unit(kb - ha)))
        w = self.sit_weight(R, T)
        seat = min(min(T[ix[13]][1], T[ix[16]][1]) - p['BUTT'],
                   (T[ix[14]][1] + T[ix[17]][1]) / 2.0 + p['KNEE_SEAT'])
        plane = max(FLOOR_Y, seat - (1.0 - w) * 200.0)
        self._seat = ((T[ix[13]] + T[ix[16]]) / 2.0, plane)
        targets = [c[2] for c in caps] + [fwd, _unit(fwd + np.array([0, 1.0, 0]))]
        out = {}
        for root, rest in SKIRT_CHAINS.items():
            chain = (root,) + rest
            Wp = Rh
            pos = Th + Rh @ self.rest_t[root]
            for k in range(3):
                b, child = chain[k], chain[k + 1]
                s = self.rest_t[child]
                L = float(np.linalg.norm(s))
                rigid = _unit(Wp @ s)
                hang = _unit(Ryaw @ s)
                out_r = np.hypot(*(pos + L * rigid - Th)[[0, 2]])
                out_h = np.hypot(*(pos + L * hang - Th)[[0, 2]])
                g = p['GRAVITY'] * smoothstep(-2.0, 2.0, out_r - out_h)
                d = slerp_dir(rigid, hang, g)
                d = self.constrain(pos, d, L, caps, plane, targets)
                Wb = rot_between(rigid, d) @ Wp
                out[b] = Wp.T @ Wb
                Wp = Wb
                pos = pos + L * d
        return out, w

    def penetration(self, p0, dirs, L, caps, plane):
        """(K,) deepest penetration (cm) of the segments p0 + L * dirs into the thigh capsules and below the plane."""
        pr = self.p
        fr = np.array([0.35, 0.6, 0.8, 1.0])
        Q = p0[None, None, :] + L * fr[None, :, None] * dirs[:, None, :]
        sc, sy = self._seat
        hd = np.hypot(Q[..., 0] - sc[0], Q[..., 2] - sc[2])
        pen = np.where(hd <= pr['SEAT_R'], sy, FLOOR_Y) - Q[..., 1]
        for a, b, ax in caps:
            ab = b - a
            t = np.clip(((Q - a) @ ab) / float(ab @ ab), 0.0, 1.0)
            V = Q - (a + t[..., None] * ab)
            up = np.array([0, 1.0, 0]) - ax[1] * ax
            up = _unit(up) if np.linalg.norm(up) > 1e-6 else np.array([0, 0, 1.0])
            lat = np.cross(ax, up)
            dist = np.sqrt((V @ up) ** 2 + ((V @ lat) / pr['LAT']) ** 2 + (V @ ax) ** 2)
            r = pr['THIGH_R'] + t * (pr['KNEE_R'] - pr['THIGH_R']) + pr['MARGIN']
            pen = np.maximum(pen, r - dist)
        return pen.max(axis=1)

    def constrain(self, p0, d, L, caps, plane, targets):
        """the direction nearest to d (smallest swing towards one of the targets) whose segment clears the thighs and the plane."""
        if self.penetration(p0, d[None, :], L, caps, plane)[0] <= 0:
            return d
        th = THETAS
        cands = []
        for e in targets:
            k = np.cross(d, e)
            if np.linalg.norm(k) < 1e-6:
                k = np.cross(d, [1.0, 0, 0] if abs(d[0]) < 0.9 else [0, 0, 1.0])
            k = _unit(k)
            D = (np.outer(np.cos(th), d) + np.outer(np.sin(th), np.cross(k, d)) +
                 np.outer(1 - np.cos(th), k * float(k @ d)))
            cands.append(D)
        D = np.vstack(cands)
        pen = self.penetration(p0, D, L, caps, plane)
        ang = np.tile(th, len(targets))
        ok = np.nonzero(pen <= 0)[0]
        if not len(ok):
            return D[int(np.argmin(pen))]
        i = ok[np.argmin(ang[ok])]
        e = targets[i // len(th)]
        j = i % len(th)
        k = np.cross(d, e)
        if np.linalg.norm(k) < 1e-6:
            k = np.cross(d, [1.0, 0, 0] if abs(d[0]) < 0.9 else [0, 0, 1.0])
        k = _unit(k)
        lo, hi = (th[j - 1] if j else 0.0), th[j]
        best = D[i]
        for _ in range(6):
            mid = (lo + hi) / 2
            dm = math.cos(mid) * d + math.sin(mid) * np.cross(k, d) + (1 - math.cos(mid)) * k * float(k @ d)
            if self.penetration(p0, dm[None, :], L, caps, plane)[0] <= 0:
                hi, best = mid, dm
            else:
                lo = mid
        return best


THETAS = np.radians(np.arange(3.0, 181.0, 3.0))


def eval_keys_np(keys, frames):
    """vectorised mot.eval_keys: keys [(frame, value, slopeIn, slopeOut, const)] at frames."""
    F = np.asarray(frames, float)
    kf = np.array([k[0] for k in keys], float)
    kv = np.array([k[1] for k in keys], float)
    ki = np.array([k[2] for k in keys], float)
    ko = np.array([k[3] for k in keys], float)
    if len(keys) == 1:
        return np.full(F.shape, kv[0])
    j = np.clip(np.searchsorted(kf, F, side='left'), 1, len(kf) - 1)
    f0, f1 = kf[j - 1], kf[j]
    v0, v1, m0, m1 = kv[j - 1], kv[j], ko[j - 1], ki[j]
    d = f1 - f0
    sd = np.where(d > 0, (F - f0) / np.where(d > 0, d, 1), 1.0)
    s2, s3 = sd * sd, sd * sd * sd
    out = ((2 * s3 - 3 * s2 + 1) * v0 + (s3 - 2 * s2 + sd) * d * m0 + (-2 * s3 + 3 * s2) * v1 + (s3 - s2) * d * m1)
    out = np.where(d > 0, out, v1)
    out = np.where(F <= kf[0], kv[0], out)
    return np.where(F > kf[-1], kv[-1], out)


class FastPoser:
    """world transforms of the few bones the solver reads (hips, hip joints, knees and their ancestors), with every channel sampled once for all frames."""

    NEED = (12, 13, 14, 16, 17)

    def __init__(self, m, nsk):
        import every_mot as em
        self.em, self.nsk, self.n = em, nsk, m.last_frame
        frames = np.arange(m.last_frame + 1)
        self.vals = {}
        for t, tr in enumerate(m.tracks):
            for ch in tr.channels:
                self.vals[(tr.bone, ch)] = eval_keys_np(m.keys(t, ch), frames)
        need = set()
        for b in self.NEED:
            i = nsk.index[b]
            while i >= 0:
                need.add(i)
                i = nsk.bones[i][1]
        self.order = sorted(need)

    def pose(self, f):
        nsk, em = self.nsk, self.em
        R = [None] * len(nsk.bones)
        T = [None] * len(nsk.bones)
        for i in self.order:
            bid, par, tt, rr, ss = nsk.bones[i]
            r = [self.vals[(bid, mot.CH[c])][f] if (bid, mot.CH[c]) in self.vals else rr[k]
                 for k, c in enumerate(('rx', 'ry', 'rz'))]
            t = np.array([self.vals[(bid, mot.CH[c])][f] if (bid, mot.CH[c]) in self.vals else tt[k]
                          for k, c in enumerate(('tx', 'ty', 'tz'))])
            lr = em.euler_mat(*r)
            if par < 0:
                R[i], T[i] = lr, t
            else:
                R[i], T[i] = R[par] @ lr, T[par] + R[par] @ t
        return R, T


def body_frames(m, nsk, step=1):
    fp = FastPoser(m, nsk)
    frames = list(range(0, m.last_frame + 1, step))
    if frames[-1] != m.last_frame:
        frames.append(m.last_frame)
    for f in frames:
        yield f, fp.pose(f)


def sit_profile(m, nsk, solver=None, step=10):
    solver = solver or Solver(nsk)
    return [solver.sit_weight(*pose) for f, pose in body_frames(m, nsk, step)]


STRIDE = 2
SMOOTH = 1.5


def skirt_curves(m, nsk, solver=None):
    """{skirt bone: (lastFrame + 1, 3) Euler XYZ per frame}."""
    import every_mot as em
    solver = solver or Solver(nsk)
    n = m.last_frame
    fs, series, prev = [], {b: [] for b in SKIRT_TRACKS}, {}
    for f, (R, T) in body_frames(m, nsk, STRIDE):
        loc, _ = solver.solve(R, T)
        fs.append(f)
        for b in SKIRT_TRACKS:
            e = em.mat_euler(loc[b], prev.get(b))
            prev[b] = e
            series[b].append(e)
    allf = np.arange(n + 1)
    out = {}
    for b in SKIRT_TRACKS:
        a = np.array(series[b])
        full = np.column_stack([np.interp(allf, fs, a[:, c]) for c in range(3)])
        if SMOOTH and n > 4:
            r = int(3 * SMOOTH)
            k = np.exp(-0.5 * (np.arange(-r, r + 1) / SMOOTH) ** 2)
            k /= k.sum()
            pad = np.pad(full, ((r, r), (0, 0)), mode='edge')
            full = np.column_stack([np.convolve(pad[:, c], k, mode='valid') for c in range(3)])
        out[b] = full
    return out


def make_skirt(m, nsk, solver=None, tol=TOL_ROT, reduce=None, curves=None):
    """body Mot -> skirt Mot (same lastFrame; rotation tracks of SKIRT_TRACKS, the root bones also carry their rest translation as constants, like NLPP's files)."""
    import every_mot as em
    solver = solver or Solver(nsk)
    reduce = reduce or em.reduce_keys
    n = m.last_frame
    curves = curves or skirt_curves(m, nsk, solver)
    tracks = []
    for b in SKIRT_TRACKS:
        a = curves[b]
        chans = {}
        if b in SKIRT_CHAINS:
            t = solver.rest_t[b]
            chans.update({mot.CH['tx']: float(t[0]), mot.CH['ty']: float(t[1]), mot.CH['tz']: float(t[2])})
        live = []
        for c, nm in enumerate(('rx', 'ry', 'rz')):
            if np.ptp(a[:, c]) < 1e-4:
                chans[mot.CH[nm]] = float(a[0, c])
            else:
                live.append(c)
        if live:
            keys, slope = reduce(a[:, live], [tol] * len(live))
            for j, c in enumerate(live):
                chans[mot.CH[('rx', 'ry', 'rz')[c]]] = [(k, float(a[k, c]), float(slope[k, j]), float(slope[k, j]))
                                                        for k in keys]
        tracks.append((b, chans))
    return mot.build(tracks, n)


def merged_locals(bones, mots, frame):
    """local rotations / translations of several Mots applied together (later ones win per bone and channel; missing channels keep the rest values)."""
    import every_mot as em
    vals = {}
    for m in mots:
        f = min(frame, m.last_frame)
        for t, tr in enumerate(m.tracks):
            for ch in tr.channels:
                vals[(tr.bone, ch)] = m.sample(t, ch, f)
    rot, trans = {}, {}
    for bid, par, tt, rr, ss in bones:
        r = [vals.get((bid, mot.CH[c]), rr[k]) for k, c in enumerate(('rx', 'ry', 'rz'))]
        rot[bid] = em.euler_mat(*r)
        trans[bid] = np.array([vals.get((bid, mot.CH[c]), tt[k]) for k, c in enumerate(('tx', 'ty', 'tz'))])
    return rot, trans


def merged_pose(nsk, mots, frame):
    """world pose (every_mot.NlppSkeleton) of several Mots applied together."""
    return nsk.pose(*merged_locals(nsk.bones, mots, frame))


def chain_points(nsk, pose):
    R, T = pose
    return np.array([T[nsk.index[b]] for root, rest in SKIRT_CHAINS.items() for b in rest])


def nlpp_sit_samples(step=10, min_w=0.5):
    """[(name, body Mot, skirt Mot, frame)] from NLPP's motion packs whose body sits."""
    import unpack_img
    import motion_dlc
    import every_mot as em
    nsk = em.NlppSkeleton()
    sol = Solver(nsk)
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    _, t = motion_dlc.load_tables(img)
    out = []
    for rec in sorted({r for r, c in t.files}):
        p = img.pack_header(rec)
        ents = p['entries']
        body = [e for e in ents if not e['name'].endswith('_skirt.mot')]
        skirt = {e['name'][:-10]: e for e in ents if e['name'].endswith('_skirt.mot')}
        for e in body:
            se = skirt.get(e['name'][:-4])
            if se is None:
                continue
            bm = mot.parse(img.entry_data(p, e))
            sm = mot.parse(img.entry_data(p, se))
            for f in range(0, bm.last_frame + 1, step):
                if sol.sit_weight(*em.mot_pose(bm, nsk, f)) >= min_w:
                    out.append((e['name'], bm, sm, f))
    return out


def prepare(samples, nsk):
    """[(body world pose, NLPP's skirt joints, rest skirt joints, body Mot, frame)]."""
    import every_mot as em
    out = []
    for name, bm, sm, f in samples:
        R, T = em.mot_pose(bm, nsk, f)
        out.append(((R, T), chain_points(nsk, merged_pose(nsk, [bm, sm], f)), chain_points(nsk, (R, T)), bm, f))
    return out


def evaluate(prepared, nsk, params=None):
    """mean / 90th percentile distance (cm) of the 18 lower chain joints: solver and rest pose against NLPP's skirt files."""
    sol = Solver(nsk, params)
    e_sol, e_rest = [], []
    for (R, T), truth, rest, bm, f in prepared:
        loc, _ = sol.solve(R, T)
        mine = chain_points(nsk, pose_with(nsk, bm, f, loc))
        e_sol.append(np.linalg.norm(mine - truth, axis=1))
        e_rest.append(np.linalg.norm(rest - truth, axis=1))
    a, b = np.concatenate(e_sol), np.concatenate(e_rest)
    return (float(a.mean()), float(np.percentile(a, 90))), (float(b.mean()), float(np.percentile(b, 90)))


def pose_with(nsk, bm, frame, skirt_local):
    """world pose of body Mot `bm` at `frame` with skirt bones set to local rotations."""
    import every_mot as em
    vals = {}
    f = min(frame, bm.last_frame)
    for t, tr in enumerate(bm.tracks):
        for ch in tr.channels:
            vals[(tr.bone, ch)] = bm.sample(t, ch, f)
    rot, trans = {}, {}
    for bid, par, tt, rr, ss in nsk.bones:
        if bid in skirt_local:
            rot[bid] = skirt_local[bid]
        else:
            rot[bid] = em.euler_mat(*[vals.get((bid, mot.CH[c]), rr[k]) for k, c in enumerate(('rx', 'ry', 'rz'))])
        trans[bid] = [vals.get((bid, mot.CH[c]), tt[k]) for k, c in enumerate(('tx', 'ty', 'tz'))]
    return nsk.pose(rot, trans)


def cmd_fit():
    import itertools
    import every_mot as em
    nsk = em.NlppSkeleton()
    samples = prepare(nlpp_sit_samples(step=60), nsk)
    print('%d sitting frames from NLPP skirt files' % len(samples))
    best = None
    grid = {'MARGIN': (0.5, 2.0), 'BUTT': (5.0, 9.0), 'LAT': (1.0, 0.6), 'SEAT_R': (20.0, 60.0),
            'THIGH_R': (7.5, 9.0)}
    keys = list(grid)
    for vals in itertools.product(*[grid[k] for k in keys]):
        prm = dict(zip(keys, vals))
        (m, p90), rest = evaluate(samples, nsk, prm)
        if best is None or m < best[0]:
            best = (m, p90, prm)
        print('  %s  solver mean %.2f p90 %.2f   rest mean %.2f p90 %.2f' % (prm, m, p90, rest[0], rest[1]), flush=True)
    print('best', best)


def cmd_check():
    import every_mot as em
    nsk = em.NlppSkeleton()
    samples = prepare(nlpp_sit_samples(step=10), nsk)
    (m, p90), (rm, rp90) = evaluate(samples, nsk)
    print('%d sitting frames of NLPP motions with skirt files; lower skirt joints vs NLPP:' % len(samples))
    print('  rest pose (no skirt file): mean %.2f cm, p90 %.2f cm' % (rm, rp90))
    print('  solver:                    mean %.2f cm, p90 %.2f cm' % (m, p90))


RINKO = (1593, 1519, 1522, 1523)
LEGS = 'r_04_000_00'
LEG_TOP = 66.0
SKIN = (251, 223, 203)


def render(body_path, skirt_path, out_png, frames, recs=RINKO, views=('front', 'side', 'back', 'front_low'),
           size=(300, 480)):
    from PIL import Image, ImageDraw
    import every_outfit as eo
    bm = mot.parse(open(body_path, 'rb').read())
    mots = [bm] + ([mot.parse(open(skirt_path, 'rb').read())] if skirt_path else [])
    skin = Image.new('RGB', (1, 1), SKIN)
    rows = []
    for fr in frames:
        tl = []
        for rec in recs:
            p, ents = eo.read_part_cached(rec)
            part = eo.NlppPart(ents)
            texs = eo.part_textures(p['strtab'], ents)
            rot, trans = merged_locals(part.skel.bones, mots, fr)
            pose = part.skel.pose({b: (rot[b], trans[b]) for b in rot})
            for pos, tris, uv, ids, w, mat in part.triangles():
                pos = eo.skin_positions(pos, ids, w, part.skel, pose)
                ti = part.mats[mat].texi()[0]
                tl.append((pos, tris, uv, texs[ti] if ti < len(texs) else None, None))
        lp, lents = eo.read_part_cached(eo.record_by_name(LEGS))
        lskel = eo.Skel(next(d for t, n, d in lents if n.endswith('.bone')))
        rot, trans = merged_locals(lskel.bones, mots, fr)
        pose = lskel.pose({b: (rot[b], trans[b]) for b in rot})
        for pos, tris, nrm, ids, w, mat in eo.pack_models(lents):
            if pos[:, 1].min() > LEG_TOP:
                continue
            pos = eo.skin_positions(pos, ids, w, lskel, pose)
            tl.append((pos, tris, np.zeros((len(pos), 2)), skin, None))
        allp = np.vstack([t[0] for t in tl])
        box = (allp.min(0), allp.max(0))
        rows.append([eo.raster(tl, v, size, box) for v in views])
    sheet = Image.new('RGB', (size[0] * len(views), size[1] * len(rows)))
    dr = ImageDraw.Draw(sheet)
    for r, ims in enumerate(rows):
        for k, im in enumerate(ims):
            sheet.paste(im, (size[0] * k, size[1] * r))
        dr.text((4, size[1] * r + 4), '%s f%d %s' % (os.path.basename(body_path), frames[r],
                                                    'skirt' if skirt_path else 'no skirt file'), fill=(255, 255, 255))
    sheet.save(out_png)
    print('wrote', out_png)


def main(argv):
    import every_mot as em
    if len(argv) < 2:
        print(__doc__)
        return
    cmd = argv[1]
    if cmd == 'fit':
        cmd_fit()
    elif cmd == 'check':
        cmd_check()
    elif cmd == 'make':
        nsk = em.NlppSkeleton()
        m = mot.parse(open(argv[2], 'rb').read())
        sm = make_skirt(m, nsk)
        data = sm.encode()
        open(argv[3], 'wb').write(data)
        print('%s: %d frames, %d bytes, max sit weight %.2f' % (argv[3], sm.last_frame, len(data),
                                                              max(sit_profile(m, nsk))))
    elif cmd == 'render':
        body, _, skirt = argv[2].partition(':')
        frames = [int(x) for x in argv[argv.index('--frames') + 1].split(',')] if '--frames' in argv else [0]
        recs = tuple(int(x) for x in argv[argv.index('--rec') + 1].split(',')) if '--rec' in argv else RINKO
        render(body, skirt or None, argv[3], frames, recs)
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv)
