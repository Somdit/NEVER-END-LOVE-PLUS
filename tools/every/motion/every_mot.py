# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY AnimationClip -> New Love Plus+ .mot (retargeted to NLPP's girl skeleton)."""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import mot

ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
W = local_paths.WORK
IMG = mot.IMG_DIR
DEFAULT_BONE = os.path.join(IMG, 'd00', '00247_m_00_000', 'm_00_000.bone')
FPS = 30.0
M = np.diag([-1.0, 1.0, 1.0])

H = 'root_joint/Evtrs/Hips'
SP = H + '/Spine/Spine1'
LA = SP + '/LeftShoulder/LeftArm/LeftForearm/LeftHand'
RA = SP + '/RightShoulder/RightArm/RightForearm/RightHand'

BONE_MAP = {
    11: 'root_joint/Evtrs',
    12: H,
    13: H + '/LeftUpLeg', 14: H + '/LeftUpLeg/LeftLeg', 15: H + '/LeftUpLeg/LeftLeg/LeftFoot',
    123: H + '/LeftUpLeg/LeftLeg/LeftFoot/LeftToeBase',
    16: H + '/RightUpLeg', 17: H + '/RightUpLeg/RightLeg', 18: H + '/RightUpLeg/RightLeg/RightFoot',
    125: H + '/RightUpLeg/RightLeg/RightFoot/RightToeBase',
    19: H + '/Spine', 20: H + '/Spine', 21: SP,
    32: SP + '/Neck', 33: SP + '/Neck/Head',
    153: SP + '/Neck/Head/Left_EYE', 154: SP + '/Neck/Head/Right_EYE',
    22: SP + '/LeftShoulder', 23: SP + '/LeftShoulder/LeftArm',
    28: SP + '/LeftShoulder/LeftArm/LeftForearm', 31: LA,
    34: SP + '/RightShoulder', 35: SP + '/RightShoulder/RightArm',
    40: SP + '/RightShoulder/RightArm/RightForearm', 43: RA,
}
for side, base, first in (('Left', LA, 137), ('Right', RA, 274)):
    for k, (finger, via) in enumerate((('Index', ''), ('Middle', ''), ('Pinky', 'HandRP1/'),
                                       ('Ring', 'HandRP1/'), ('Thumb', ''))):
        path = base + '/' + (side + via if via else '')
        for j in (1, 2, 3):
            path += ('' if path.endswith('/') else '/') + side + 'Hand' + finger + str(j)
            BONE_MAP[first + 3 * k + j - 1] = path

TRANSLATED = (11, 12)


def qmat(q):
    x, y, z, w = q
    n = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    x, y, z, w = x / n, y / n, z / n, w / n
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def euler_mat(a, b, c):
    """NLPP Euler (rx, ry, rz): R = Rz(c) Ry(b) Rx(a)."""
    ca, sa, cb, sb, cc, sc = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(c), math.sin(c)
    return np.array([[cb * cc, cc * sb * sa - sc * ca, cc * sb * ca + sc * sa],
                     [cb * sc, sc * sb * sa + cc * ca, sc * sb * ca - cc * sa],
                     [-sb, cb * sa, cb * ca]])


def mat_euler(R, prev=None):
    """inverse of euler_mat."""
    b = math.asin(max(-1.0, min(1.0, -R[2, 0])))
    if abs(math.cos(b)) > 1e-6:
        a = math.atan2(R[2, 1], R[2, 2])
        c = math.atan2(R[1, 0], R[0, 0])
    else:
        a = math.atan2(-R[1, 2], R[1, 1])
        c = 0.0
    sols = [(a, b, c), (a + math.pi, math.pi - b, c + math.pi)]
    if prev is None:
        return min(sols, key=lambda s: sum(abs(x) for x in s))
    best = None
    for s in sols:
        s = [x + 2 * math.pi * round((p - x) / (2 * math.pi)) for x, p in zip(s, prev)]
        d = sum((x - p) ** 2 for x, p in zip(s, prev))
        if best is None or d < best[0]:
            best = (d, s)
    return tuple(best[1])


class NlppSkeleton:
    def __init__(self, path=DEFAULT_BONE):
        self.bones = mot.parse_bone(open(path, 'rb').read())
        self.index = {b[0]: i for i, b in enumerate(self.bones)}
        self.rest_world = self.pose({}, {})

    def pose(self, rot, trans):
        """world rotations / positions."""
        R, T = [], []
        for i, (bid, par, t, r, s) in enumerate(self.bones):
            lr = rot.get(bid)
            if lr is None:
                lr = euler_mat(*r)
            lt = np.array(trans.get(bid, t), dtype=float)
            if par < 0:
                R.append(lr)
                T.append(lt)
            else:
                R.append(R[par] @ lr)
                T.append(T[par] + R[par] @ lt)
        return R, T


class EverySkeleton:
    """EVERY girl skeleton at rest (prefab transforms + base body face bones)."""

    def __init__(self, girl='vm'):
        import model
        parts = [model.load_part(w) for w in (girl + '_01_000_prefab', girl + '_00_000_prefab', girl + '_base')]
        self.local = {}
        for p in parts:
            for k, v in p.bones.items():
                self.local.setdefault(k, v)
        self.rest = self.world({})
        import anim
        self.byhash = {anim.path_hash(p): p for p in self.local}

    def world(self, anim_local):
        """anim_local: path -> (pos or None, quat or None)."""
        out = {}

        def w(p):
            if p in out:
                return out[p]
            par, pos, q, sc = self.local[p]
            a = anim_local.get(p)
            if a is not None:
                if a[0] is not None:
                    pos = np.array(a[0])
                if a[1] is not None:
                    q = a[1]
            Rl = qmat(q)
            if par and par in self.local:
                PR, PT = w(par)
                res = (PR @ Rl, PT + PR @ np.array(pos))
            else:
                res = (Rl, np.array(pos, dtype=float))
            out[p] = res
            return res
        for p in self.local:
            w(p)
        return out


def find_wrapper(clip_name):
    index = json.load(open(os.path.join(W, 'index.json'), encoding='utf-8'))
    for b in index['bundles']:
        for ty, n in b.get('objects', []):
            if ty == 'AnimationClip' and n == clip_name and b.get('wrapper'):
                return b['wrapper']
    raise KeyError('no bundle holds AnimationClip ' + clip_name)


def sample_clip(clip, esk, t):
    s = clip.sample(t)
    loc = {}
    for h, attrs in s.items():
        p = esk.byhash.get(h)
        if p is None:
            continue
        loc[p] = (attrs.get(1), attrs.get(2))
    return esk.world(loc)


CALIB = os.path.join(HERE, 'every_mot_calib.json')


def hip_local(ew, esk):
    """EVERY hip position in Evtrs space, minus its rest value (metres)."""
    ev = ew['root_joint/Evtrs']
    return ev[0].T @ (ew[H][1] - ev[1]) - (esk.rest[H][1] - esk.rest['root_joint/Evtrs'][1])


class Calibration:
    """Per-bone constant offset Q_b between the two rigs' bone frames: W_nlpp(b, t) = M W_every(e, t) M Q_b By default Q_b assumes both rest poses are the same physical pose, Q_b = (M W_every(e, rest) M)^T W_nlpp(b, rest)."""

    def __init__(self, esk, nsk, path=None):
        nrestR, nrestT = nsk.rest_world
        self.Q = {}
        for bid, src in BONE_MAP.items():
            if bid in nsk.index and src in esk.rest:
                Er = M @ esk.rest[src][0] @ M
                self.Q[bid] = Er.T @ nrestR[nsk.index[bid]]
        scale = nrestT[nsk.index[12]][1] / esk.rest[H][1][1]
        self.hip_a = np.array(nsk.bones[nsk.index[12]][2], dtype=float)
        self.hip_s = np.array([scale] * 3)
        self.root_s = scale
        self.source = 'rest poses'
        if path and os.path.exists(path):
            j = json.load(open(path))
            for k, v in j['Q'].items():
                self.Q[int(k)] = np.array(v)
            self.hip_a = np.array(j['hip_a'])
            self.hip_s = np.array(j['hip_s'])
            self.source = path


FINGERS = set(range(137, 152)) | set(range(274, 289))


def retarget_frames(clip, esk, nsk, template, nframes, cal, drive):
    """per frame: {bone: (euler xyz, translation or None)}."""
    tconst = {}
    for t, tr in enumerate(template.tracks):
        for ch in tr.channels:
            tconst[(tr.bone, ch)] = template.keys(t, ch)[0][1]
    frames = []
    prev = {}
    for f in range(nframes + 1):
        ew = sample_clip(clip, esk, min(f / FPS, clip.length))
        rot, trans, out = {}, {}, {}
        worldR = {}
        for i, (bid, par, tt, rr, ss) in enumerate(nsk.bones):
            parR = worldR[nsk.bones[par][0]] if par >= 0 else np.eye(3)
            src = BONE_MAP.get(bid)
            if bid in drive and src is not None and src in ew and bid in cal.Q:
                Wb = M @ ew[src][0] @ M @ cal.Q[bid]
                L = parR.T @ Wb
            else:
                r = [tconst.get((bid, mot.CH[c]), rr[k]) for k, c in enumerate(('rx', 'ry', 'rz'))]
                L = euler_mat(*r)
                Wb = parR @ L
            worldR[bid] = Wb
            rot[bid] = L
        i11 = nsk.index[11]
        ev = ew['root_joint/Evtrs']
        trans[11] = np.array(nsk.bones[i11][2]) + M @ (ev[1] - esk.rest['root_joint/Evtrs'][1]) * cal.root_s
        trans[12] = cal.hip_a + cal.hip_s * (M @ hip_local(ew, esk))
        for bid in set(BONE_MAP) | set(b.bone for b in template.tracks):
            if bid not in nsk.index:
                continue
            e = mat_euler(rot[bid], prev.get(bid))
            prev[bid] = e
            out[bid] = (e, trans.get(bid))
        frames.append(out)
    return frames


def calibrate(names, esk, nsk, step=3, log=print):
    """fit Calibration.Q and the hip map on motions both games have."""
    acc = {bid: np.zeros((3, 3)) for bid in BONE_MAP if bid in nsk.index}
    hx, hy = [], []
    used = 0
    for name in names:
        try:
            ref, _ = load_template(name)
            clip = load_clip(name)
        except KeyError:
            continue
        used += 1
        last = min(ref.last_frame, int(round(clip.length * FPS)))
        for f in range(0, last + 1, step):
            ew = sample_clip(clip, esk, min(f / FPS, clip.length))
            Rn, Tn = mot_pose(ref, nsk, f)
            for bid in acc:
                src = BONE_MAP[bid]
                if src not in ew:
                    continue
                E = M @ ew[src][0] @ M
                acc[bid] += E.T @ Rn[nsk.index[bid]]
            hl = mot_local_trans(ref, f, 12)
            if hl is not None:
                hx.append(M @ hip_local(ew, esk))
                hy.append(hl)
        log('  calibration sample %s (%d frames)' % (name, last + 1))
    Q = {}
    for bid, A in acc.items():
        U, S, Vt = np.linalg.svd(A)
        R = U @ Vt
        if np.linalg.det(R) < 0:
            U[:, -1] *= -1
            R = U @ Vt
        Q[bid] = R
    hx, hy = np.array(hx), np.array(hy)
    a, s = np.zeros(3), np.ones(3)
    for k in range(3):
        X = np.stack([np.ones(len(hx)), hx[:, k]], 1)
        sol = np.linalg.lstsq(X, hy[:, k], rcond=None)[0]
        a[k], s[k] = sol
    return Q, a, s, used


def mot_local_trans(m, frame, bone):
    for t, tr in enumerate(m.tracks):
        if tr.bone == bone:
            v = [m.sample(t, mot.CH[c], frame) for c in ('tx', 'ty', 'tz')]
            if None in v:
                return None
            return np.array(v)
    return None


def reduce_keys(series, tol):
    """series: [n_frames][n_channels] -> sorted key frame list such that the Hermite curve through the keys (slopes = central differences of the dense series) stays within tol[c] of every frame."""
    a = np.array(series, dtype=float)
    n = len(a)
    if n == 1:
        return [0], np.zeros_like(a)
    slope = np.zeros_like(a)
    slope[1:-1] = (a[2:] - a[:-2]) / 2.0
    slope[0] = a[1] - a[0]
    slope[-1] = a[-1] - a[-2]
    keys = [0, n - 1]
    tol = np.array(tol, dtype=float)
    while True:
        worst, wf = 0.0, None
        for k0, k1 in zip(keys, keys[1:]):
            d = float(k1 - k0)
            for f in range(k0 + 1, k1):
                s = (f - k0) / d
                s2, s3 = s * s, s * s * s
                v = ((2 * s3 - 3 * s2 + 1) * a[k0] + (s3 - 2 * s2 + s) * d * slope[k0] +
                     (-2 * s3 + 3 * s2) * a[k1] + (s3 - s2) * d * slope[k1])
                e = float(np.max(np.abs(v - a[f]) / tol))
                if e > worst:
                    worst, wf = e, f
        if worst <= 1.0 or wf is None:
            return keys, slope
        keys = sorted(keys + [wf])


def convert(clip, esk, nsk, template, cal, tol_rot=0.002, tol_trans=0.05, const_eps=1e-5, fingers=True):
    """EVERY clip -> Mot."""
    nframes = int(round(clip.length * FPS))
    drive = set(BONE_MAP) if fingers else set(BONE_MAP) - FINGERS
    frames = retarget_frames(clip, esk, nsk, template, nframes, cal, drive)
    bones = [tr.bone for tr in template.tracks]
    root_moves = any(np.linalg.norm(fr[11][1] - frames[0][11][1]) > 0.01 for fr in frames) if 11 in frames[0] else False
    if root_moves and 11 not in bones:
        bones = [11] + bones
    tmpl = {tr.bone: (t, tr) for t, tr in enumerate(template.tracks)}
    tracks = []
    for bid in bones:
        if bid not in drive:
            t, tr = tmpl[bid]
            chans = {}
            for ch in tr.channels:
                ks = template.keys(t, ch)
                if all(k[4] for k in ks):
                    chans[ch] = ks[0][1]
                else:
                    chans[ch] = [(k[0], k[1], k[2], k[3]) for k in ks]
            fr = None
            for ch, c in chans.items():
                if not isinstance(c, float):
                    fr = c
            if fr is not None and fr[-1][0] > nframes:
                chans = {ch: (c if isinstance(c, float) else c[0][1]) for ch, c in chans.items()}
            tracks.append((bid, chans))
            continue
        names = ['rx', 'ry', 'rz']
        if bid in TRANSLATED:
            names = ['tx', 'ty', 'tz'] + names
        series = []
        for fr in frames:
            e, tv = fr[bid]
            row = list(e)
            if bid in TRANSLATED:
                row = list(tv) + row
            series.append(row)
        a = np.array(series)
        chans = {}
        live = []
        for c, nm in enumerate(names):
            if np.ptp(a[:, c]) < const_eps:
                chans[mot.CH[nm]] = float(a[0, c])
            else:
                live.append(c)
        if live:
            tol = [tol_trans if names[c].startswith('t') else tol_rot for c in live]
            keys, slope = reduce_keys(a[:, live], tol)
            for j, c in enumerate(live):
                chans[mot.CH[names[c]]] = [(k, float(a[k, c]), float(slope[k, j]), float(slope[k, j])) for k in keys]
        tracks.append((bid, chans))
    return mot.build(tracks, nframes)


def load_template(name):
    rows = [l.rstrip('\n').split('\t') for l in open(os.path.join(IMG, 'index.tsv'), encoding='utf-8')][1:]
    for r in rows:
        if r[4] == name + '.mot':
            return mot.parse(open(os.path.join(IMG, r[7]), 'rb').read()), r
    raise KeyError(name)


def load_clip(name, wrapper=None):
    import anim
    return anim.Clip(wrapper or find_wrapper(name), name)


def mot_pose(m, nsk, frame):
    """local rotations / translations of a .mot at `frame` on skeleton nsk."""
    vals = {}
    for t, tr in enumerate(m.tracks):
        for ch in tr.channels:
            vals[(tr.bone, ch)] = m.sample(t, ch, frame)
    rot, trans = {}, {}
    for bid, par, tt, rr, ss in nsk.bones:
        r = [vals.get((bid, mot.CH[c]), rr[k]) for k, c in enumerate(('rx', 'ry', 'rz'))]
        rot[bid] = euler_mat(*r)
        trans[bid] = [vals.get((bid, mot.CH[c]), tt[k]) for k, c in enumerate(('tx', 'ty', 'tz'))]
    return nsk.pose(rot, trans)


def angle(A, B):
    c = (np.trace(A @ B.T) - 1) / 2
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def compare(a, b, nsk, bones=None, step=None):
    """mean / max world-space angle (deg) per bone and hip position error (cm)."""
    last = min(a.last_frame, b.last_frame)
    step = step or max(1, last // 20)
    bones = bones or sorted(set(BONE_MAP) - {11})
    err = {bid: [] for bid in bones}
    hip = []
    for f in range(0, last + 1, step):
        Ra, Ta = mot_pose(a, nsk, f)
        Rb, Tb = mot_pose(b, nsk, f)
        for bid in bones:
            i = nsk.index[bid]
            err[bid].append(angle(Ra[i], Rb[i]))
        i = nsk.index[12]
        hip.append(float(np.linalg.norm(Ta[i] - Tb[i])))
    return {bid: (float(np.mean(v)), float(np.max(v))) for bid, v in err.items()}, (float(np.mean(hip)), float(np.max(hip)))


def plot(m, nsk, out, frames=None, title=''):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    frames = frames or sorted(set([0, m.last_frame // 3, 2 * m.last_frame // 3, m.last_frame]))
    body = [b for b in nsk.bones]
    keep = set(BONE_MAP) | {10}
    fig, axes = plt.subplots(2, len(frames), figsize=(3 * len(frames), 6.5))
    if len(frames) == 1:
        axes = np.array(axes).reshape(2, 1)
    for j, f in enumerate(frames):
        R, T = mot_pose(m, nsk, f)
        for row, (ax_i, name) in enumerate(((0, 'front x/y'), (2, 'side z/y'))):
            ax = axes[row, j]
            for i, (bid, par, tt, rr, ss) in enumerate(body):
                if par < 0 or bid not in keep or body[par][0] not in keep:
                    continue
                p, q = T[par], T[i]
                ax.plot([p[ax_i], q[ax_i]], [p[1], q[1]], 'b-' if bid not in (13, 14, 15, 22, 23, 28, 31) else 'r-', lw=1)
            ax.set_aspect('equal')
            ax.set_xlim(-120, 120)
            ax.set_ylim(-5, 170)
            ax.set_title('%s f%d %s' % (title, f, name), fontsize=7)
            ax.tick_params(labelsize=6)
    fig.tight_layout()
    fig.savefig(out, dpi=80)
    plt.close(fig)


def shared_names():
    """motion part names both games have (EVERY AnimationClip == NLPP .mot)."""
    index = json.load(open(os.path.join(W, 'index.json'), encoding='utf-8'))
    clips = {n for b in index['bundles'] for ty, n in b.get('objects', []) if ty == 'AnimationClip'}
    rows = [l.rstrip('\n').split('\t') for l in open(os.path.join(IMG, 'index.tsv'), encoding='utf-8')][1:]
    mots = {r[4][:-4] for r in rows if r[5] == 'mot' and r[4].startswith('m_')}
    return sorted(clips & mots)


def report(name, ref, m, nsk, row=None):
    err, hip = compare(ref, m, nsk)
    allm = [e[0] for e in err.values()]
    body = [err[b][0] for b in err if b < 137 or b in (153, 154)]
    fing = [err[b][0] for b in err if 137 <= b <= 151 or 274 <= b <= 288]
    return err, hip, float(np.mean(allm)), float(np.mean(body)), float(np.mean(fing))


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['convert', 'check', 'plot', 'calibrate', 'eval'])
    ap.add_argument('name', nargs='?')
    ap.add_argument('png', nargs='?')
    ap.add_argument('--wrapper')
    ap.add_argument('--out')
    ap.add_argument('--template', default='m_00000_41')
    ap.add_argument('--bone', default=DEFAULT_BONE)
    ap.add_argument('--girl', default='vm', help='EVERY skeleton for the rest pose (vm/vr/vn)')
    ap.add_argument('--calib', default=CALIB, help='calibration JSON ("none" = rest poses only)')
    ap.add_argument('--tol-rot', type=float, default=0.002)
    ap.add_argument('--tol-trans', type=float, default=0.05)
    ap.add_argument('--frames')
    ap.add_argument('--fingers', choices=['every', 'template'], default='every',
                    help="finger pose: EVERY's curves or the template's constant pose")
    ap.add_argument('--every', type=int, default=4, help='calibrate/eval: use every Nth shared motion')
    ap.add_argument('--offset', type=int, default=0)
    a = ap.parse_args(argv[1:])
    nsk = NlppSkeleton(a.bone)
    if a.cmd == 'plot':
        m = mot.parse(open(a.name, 'rb').read())
        frames = [int(x) for x in a.frames.split(',')] if a.frames else None
        plot(m, nsk, a.png, frames, os.path.basename(a.name))
        return
    esk = EverySkeleton(a.girl)
    template, _ = load_template(a.template)
    if a.cmd == 'calibrate':
        names = shared_names()[a.offset::a.every]
        print('%d shared motions; calibrating on %d' % (len(shared_names()), len(names)))
        Q, ha, hs, used = calibrate(names, esk, nsk)
        json.dump({'note': 'every_mot.py calibrate: NLPP bone -> bone-frame offset Q (W_nlpp = M W_every M Q); '
                           'hips local translation = hip_a + hip_s * mirrored EVERY hip offset (m)',
                   'motions': used, 'girl': a.girl, 'bone': os.path.relpath(a.bone, ROOT),
                   'Q': {str(k): v.tolist() for k, v in sorted(Q.items())},
                   'hip_a': ha.tolist(), 'hip_s': hs.tolist()}, open(a.out or CALIB, 'w'), indent=1)
        print('wrote', a.out or CALIB, 'hip_a', ha.round(3), 'hip_s', hs.round(2))
        return
    cal = Calibration(esk, nsk, None if a.calib == 'none' else a.calib)
    if a.cmd == 'eval':
        names = shared_names()[a.offset::a.every]
        print('calibration: %s; evaluating %d motions' % (cal.source, len(names)))
        tot = []
        for name in names:
            try:
                ref, row = load_template(name)
                clip = load_clip(name)
            except KeyError:
                continue
            m = convert(clip, esk, nsk, template, cal, a.tol_rot, a.tol_trans, fingers=a.fingers == 'every')
            err, hip, am, bm, fm = report(name, ref, m, nsk)
            worst = max(err.items(), key=lambda kv: kv[1][0])
            print('  %-12s mean %.2f deg (body %.2f, fingers %.2f), worst bone %d %.1f, hips %.2f cm' % (
                name, am, bm, fm, worst[0], worst[1][0], hip[0]))
            tot.append((am, bm, fm, hip[0]))
        t = np.array(tot)
        print('overall: mean %.2f deg (body %.2f, fingers %.2f), hips %.2f cm over %d motions' % (
            t[:, 0].mean(), t[:, 1].mean(), t[:, 2].mean(), t[:, 3].mean(), len(t)))
        return
    clip = load_clip(a.name, a.wrapper)
    m = convert(clip, esk, nsk, template, cal, a.tol_rot, a.tol_trans, fingers=a.fingers == 'every')
    data = m.encode()
    print('%s: %.3f s -> %d frames, %d tracks, %d hermite, %d const, %d bytes (calibration: %s)' % (
        a.name, clip.length, m.last_frame, len(m.tracks), len(m.hermite), len(m.const), len(data), cal.source))
    if a.out:
        open(a.out, 'wb').write(data)
    if a.cmd == 'check':
        ref, row = load_template(a.name)
        err, hip, am, bm, fm = report(a.name, ref, m, nsk)
        print('reference %s (%d frames); world-space angle error per bone, mean/max degrees:' % (row[7], ref.last_frame))
        print('  ' + '  '.join('%d:%.1f/%.1f' % (b, e[0], e[1]) for b, e in sorted(err.items())))
        print('  all bones: mean %.2f deg (body %.2f, fingers %.2f); hips position error mean %.2f cm max %.2f' % (
            am, bm, fm, hip[0], hip[1]))


if __name__ == '__main__':
    main(sys.argv)
