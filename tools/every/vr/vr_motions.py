# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Motions of EVERY's VR events (premium-event-vr 222_0013/15/16, tgs 219_0000) for New Love Plus+."""
import argparse
import collections
import copy
import json
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths

CLIPS = os.path.join(HERE, 'vr_events', 'clip_events.json')
SLOTS = os.path.join(HERE, 'vr_events', 'motion_slots.json')
STAGING = os.path.join(HERE, 'vr_events', 'motion_staging.json')
OUT = os.path.join(local_paths.WORK, 'nlpp', 'dlc', 'vr_motions')
GIRLS = ['tkn', 'kby', 'ang']
GIRL_INDEX = {'tkn': 0, 'kby': 1, 'ang': 2}
EVENTS = {'premium-event-vr_222_0013_0': 'u', 'premium-event-vr_222_0015_0': 'v',
          'premium-event-vr_222_0016_0': 'h', 'tgs_219_0000_0': 'p1'}
PREFIX = {('tkn', 'u'): 'mu', ('kby', 'u'): 'ru', ('ang', 'u'): 'nu',
          ('tkn', 'v'): 'mv', ('kby', 'v'): 'rv', ('ang', 'v'): 'nv',
          ('tkn', 'h'): 'mh', ('kby', 'h'): 'rh', ('ang', 'h'): 'nh',
          ('tkn', 'p1'): 'mp1', ('kby', 'p1'): 'rp1', ('ang', 'p1'): 'np1'}
TGS_ALIAS = {'b_idle': 'c_idle', 'c': 'd', 'c_idle': 'd_idle', 'da': 'ea', 'db': 'eb', 'e': 'f'}
SKIP_IDS = {962, 1075, 1359, 1360, 1361, 1362, 1363, 1366}


def role_of(girl, ev, clip):
    """clip name -> (slot name, base clip whose motion the slot uses)."""
    if '_item_' in clip:
        return None
    suffix = clip.split('_', 1)[1]
    if ev == 'p1':
        if girl != 'tkn':
            suffix = TGS_ALIAS.get(suffix, suffix)
        m = re.match(r'(wblook_\w+?|wfout_a)_[ab]$', suffix)
        if m:
            base_suffix = m.group(1)
            return '%s.%s' % (ev, base_suffix), '%s_%s' % (PREFIX[(girl, ev)], base_suffix)
    return '%s.%s' % (ev, suffix), clip


def slot_table(clips):
    """{slot: {girl: base clip}} and {clip: slot} from clip_events.json."""
    slots = collections.defaultdict(dict)
    of_clip = {}
    for stem, names in clips['scripts'].items():
        girl, ev = stem[:3], EVENTS[stem[4:]]
        for c in names:
            r = role_of(girl, ev, c)
            if r is None:
                continue
            slots[r[0]][girl] = r[1]
            of_clip[c] = r[0]
    return dict(slots), of_clip


def used_motion_ids():
    import glob
    names = json.load(open(os.path.join(local_paths.WORK, 'consts.json'), encoding='utf-8'))['ScriptMotionList']
    used = set()
    tok = re.compile(r'\b[A-Z][A-Z0-9_]+\b')
    num = re.compile(r'@(?:motion|nextMotion|nextMotionQueue|motionQueue)\((\d+)')
    paths = glob.glob(os.path.join(local_paths.WORK, 'nlpp', 'src', '*', '*.txt')) + \
        glob.glob(os.path.join(local_paths.WORK, 'scripts', '*.txt'))
    for p in paths:
        t = open(p, encoding='utf-8', errors='replace').read()
        for w in set(tok.findall(t)):
            if w in names:
                used.add(names[w])
        used |= {int(x) for x in num.findall(t)}
    return used, {v: k for k, v in names.items()}


def hips_track(clip, step=0.25):
    """[(t, x, y, z)] hips position in Evtrs space (m)."""
    import anim
    h = anim.path_hash('root_joint/Evtrs/Hips')
    out = []
    n = max(1, int(clip.length / step))
    for k in range(n + 1):
        t = min(clip.length, k * step)
        p = clip.sample(t).get(h, {}).get(1)
        if p:
            out.append((t, p[0], p[1], p[2]))
    return out


def posture(track):
    ys = sorted(p[2] for p in track)
    y = min(ys[len(ys) // 2], 0.95)
    return 'stand' if y > 0.75 else 'sit' if y > 0.35 else 'low', round(y, 3)


def cmd_analyse():
    import every_mot as em
    clips = json.load(open(CLIPS, encoding='utf-8'))
    slots, _ = slot_table(clips)
    import motion_dlc
    cands = [(motion_dlc.FIRST_NEW_ID + k, None, []) for k in range(len(slots))]
    print('%d slots, new ids %d..%d' % (len(slots), cands[0][0], cands[-1][0]))
    order = sorted(slots, key=lambda s: (list(EVENTS.values()).index(s.split('.')[0]), s))
    res = {'note': 'vr_motions.py analyse: slot -> motion id (unused NLPP id, per-girl file); per girl: base clip, '
                   'posture (median hips height in m, clamped to standing), anchor = median hips x, z (m, EVERY VR '
                   'space, player at the origin) and yaw (deg) that turns the direction to the player into +z',
           'slots': {}, 'free_ids_left': []}
    tracks = {}
    for s in order:
        for girl, c in slots[s].items():
            if c not in tracks:
                tracks[c] = hips_track(em.load_clip(c))
    for k, s in enumerate(order):
        mid, nm, files = cands[k]
        ent = {'id': mid, 'replaces': nm, 'girls': {}}
        for girl in GIRLS:
            c = slots[s].get(girl)
            if c is None:
                continue
            cl = clips['clips'][c]
            tr = tracks[c]
            pst, y = posture(tr)
            ax = float(np.median([p[1] for p in tr]))
            az = float(np.median([p[3] for p in tr]))
            ent['girls'][girl] = {'clip': c, 'seconds': cl['length'], 'loop': cl['loop'], 'posture': pst,
                                  'hips_y': y, 'anchor': [round(ax, 4), round(az, 4)],
                                  'yaw': round(math.degrees(math.atan2(ax, az)), 1)}
        res['slots'][s] = ent
    res['free_ids_left'] = []
    json.dump(res, open(SLOTS, 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1, sort_keys=True)
    print('wrote', SLOTS)


def ry(phi):
    c, s = math.cos(phi), math.sin(phi)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])


_ctx = {}


def reduce_keys_fast(series, tol):
    """every_mot.reduce_keys with the same result, without its quadratic cost: the Hermite error of a segment is computed with numpy in one go and kept per segment, so adding a key only re-evaluates the two halves of the split segment."""
    import heapq
    a = np.array(series, dtype=float)
    n = len(a)
    if n == 1:
        return [0], np.zeros_like(a)
    slope = np.zeros_like(a)
    slope[1:-1] = (a[2:] - a[:-2]) / 2.0
    slope[0] = a[1] - a[0]
    slope[-1] = a[-1] - a[-2]
    tol = np.array(tol, dtype=float)

    def worst(k0, k1):
        if k1 - k0 < 2:
            return None
        d = float(k1 - k0)
        f = np.arange(k0 + 1, k1)
        s = (f - k0) / d
        s2 = s * s
        s3 = s2 * s
        v = (((2 * s3 - 3 * s2 + 1)[:, None] * a[k0] + ((s3 - 2 * s2 + s) * d)[:, None] * slope[k0]) +
             (-2 * s3 + 3 * s2)[:, None] * a[k1]) + ((s3 - s2) * d)[:, None] * slope[k1]
        e = np.max(np.abs(v - a[f]) / tol, axis=1)
        i = int(np.argmax(e))
        return float(e[i]), int(f[i])

    keys = [0, n - 1]
    heap = []
    w = worst(0, n - 1)
    if w:
        heap.append((-w[0], w[1], 0, n - 1))
    while heap:
        ne, wf, k0, k1 = heapq.heappop(heap)
        if -ne <= 1.0:
            break
        keys.append(wf)
        for s0, s1 in ((k0, wf), (wf, k1)):
            w = worst(s0, s1)
            if w:
                heapq.heappush(heap, (-w[0], w[1], s0, s1))
    return sorted(keys), slope


def _setup():
    if _ctx:
        return _ctx
    import every_mot as em
    if os.environ.get('VR_SLOW_REDUCE') != '1':
        em.reduce_keys = reduce_keys_fast
    _ctx['em'] = em
    _ctx['nsk'] = em.NlppSkeleton()
    _ctx['esk'] = em.EverySkeleton('vm')
    _ctx['tmpl'] = em.load_template('m_00000_41')[0]
    _ctx['cal'] = em.Calibration(_ctx['esk'], _ctx['nsk'], em.CALIB)
    return _ctx


HEAD_TWIST_MAX = math.radians(35.0)
NECK_SHARE = 0.35
HAND_TWIST_MAX = math.radians(30.0)
FORE_TWIST_MAX = math.radians(45.0)
ARMS = ((28, 31), (40, 43))


def rot_axis(axis, a):
    c, s = math.cos(a), math.sin(a)
    if axis == 0:
        return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])
    if axis == 1:
        return ry(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def swing_twist(L, axis):
    """L = swing @ R_axis(twist)."""
    w = math.sqrt(max(0.0, 1.0 + L[0, 0] + L[1, 1] + L[2, 2])) / 2.0
    v = np.array([L[2, 1] - L[1, 2], L[0, 2] - L[2, 0], L[1, 0] - L[0, 1]])
    if w > 1e-6:
        v = v / (4.0 * w)
    else:
        k = int(np.argmax(np.diag(L)))
        v = np.zeros(3)
        v[k] = math.sqrt(max(0.0, (1.0 + L[k, k]) / 2.0))
        for j in range(3):
            if j != k:
                v[j] = (L[k, j] + L[j, k]) / (4.0 * v[k])
    tw = 2.0 * math.atan2(v[axis], w)
    tw = (tw + math.pi) % (2 * math.pi) - math.pi
    return L @ rot_axis(axis, -tw), tw


def clamp(x, lim):
    return max(-lim, min(lim, x))


def redistribute_twist(frames, em):
    """frames: retarget_frames output (bone -> (euler, translation))."""
    prev = {}

    def put(fr, bid, L):
        e = em.mat_euler(L, prev.get(bid, fr[bid][0]))
        prev[bid] = e
        fr[bid] = (e, fr[bid][1])

    for fr in frames:
        if 32 in fr and 33 in fr:
            L32, L33 = em.euler_mat(*fr[32][0]), em.euler_mat(*fr[33][0])
            S_h, tau = swing_twist(L32 @ L33, 1)
            tau = clamp(tau, HEAD_TWIST_MAX)
            S_n, _ = swing_twist(L32, 1)
            L32n = S_n @ ry(NECK_SHARE * tau)
            put(fr, 32, L32n)
            put(fr, 33, L32n.T @ (S_h @ ry(tau)))
        for fb, hb in ARMS:
            if fb not in fr or hb not in fr:
                continue
            Lf, Lh = em.euler_mat(*fr[fb][0]), em.euler_mat(*fr[hb][0])
            _, th = swing_twist(Lh, 0)
            ef = clamp(th - clamp(th, HAND_TWIST_MAX), FORE_TWIST_MAX)
            Lh2 = rot_axis(0, -ef) @ Lh
            S2, th2 = swing_twist(Lh2, 0)
            put(fr, fb, Lf @ rot_axis(0, ef))
            put(fr, hb, S2 @ rot_axis(0, clamp(th2, HAND_TWIST_MAX)))
    return frames


MOVE_SPEED = 20.0
MIN_PHASE = 0.6
SMOOTH = 0.25
STAND_Y, SIT_Y = 62.0, 23.0


def gauss_smooth(a, sigma):
    if sigma <= 0 or len(a) < 3:
        return np.array(a, float)
    r = int(3 * sigma) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    pad = np.pad(np.asarray(a, float), [(r, r)] + [(0, 0)] * (np.ndim(a) - 1), mode='edge')
    if np.ndim(a) == 1:
        return np.convolve(pad, k, mode='valid')
    return np.stack([np.convolve(pad[:, j], k, mode='valid') for j in range(pad.shape[1])], 1)


def face_yaws(frames, em):
    """per frame: yaw (rad, about +y, 0 = facing +z) of the head's forward direction."""
    chain = (11, 12, 19, 20, 21, 32, 33)
    out = []
    for fr in frames:
        W = np.eye(3)
        for b in chain:
            if b in fr:
                W = W @ em.euler_mat(*fr[b][0])
        f = W @ np.array([0.0, 0.0, 1.0])
        out.append(math.atan2(f[0], f[2]))
    return np.array(out)


def circ_mean(a):
    return math.atan2(float(np.mean(np.sin(a))), float(np.mean(np.cos(a))))


def posture_of(y):
    return 'stand' if y > STAND_Y else 'sit' if y > SIT_Y else 'low'


def stationary_runs(P, fps):
    """P: (n, 2) hips x, z (cm) -> smoothed path (n, 2) and the stationary runs [(first frame, end frame)]: smoothed hips speed below MOVE_SPEED for MIN_PHASE s."""
    n = len(P)
    Ps = gauss_smooth(P, SMOOTH * fps)
    v = np.zeros(n)
    if n > 1:
        v[1:-1] = np.linalg.norm(Ps[2:] - Ps[:-2], axis=1) * fps / 2.0
        v[0], v[-1] = v[1] if n > 2 else 0.0, v[-2] if n > 2 else 0.0
    still = v < MOVE_SPEED
    runs, f = [], 0
    while f < n:
        g = f
        while g < n and still[g] == still[f]:
            g += 1
        if still[f] and (g - f) >= MIN_PHASE * fps:
            runs.append((f, g))
        f = g
    return Ps, runs


def plan_staging(P, Y, yaw, fps):
    """P: (n, 2) hips x, z (cm), Y: hips heights, yaw: face yaws -> per-frame anchor (n, 2), per-frame turn (n,) and phases [(t0, t1, posture, hips height)] (s)."""
    n = len(P)
    Ps, runs = stationary_runs(P, fps)
    if not runs:
        A = gauss_smooth(P, 1.0 * fps)
        phi = np.full(n, circ_mean(yaw))
        y = float(np.median(Y))
        return A, phi, [(0.0, (n - 1) / fps, posture_of(y), round(y, 1))]
    anc, tur, phases = [], [], []
    for f0, f1 in runs:
        anc.append(np.median(P[f0:f1], axis=0))
        seg = yaw[f0:f1]
        r = math.hypot(float(np.mean(np.sin(seg))), float(np.mean(np.cos(seg))))
        if r < 0.5:
            seg = yaw[f0:min(f1, f0 + int(0.5 * fps) + 1)]
        tur.append(circ_mean(seg))
        y = float(np.median(Y[f0:f1]))
        phases.append([f0 / fps, (f1 - 1) / fps, posture_of(y), round(y, 1)])
    A = np.zeros((n, 2))
    phi = np.zeros(n)
    for k, (f0, f1) in enumerate(runs):
        A[f0:f1] = anc[k]
        phi[f0:f1] = tur[k]
        g0 = 0 if k == 0 else runs[k - 1][1]
        if k == 0:
            A[:f0] = anc[0] + (Ps[:f0] - Ps[f0])
            phi[:f0] = tur[0]
        else:
            m = f0 - g0
            d = (tur[k] - tur[k - 1] + math.pi) % (2 * math.pi) - math.pi
            c0, c1 = anc[k - 1] - Ps[g0 - 1], anc[k] - Ps[f0]
            for j in range(m):
                s = (j + 1) / (m + 1)
                s = s * s * (3 - 2 * s)
                A[g0 + j] = Ps[g0 + j] + c0 + s * (c1 - c0)
                phi[g0 + j] = tur[k - 1] + s * d
    g = runs[-1][1]
    A[g:] = anc[-1] + (Ps[g:] - Ps[g - 1])
    phi[g:] = tur[-1]
    for k in range(1, len(phases)):
        phases[k][0] = runs[k - 1][1] / fps
    phases[0][0] = 0.0
    A, phi = limit_rates(A, phi, Ps, fps)
    return A, phi, [tuple(p) for p in phases]


MAX_TURN_RATE = 45.0
MAX_SHIFT_RATE = 25.0
RATE_SIGMAS = (0.0, 0.3, 0.5, 0.8, 1.2, 1.8, 2.5)


def rates(off, phi, fps):
    t = np.degrees(np.abs(np.diff(phi))).max(initial=0.0) * fps
    v = np.linalg.norm(np.diff(off, axis=0), axis=1).max(initial=0.0) * fps
    return t, v


def limit_rates(A, phi, Ps, fps):
    off0 = A - Ps
    ph0 = np.unwrap(phi)
    for sg in RATE_SIGMAS:
        off = gauss_smooth(off0, sg * fps)
        ph = gauss_smooth(ph0, sg * fps)
        t, v = rates(off, ph, fps)
        if t <= MAX_TURN_RATE and v <= MAX_SHIFT_RATE:
            break
    return Ps + off, ph


def stage_frames(frames, em, cal, fps):
    """re-anchor every frame (hips translation and rotation, bone 12) -> phases."""
    P = np.array([[fr[12][1][0], fr[12][1][2]] for fr in frames])
    Y = np.array([fr[12][1][1] for fr in frames])
    yaw = face_yaws(frames, em)
    A, phi, phases = plan_staging(P, Y, yaw, fps)
    base = np.array([cal.hip_a[0], 0.0, cal.hip_a[2]])
    ymax = cal.hip_a[1] + 10.0
    prev = None
    for k, fr in enumerate(frames):
        e, t = fr[12]
        R = ry(-phi[k])
        e2 = em.mat_euler(R @ em.euler_mat(*e), prev)
        prev = e2
        t2 = R @ np.array([t[0] - A[k][0], 0.0, t[2] - A[k][1]]) + base
        t2[1] = min(t[1], ymax)
        fr[12] = (e2, t2)
    return phases


SCENE_SPACE = {'kby': ('rh_',)}
SCENE_HIP_Y_SCALE = 0.94


VR_SCRIPTS = os.path.join(local_paths.WORK, 'scripts')


PACK_ONCE, PACK_LOOP, PACK_HOLD = 0, 1, 2


def finish_keys():
    """{(slot, girl)} whose clip (or a clip sharing the slot) has a FinishMotion handler."""
    clips = json.load(open(CLIPS, encoding='utf-8'))
    fin = finish_clips()
    out = set()
    for stem, names in clips['scripts'].items():
        girl, ev = stem[:3], EVENTS[stem[4:]]
        for c in names:
            r = role_of(girl, ev, c)
            if r is not None and c in fin:
                out.add((r[0], girl))
    return out


def pack_kinds(slots):
    """{clip file stem: MotionList category} for every converted clip."""
    fin = finish_keys()
    out = {}
    for s, ent in slots['slots'].items():
        for girl, g in ent['girls'].items():
            if g['loop']:
                out[g['clip']] = PACK_LOOP
            elif (s, girl) in fin:
                out[g['clip']] = PACK_ONCE
            else:
                out[g['clip']] = PACK_HOLD
    return out


def companion_paths(clip, kind):
    """(body parts, skirt parts) file paths of a clip in play order."""
    parts = [os.path.join(OUT, clip + '.mot')]
    if kind == PACK_HOLD:
        parts.append(os.path.join(OUT, clip + '_hold.mot'))
    skirts = [p[:-4] + '_skirt.mot' for p in parts]
    return parts, skirts


def held_pose(m):
    """single-pose Mot (lastFrame 0) of the last frame of Mot m, same tracks and channels."""
    import mot as motmod
    tracks = []
    for t, tr in enumerate(m.tracks):
        tracks.append((tr.bone, {ch: float(m.sample(t, ch, m.last_frame)) for ch in tr.channels}))
    return motmod.build(tracks, 0)


def make_companions(job):
    """job = (clip, kind) -> (clip, kind, [written file, bytes], max sit weight)."""
    import every_mot as em
    import mot as motmod
    import skirt_mot
    clip, kind = job
    parts, skirts = companion_paths(clip, kind)
    body = motmod.parse(open(parts[0], 'rb').read())
    nsk = em.NlppSkeleton()
    sol = skirt_mot.Solver(nsk)
    written = []
    if kind == PACK_HOLD:
        data = held_pose(body).encode()
        open(parts[1], 'wb').write(data)
        written.append((parts[1], len(data)))
    for p in (os.path.join(OUT, clip + '_hold.mot'),):
        if kind != PACK_HOLD and os.path.exists(p):
            os.remove(p)
    sit = max(skirt_mot.sit_profile(body, nsk, sol))
    stale = [os.path.join(OUT, clip + x) for x in ('_skirt.mot', '_hold_skirt.mot')]
    if sit >= skirt_mot.NEED_SIT:
        curves = skirt_mot.skirt_curves(body, nsk, sol)
        for tol in (skirt_mot.TOL_ROT, 0.02, 0.035, 0.06):
            sm = skirt_mot.make_skirt(body, nsk, sol, tol=tol, reduce=reduce_keys_fast, curves=curves)
            data = sm.encode()
            if len(data) <= MAX_MOT_BYTES:
                break
        open(skirts[0], 'wb').write(data)
        written.append((skirts[0], len(data)))
        if kind == PACK_HOLD:
            data = held_pose(sm).encode()
            open(skirts[1], 'wb').write(data)
            written.append((skirts[1], len(data)))
        stale = [p for p in stale if p not in skirts]
    for p in stale:
        if os.path.exists(p):
            os.remove(p)
    return clip, kind, written, sit


def cmd_companions(jobs, only=None, force=False, slots=None):
    """held-pose and skirt parts for the converted clips whose companions are missing or older than the body file (all with force)."""
    slots = slots or json.load(open(SLOTS, encoding='utf-8'))
    kinds = pack_kinds(slots)
    todo = []
    for clip, kind in sorted(kinds.items()):
        body = os.path.join(OUT, clip + '.mot')
        if not os.path.exists(body) or (only and clip not in only):
            continue
        parts, skirts = companion_paths(clip, kind)
        stamp = os.path.join(OUT, clip + '.companions')
        if force or not os.path.exists(stamp) or os.path.getmtime(stamp) < os.path.getmtime(body):
            todo.append((clip, kind))
    print('%d clips: held-pose / skirt parts' % len(todo))

    def done(r):
        clip, kind, written, sit = r
        open(os.path.join(OUT, clip + '.companions'), 'w').write(
            'category %d, max sit weight %.2f\n%s\n' % (kind, sit, '\n'.join('%s %d' % (os.path.basename(p), n)
                                                                         for p, n in written)))
        print('  %s: category %d, sit %.2f, %s' % (clip, kind, sit, ', '.join(
            '%s %d B' % (os.path.basename(p), n) for p, n in written) or '-'), flush=True)

    if jobs > 1 and len(todo) > 1:
        import multiprocessing
        with multiprocessing.Pool(jobs) as pool:
            for r in pool.imap_unordered(make_companions, todo):
                done(r)
    else:
        for j in todo:
            done(make_companions(j))


def finish_clips():
    """clips that some EVERY VR script handles with FinishMotion[clip]."""
    import glob
    out = set()
    for p in glob.glob(os.path.join(VR_SCRIPTS, '*_premium-event-vr_222_00*_0.txt')) +             glob.glob(os.path.join(VR_SCRIPTS, '*_tgs_219_0000_0.txt')):
        out |= set(re.findall(r'FinishMotion\[(\w+)\]', open(p, encoding='utf-8', errors='replace').read()))
    return out


def scene_space(clip):
    """True for a clip converted in EVERY scene space (no staging)."""
    return any(clip.startswith(p) for pfx in SCENE_SPACE.values() for p in pfx)


def scene_frames(frames, cal, fps):
    """scene space: keep the placement, scale the vertical hips offset -> phases [[t0, t1, posture, hips height]] (the head positions are added from the written file)."""
    ya = cal.hip_a[1]
    for fr in frames:
        e, t = fr[12]
        t2 = np.array(t, float)
        t2[1] = ya + SCENE_HIP_Y_SCALE * (t2[1] - ya)
        fr[12] = (e, t2)
    P = np.array([[fr[12][1][0], fr[12][1][2]] for fr in frames])
    Y = np.array([fr[12][1][1] for fr in frames])
    n = len(P)
    _, runs = stationary_runs(P, fps)
    if not runs:
        runs = [(0, n)]
    phases = []
    for k, (f0, f1) in enumerate(runs):
        y = float(np.median(Y[f0:f1]))
        phases.append([0.0 if k == 0 else runs[k - 1][1] / fps, (f1 - 1) / fps, posture_of(y), round(y, 1),
                       (f0, f1)])
    return phases


def head_positions(data, phases, step=5):
    """median head (bone 33) position, NLPP cm, of each phase's stationary frames in the written .mot."""
    import every_mot as em
    import mot as motmod
    ctx = _setup()
    m = motmod.parse(data)
    nsk = ctx['nsk']
    out = []
    for t0, t1, pst, y, (f0, f1) in phases:
        pts = []
        for f in range(f0, max(f0 + 1, f1), step):
            R, T = em.mot_pose(m, nsk, min(f, m.last_frame))
            pts.append(T[nsk.index[33]])
        out.append([t0, t1, pst, y, [round(float(v), 1) for v in np.median(np.array(pts), axis=0)]])
    return out


MAX_MOT_BYTES = 240000
TOL_ROT_STEPS = (0.002, 0.004, 0.007, 0.012, 0.02, 0.035)


def convert_one(job):
    """job = (clip, anchor_x, anchor_z, out path) -> (clip, frames, bytes, seconds, phases)."""
    clip_name, ax, az, out = job
    ctx = _setup()
    em, esk, cal = ctx['em'], ctx['esk'], ctx['cal']
    orig = em.retarget_frames
    staged = {}

    scene = scene_space(clip_name)

    def patched(clip, esk_, nsk, template, nframes, cal_, drive):
        frames = orig(clip, esk_, nsk, template, nframes, cal_, drive)
        redistribute_twist(frames, em)
        if scene:
            staged['phases'] = scene_frames(frames, cal, em.FPS)
        else:
            staged['phases'] = stage_frames(frames, em, cal, em.FPS)
        staged['frames'] = copy.deepcopy(frames)
        return frames

    em.retarget_frames = patched
    try:
        clip = em.load_clip(clip_name)
        length = clip.length
        for k, tol in enumerate(TOL_ROT_STEPS):
            m = em.convert(clip, esk, ctx['nsk'], ctx['tmpl'], cal, tol_rot=tol)
            data = m.encode()
            if len(data) <= MAX_MOT_BYTES:
                break
            if k == 0:
                frames = staged['frames']
                em.retarget_frames = lambda *a: copy.deepcopy(frames)
    finally:
        em.retarget_frames = orig
    open(out, 'wb').write(data)
    phases = head_positions(data, staged['phases']) if scene else staged['phases']
    return clip_name, m.last_frame, len(data), length, phases, tol


def cmd_convert(jobs, only, force):
    slots = json.load(open(SLOTS, encoding='utf-8'))
    anchor = {}
    for ent in slots['slots'].values():
        for g in ent['girls'].values():
            anchor[g['clip']] = g['anchor']
    os.makedirs(OUT, exist_ok=True)
    todo = []
    for s, ent in slots['slots'].items():
        for girl, g in ent['girls'].items():
            c = g['clip']
            out = os.path.join(OUT, c + '.mot')
            if only and c not in only:
                continue
            if os.path.exists(out) and not force:
                continue
            todo.append((c, anchor[c][0], anchor[c][1], out))
    todo.sort(key=lambda j: -slots_seconds(slots, j[0]))
    print('%d clips to convert with %d workers' % (len(todo), jobs))
    staging = json.load(open(STAGING, encoding='utf-8')) if os.path.exists(STAGING) else {}
    clips = staging.setdefault('clips', {})

    def done(r):
        clips[r[0]] = [list(p) for p in r[4]]
        print('  %s: %d frames, %d bytes (tol %.3f rad), phases %s' % (
            r[0], r[1], r[2], r[5], ' '.join('%.1f:%s' % (p[0], p[2]) for p in r[4])), flush=True)

    if todo:
        if jobs > 1:
            import multiprocessing
            with multiprocessing.Pool(jobs) as pool:
                for r in pool.imap_unordered(convert_one, todo):
                    done(r)
        else:
            for j in todo:
                done(convert_one(j))
    staging['note'] = ('vr_motions.py convert: per clip the stationary phases [start s, end s, posture, '
                       'median hips height cm] that stage_frames centred in front of the camera; '
                       'vr_adapt.py sets the camera of each phase (CAMERA by posture) at its start. '
                       'Clips in scene_space keep EVERY\'s room placement (no staging); their phases '
                       'carry a 5th value, the median head position (NLPP cm, room frame), from which '
                       'vr_adapt.py picks the VR viewpoint camera (room3d.py)')
    staging['clips'] = dict(sorted(clips.items()))
    staging['scene_space'] = sorted(c for c in staging['clips'] if scene_space(c))
    json.dump(staging, open(STAGING, 'w', encoding='utf-8', newline='\n'), indent=1)
    cmd_companions(jobs, slots=slots)
    write_manifest(slots)


def slots_seconds(slots, clip):
    for ent in slots['slots'].values():
        for g in ent['girls'].values():
            if g['clip'] == clip:
                return g['seconds']
    return 0


def current_tables(ids):
    """{id: {motion_file, record, category}} from img.bin's MotionList / Script2Motion, when all 9 blocks agree (they do for the chosen ids)."""
    try:
        import motion_dlc
        import unpack_img
        img = unpack_img.Img(unpack_img.DEFAULT_IMG)
        _, t = motion_dlc.load_tables(img)
    except (OSError, ImportError):
        return {}
    out = {}
    for i in set(ids):
        if i >= t.n:
            continue
        files = {t.map[b][i][0] for b in range(9)}
        if len(files) == 1:
            f = files.pop()
            out[i] = {'motion_file': f, 'record': t.files[f][0], 'category': t.files[f][1]}
    return out


def write_manifest(slots):
    import mot
    kinds = pack_kinds(slots)
    rows = []
    for s, ent in sorted(slots['slots'].items(), key=lambda kv: kv[1]['id']):
        for girl in GIRLS:
            g = ent['girls'].get(girl)
            if g is None:
                continue
            path = os.path.join(OUT, g['clip'] + '.mot')
            frames = mot.parse(open(path, 'rb').read()).last_frame if os.path.exists(path) else None
            kind = kinds[g['clip']]
            parts, skirts = companion_paths(g['clip'], kind)
            have = frames is not None and all(os.path.exists(p) for p in parts)
            skirts = skirts if have and all(os.path.exists(p) for p in skirts) else []
            rows.append({'id': ent['id'], 'slot': s, 'girl': girl, 'girl_index': GIRL_INDEX[girl],
                         'clip': g['clip'], 'file': os.path.basename(path) if frames is not None else None,
                         'frames': frames, 'seconds': g['seconds'], 'loop': g['loop'],
                         'replaces': ent['replaces'], 'pack_category': kind,
                         'parts': [os.path.basename(p) for p in parts] if have else None,
                         'skirts': [os.path.basename(p) for p in skirts]})
    tables = current_tables([r['id'] for r in rows])
    for r in rows:
        r.update(tables.get(r['id'], {}))
    json.dump({'note': 'vr_motions.py: one motion id per slot, one motion per girl: pack_category = the '
                       'MotionList category to set, parts = its body parts in play order (category 0: the clip; '
                       '1: the clip as a loop; 2: the clip + its held last pose), skirts = one skirt part per body '
                       'part to pack after them (empty: none), see vr_motions.py "Pack layout"; file = the first '
                       'part. Today every one of these ids points to one file (motion_file, img.bin record, '
                       'category) in all 9 Script2Motion blocks, and no other id uses that file. '
                       'One girl, no new records: replace that record with her PACK (category -> pack_category). '
                       'All three girls: keep it for one girl and give the other two girls new MotionList '
                       'files (new records) in their blocks ware*3+girl, wares 0-2. Loops: the MotionList '
                       'category is NLPP\'s loop flag (code.bin 0x7255e4); loop clips are category 1 and the '
                       'scripts never wait for them to end.',
               'motions': rows}, open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8'), indent=1)
    with open(os.path.join(OUT, 'manifest.tsv'), 'w', encoding='utf-8') as f:
        f.write('id\tslot\tgirl\tclip\tfile\tframes\tseconds\tloop\treplaces\tmotion_file\trecord\tcategory'
                '\tpack_category\tparts\tskirts\n')
        for r in rows:
            f.write('%d\t%s\t%s\t%s\t%s\t%s\t%.3f\t%d\t%s\t%s\t%s\t%s\t%d\t%s\t%s\n' % (
                r['id'], r['slot'], r['girl'], r['clip'], r['file'], r['frames'], r['seconds'], r['loop'],
                r['replaces'], r.get('motion_file'), r.get('record'), r.get('category'), r['pack_category'],
                ','.join(r['parts'] or []), ','.join(r['skirts'])))
    done = sum(1 for r in rows if r['frames'] is not None)
    size = sum(os.path.getsize(os.path.join(OUT, f)) for r in rows for f in (r['parts'] or []) + r['skirts'])
    open(os.path.join(OUT, 'README.txt'), 'w', encoding='utf-8').write(
        'EVERY VR/TGS motions for NLPP (tools/every/vr/vr_motions.py)\n'
        '%d slots = %d motion ids, %d .mot files (%d converted, %.1f MB)\n'
        'manifest.tsv: id, slot, girl, EVERY clip, file, frames (30 fps), seconds, loop, NLPP motion name the id had,\n'
        'and what the id uses today in all 9 Script2Motion blocks: MotionList file, img.bin record, category;\n'
        'pack_category, parts, skirts: the MotionList category to set and the PACK entries (body parts in play\n'
        'order, then one skirt part per body part when skirts is not empty; vr_motions.py "Pack layout").\n'
        'One girl (e.g. Rinko only): replace each id\'s record with that PACK, category -> pack_category.\n'
        'All girls: keep that record for one girl; for the other two add MotionList files (new records) and point\n'
        'Script2Motion[ware*3 + girl][id] (wares 0-2) at them. The scripts in work/nlpp/dlc/vr_events/ call\n'
        '@motion(id); ids from tools/every/vr/vr_events/motion_slots.json (docs/research/every/every-vr-events.md).\n'
        % (len(slots['slots']), len(slots['slots']), len(rows), done, size / 1e6))
    print('manifest: %d rows, %d converted, %.1f MB' % (len(rows), done, size / 1e6))


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['analyse', 'convert', 'companions', 'manifest'])
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('--only')
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args(argv[1:])
    if a.cmd == 'analyse':
        cmd_analyse()
    elif a.cmd == 'convert':
        cmd_convert(a.jobs, set(a.only.split(',')) if a.only else None, a.force)
    elif a.cmd == 'companions':
        cmd_companions(a.jobs, set(a.only.split(',')) if a.only else None, a.force)
        write_manifest(json.load(open(SLOTS, encoding='utf-8')))
    else:
        write_manifest(json.load(open(SLOTS, encoding='utf-8')))


if __name__ == '__main__':
    main(sys.argv)
