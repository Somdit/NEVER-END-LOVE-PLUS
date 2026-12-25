# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""LovePlus Arcade motion (.pc.anm + .pc.vanm) -> New Love Plus+ .mot."""
import argparse
import json
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import anm
import local_paths
import mot
from common import REPO, WORK
from ifs import IFS
from every_mot import (NlppSkeleton, euler_mat, mat_euler, qmat, reduce_keys,
                       mot_pose, angle, plot as nlpp_plot)

IMG = mot.IMG_DIR
OUT = local_paths.ARCADE_MOT
HANDS_JSON = os.path.join(HERE, "arcade_hands.json")
SPEED = 0.375
TEMPLATE = "m_00000_41"

ARC_BONES = [
    "Hips", "Spine", "skirt_rf_01", "skirt_rb_01", "skirt_lf_01", "skirt_lb_01", "RightUpLeg", "LeftUpLeg",
    "Spine1", "skirt_rf_02", "skirt_rb_02", "skirt_lf_02", "skirt_lb_02", "RightLeg", "LeftLeg", "Spine2",
    "skirt_rf_03", "skirt_lf_03", "RightFoot", "LeftFoot", "Neck", "RightShoulder", "LeftShoulder", "rBreast",
    "lBreast", "scarf_01", "mp_01", "Head", "RightArm", "LeftArm", "scarf_02", "mp_02", "hair_lb_01",
    "hair_lf_01", "hair_f", "hair_rf_01", "hair_b_01", "ribon", "hair_rb_01", "hairT_lb_01", "hairT_rb_01",
    "rpig", "hair_ff_01", "lpig", "RightForearm", "LeftForearm", "scarf_03", "hair_lb_02", "hair_lf_02",
    "hair_rf_02", "hair_b_02", "lrib_01", "rrib_01", "hair_rb_02", "hairT_lb_02", "hairT_rb_02", "hair_ff_02",
    "RightHand", "LeftHand"]
A = {n: i for i, n in enumerate(ARC_BONES)}

BONE_MAP = {
    12: A["Hips"],
    13: A["LeftUpLeg"], 14: A["LeftLeg"], 15: A["LeftFoot"],
    16: A["RightUpLeg"], 17: A["RightLeg"], 18: A["RightFoot"],
    19: A["Spine"], 20: A["Spine1"], 21: A["Spine2"], 32: A["Neck"], 33: A["Head"],
    22: A["LeftShoulder"], 23: A["LeftArm"], 28: A["LeftForearm"], 31: A["LeftHand"],
    34: A["RightShoulder"], 35: A["RightArm"], 40: A["RightForearm"], 43: A["RightHand"],
}
BODY = sorted(BONE_MAP)
FINGERS = {0: list(range(137, 152)), 1: list(range(274, 289))}
GIRLS = {"m": 0, "r": 1, "n": 2}
NAME_RE = re.compile(r"^(ds0|am[af]\d\d)_([mrn])_(\d{4})_(\d\d)$")


class ArcadeIndex:
    """name (without .pc.anm) -> (girl, ifs path, anm entry, vanm entry)."""

    def __init__(self):
        self.items = {}
        self._ifs = {}
        for girl, p in anm.motion_ifs():
            ifs = IFS(p)
            ent = {e[0]: e for e in ifs.files}
            for nm, e in ent.items():
                if nm.endswith(".pc.anm"):
                    base = nm[:-7]
                    self.items[base] = (girl, p, e, ent.get(base + ".pc.vanm"))

    def load(self, name):
        girl, p, e, ve = self.items[name]
        ifs = self._ifs.get(p) or IFS(p)
        self._ifs = {p: ifs}
        a = anm.Anm(ifs.read(e), name)
        v = anm.Anm(ifs.read(ve), name + ".vanm") if ve else None
        return a, v


def nlpp_name(arc_name):
    """ds0_r_0124_10 -> m_01241_10 (NLPP's file of the same motion), else None."""
    m = NAME_RE.match(arc_name)
    if not m or m.group(1) != "ds0":
        return None
    return "m_%s%d_%s" % (m.group(3), GIRLS[m.group(2)], m.group(4))


class NlppIndex:
    def __init__(self):
        self.path = {}
        for line in open(os.path.join(IMG, "index.tsv"), encoding="utf-8"):
            r = line.rstrip("\n").split("\t")
            if len(r) > 7 and r[5] == "mot":
                self.path[r[4][:-4]] = os.path.join(IMG, r[7])

    def load(self, name):
        return mot.parse(open(self.path[name], "rb").read())


def template_consts(template):
    out = {}
    for t, tr in enumerate(template.tracks):
        for ch in tr.channels:
            out[(tr.bone, ch)] = template.keys(t, ch)[0][1]
    return out


def load_hands(path=HANDS_JSON):
    """{side: {shape: {bone: (rx, ry, rz)}}}."""
    if not os.path.exists(path):
        return {}
    j = json.load(open(path))
    return {int(s): {int(h): {int(b): tuple(e) for b, e in bones.items()} for h, bones in shapes.items()}
            for s, shapes in j["shapes"].items()}


def frame_count(a, speed=SPEED):
    return max(1, int(math.ceil(a.last_frame * speed - 1e-6)))


HIP_DY = {"m": 0.0, "r": 5.989, "n": -1.172}
ROOT_MIN = 40.0


LOOP_PARTS = {"10", "21", "31", "41", "43", "62", "72"}


def is_loop(name):
    return name[-2:] in LOOP_PARTS


def sample_frames(a, v, hands, girl="m", speed=SPEED, fingers=True, root=None, loop=False):
    """per NLPP frame: {bone: (euler or None, translation or None)}."""
    rtracks = {b: a.rot(i) for b, i in BONE_MAP.items()}
    htrans = a.trans(A["Hips"])
    if loop and a.last_frame:
        p = max(1, int(round(a.last_frame * speed)))
        times = [f * a.last_frame / float(p) for f in range(p)]
    else:
        n = frame_count(a, speed) if a.last_frame else 0
        times = [min(f / speed, a.last_frame) for f in range(n + 1)]
    hips = None
    if htrans is not None:
        dy = HIP_DY.get(girl, 0.0)
        hips = [list(htrans.sample(fa)) for fa in times]
        for h in hips:
            h[1] += dy
        if root is None:
            root = max(math.hypot(h[0], h[2]) for h in hips) > ROOT_MIN
    root = bool(root and hips)
    out = []
    prev = {}
    for k, fa in enumerate(times):
        fr = {}
        for b in BODY:
            tr = rtracks[b]
            q = tr.sample(fa) if tr is not None else (0.0, 0.0, 0.0, 1.0)
            e = mat_euler(qmat(q), prev.get(b))
            prev[b] = e
            fr[b] = (e, None)
        if hips:
            h = hips[k]
            if root:
                fr[11] = (None, (h[0], 0.0, h[2]))
                fr[12] = (fr[12][0], (0.0, h[1], 0.0))
            else:
                fr[12] = (fr[12][0], tuple(h))
        if fingers and v is not None and hands:
            shapes = v.hands(fa)
            for side in (0, 1):
                pose = hands.get(side, {}).get(shapes[side])
                if pose is None:
                    continue
                for b in FINGERS[side]:
                    if b in pose:
                        e = pose[b]
                        if b in prev:
                            e = tuple(x + 2 * math.pi * round((p - x) / (2 * math.pi)) for x, p in zip(e, prev[b]))
                        prev[b] = e
                        fr[b] = (e, None)
        out.append(fr)
    return out


def convert(a, v, nsk, template, hands=None, girl="m", speed=SPEED, tol_rot=0.002, tol_trans=0.05,
            const_eps=1e-5, fingers=True, root=None, loop=None):
    """arcade motion -> Mot (the template's track list, plus bone 11 first when the motion has root motion; the template's constants for bones the arcade does not drive)."""
    tconst = template_consts(template)
    if loop is None:
        loop = is_loop(a.name)
    frames = sample_frames(a, v, hands or {}, girl, speed, fingers, root, loop)
    n = len(frames) - 1
    bones = [tr.bone for tr in template.tracks]
    if 11 in frames[0] and 11 not in bones:
        bones = [11] + bones
    tmpl = {tr.bone: t for t, tr in enumerate(template.tracks)}
    tracks = []
    for bid in bones:
        driven = any(bid in fr for fr in frames)
        if not driven:
            t = tmpl[bid]
            chans = {ch: template.keys(t, ch)[0][1] for ch in template.tracks[t].channels}
            tracks.append((bid, chans))
            continue
        if bid == 11:
            names = ["tx", "tz"]
        elif bid == 12 and frames[0][12][1] is not None:
            names = ["tx", "ty", "tz", "rx", "ry", "rz"]
        else:
            names = ["rx", "ry", "rz"]
        series = []
        for fr in frames:
            if bid in fr:
                e, tv = fr[bid]
            else:
                rest = nsk.bones[nsk.index[bid]][3]
                e = tuple(tconst.get((bid, mot.CH[c]), rest[k]) for k, c in enumerate(("rx", "ry", "rz")))
                tv = None
            row = []
            for nm in names:
                if nm[0] == "t":
                    row.append(tv["xyz".index(nm[1])])
                else:
                    row.append(e["xyz".index(nm[1])])
            series.append(row)
        arr = np.array(series)
        chans = {}
        live = []
        for c, nm in enumerate(names):
            if np.ptp(arr[:, c]) < const_eps:
                chans[mot.CH[nm]] = float(arr[0, c])
            else:
                live.append(c)
        if live:
            tol = [tol_trans if names[c].startswith("t") else tol_rot for c in live]
            keys, slope = reduce_keys_fast(arr[:, live], tol)
            for j, c in enumerate(live):
                chans[mot.CH[names[c]]] = [(k, float(arr[k, c]), float(slope[k, j]), float(slope[k, j]))
                                           for k in keys]
        tracks.append((bid, chans))
    return mot.build(tracks, n)


def reduce_keys_fast(a, tol):
    """every_mot.reduce_keys, vectorised per segment (same result)."""
    a = np.asarray(a, dtype=float)
    n = len(a)
    if n == 1:
        return [0], np.zeros_like(a)
    slope = np.zeros_like(a)
    slope[1:-1] = (a[2:] - a[:-2]) / 2.0
    slope[0] = a[1] - a[0]
    slope[-1] = a[-1] - a[-2]
    tol = np.asarray(tol, dtype=float)
    keys = [0, n - 1]
    err_cache = {}

    def seg_err(k0, k1):
        if k1 - k0 < 2:
            return 0.0, None
        d = float(k1 - k0)
        f = np.arange(k0 + 1, k1)
        s = ((f - k0) / d)[:, None]
        s2, s3 = s * s, s * s * s
        v = ((2 * s3 - 3 * s2 + 1) * a[k0] + (s3 - 2 * s2 + s) * d * slope[k0] +
             (-2 * s3 + 3 * s2) * a[k1] + (s3 - s2) * d * slope[k1])
        e = np.max(np.abs(v - a[k0 + 1:k1]) / tol, axis=1)
        i = int(np.argmax(e))
        return float(e[i]), int(f[i])

    while True:
        worst, wf = 0.0, None
        for k0, k1 in zip(keys, keys[1:]):
            if (k0, k1) not in err_cache:
                err_cache[(k0, k1)] = seg_err(k0, k1)
            e, f = err_cache[(k0, k1)]
            if e > worst:
                worst, wf = e, f
        if worst <= 1.0 or wf is None:
            return keys, slope
        keys = sorted(keys + [wf])


def compare(ref, m, nsk, step=2):
    """world-space angle per NLPP bone (mean over frames, deg) and hip position error (cm)."""
    last = min(ref.last_frame, m.last_frame)
    bones = BODY + FINGERS[0] + FINGERS[1]
    err = {b: [] for b in bones}
    hip = []
    for f in range(0, last + 1, step):
        Ra, Ta = mot_pose(ref, nsk, f)
        Rb, Tb = mot_pose(m, nsk, f)
        for b in bones:
            i = nsk.index[b]
            err[b].append(angle(Ra[i], Rb[i]))
        i = nsk.index[12]
        hip.append(float(np.linalg.norm(Ta[i] - Tb[i])))
    return {b: float(np.mean(v)) for b, v in err.items()}, float(np.mean(hip))


def shared(aidx, nidx):
    """arcade ds0 motions whose NLPP file exists: [(arc, nlpp)]."""
    out = []
    for name in sorted(aidx.items):
        n = nlpp_name(name)
        if n and n in nidx.path:
            out.append((name, n))
    return out


def cmd_timing(aidx, nidx, every):
    """fit the frame ratio: for each shared motion the k minimising the body rotation error between arcade(f) and NLPP(k f)."""
    pairs = shared(aidx, nidx)[::every]
    ks = []
    for an, nn in pairs:
        a, v = aidx.load(an)
        ref = nidx.load(nn)
        if a.last_frame < 30 or ref.last_frame < 10:
            continue
        ti = {tr.bone: t for t, tr in enumerate(ref.tracks)}
        best = None
        for k in np.arange(0.30, 0.52, 0.0125):
            err = []
            for fa in range(0, a.last_frame + 1, max(1, a.last_frame // 40)):
                g = fa * k
                if g > ref.last_frame:
                    break
                for b in (12, 13, 16, 19, 23, 28, 33, 35, 40):
                    t = ti.get(b)
                    if t is None:
                        continue
                    B = euler_mat(*[ref.sample(t, mot.CH[c], g) or 0.0 for c in ("rx", "ry", "rz")])
                    tr = a.rot(BONE_MAP[b])
                    if tr is not None:
                        err.append(angle(qmat(tr.sample(fa)), B))
            if len(err) < 20:
                continue
            e = float(np.mean(err))
            if best is None or e < best[0]:
                best = (e, k)
        if best:
            ks.append(best[1])
            print("  %-16s %-12s arc %4d nlpp %4d  best k %.4f (%.2f deg)  len ratio %.3f  vanm h08 %s" % (
                an, nn, a.last_frame, ref.last_frame, best[1], best[0], ref.last_frame / a.last_frame,
                v.h08 if v else "-"))
    ks = np.array(ks)
    print("k over %d motions: median %.4f, mean %.4f, within 0.0125 of 0.375: %d" % (
        len(ks), np.median(ks), ks.mean(), int(np.sum(np.abs(ks - 0.375) < 0.013))))


def cmd_hands(aidx, nidx, nsk, every, offset):
    """NLPP finger pose per arcade hand shape: average (SVD mean) of NLPP's finger local rotations over all frames of shared motions that show it."""
    pairs = shared(aidx, nidx)[offset::every]
    acc = {s: {} for s in (0, 1)}
    cnt = {s: {} for s in (0, 1)}
    used = 0
    for an, nn in pairs:
        a, v = aidx.load(an)
        if v is None:
            continue
        ref = nidx.load(nn)
        ti = {tr.bone: t for t, tr in enumerate(ref.tracks)}
        if not all(b in ti for b in FINGERS[0] + FINGERS[1]):
            continue
        used += 1
        for f in range(0, ref.last_frame + 1, 2):
            shapes = v.hands(min(f / SPEED, a.last_frame))
            for side in (0, 1):
                h = shapes[side]
                if h is None:
                    continue
                d = acc[side].setdefault(h, {b: np.zeros((3, 3)) for b in FINGERS[side]})
                cnt[side][h] = cnt[side].get(h, 0) + 1
                for b in FINGERS[side]:
                    t = ti[b]
                    rest = nsk.bones[nsk.index[b]][3]
                    e = [ref.sample(t, mot.CH[c], f) for c in ("rx", "ry", "rz")]
                    e = [rest[k] if x is None else x for k, x in enumerate(e)]
                    d[b] += euler_mat(*e)
    shapes = {}
    for side in (0, 1):
        shapes[side] = {}
        for h, d in acc[side].items():
            shapes[side][h] = {}
            for b, M in d.items():
                U, S, Vt = np.linalg.svd(M)
                R = U @ Vt
                if np.linalg.det(R) < 0:
                    U[:, -1] *= -1
                    R = U @ Vt
                shapes[side][h][b] = mat_euler(R)
    agree = []
    mirrored = {0: [], 1: []}
    for side in (0, 1):
        other = 1 - side
        for h, pose in list(shapes[other].items()):
            mir = {FINGERS[side][k]: (e[0], -e[1], -e[2]) for k, e in
                   ((FINGERS[other].index(b), e) for b, e in pose.items())}
            if h in shapes[side]:
                if side == 0:
                    agree.append((h, float(np.mean([angle(euler_mat(*mir[b]), euler_mat(*shapes[side][h][b]))
                                                    for b in FINGERS[side]]))))
            else:
                shapes[side][h] = mir
                mirrored[side].append(h)
    return shapes, cnt, used, agree, mirrored


def cmd_validate(aidx, nidx, nsk, template, hands, every, offset, log=print):
    pairs = shared(aidx, nidx)[offset::every]
    rows = []
    for an, nn in pairs:
        a, v = aidx.load(an)
        ref = nidx.load(nn)
        m = convert(a, v, nsk, template, hands, girl_of(an))
        err, hip = compare(ref, m, nsk, step=max(1, ref.last_frame // 30))
        body = float(np.mean([err[b] for b in BODY]))
        fing = float(np.mean([err[b] for b in FINGERS[0] + FINGERS[1]]))
        worst = max(BODY, key=lambda b: err[b])
        r_ours = any(tr.bone == 11 for tr in m.tracks)
        r_nlpp = any(tr.bone == 11 and len(tr.frames) > 1 for tr in ref.tracks)
        rows.append((an, nn, a.last_frame, ref.last_frame, m.last_frame, body, err[worst], worst, fing, hip,
                     int(r_ours), int(r_nlpp)))
        log("  %-16s %-12s arc %4d -> %4d (nlpp %4d)  body %.2f deg (worst bone %d %.1f)  fingers %.1f  hips %.2f cm" % (
            an, nn, a.last_frame, m.last_frame, ref.last_frame, body, worst, err[worst], fing, hip) +
            ("  root ours %d nlpp %d" % (r_ours, r_nlpp) if r_ours or r_nlpp else ""))
    return rows


def girl_of(name):
    m = NAME_RE.match(name)
    return m.group(2) if m else "?"


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["convert", "timing", "hands", "validate", "plot", "batch"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("png", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--template", default=TEMPLATE)
    ap.add_argument("--speed", type=float, default=SPEED)
    ap.add_argument("--every", type=int, default=1)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--frames")
    ap.add_argument("--no-hands", action="store_true", help="keep the template's finger pose")
    ap.add_argument("--force", action="store_true", help="batch: convert even when the fingerprint is current")
    a = ap.parse_args(argv[1:])
    if a.cmd == "batch":
        import arcade_mot_batch
        import build_cache
        arcade_mot_batch.ensure(build_cache.Cache(OUT), force=a.force)
        return
    if a.cmd == "convert" and not a.out:
        ap.error("convert needs --out (the folder %s is the stage arcade/mot's)" % OUT)
    aidx = ArcadeIndex()
    nsk = NlppSkeleton()
    nidx = NlppIndex()
    template = nidx.load(a.template)
    hands = {} if a.no_hands else load_hands()
    if a.cmd == "convert":
        an, v = aidx.load(a.name)
        m = convert(an, v, nsk, template, hands, girl_of(a.name), a.speed)
        data = m.encode()
        out = a.out
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        open(out, "wb").write(data)
        print("%s: %d arcade frames -> %d NLPP frames, %d tracks, %d bytes -> %s" % (
            a.name, an.last_frame, m.last_frame, len(m.tracks), len(data), out))
    elif a.cmd == "timing":
        cmd_timing(aidx, nidx, a.every)
    elif a.cmd == "hands":
        shapes, cnt, used, agree, mirrored = cmd_hands(aidx, nidx, nsk, a.every, a.offset)
        print("left vs mirrored right, mean finger angle per shape: " +
              " ".join("%d:%.1f" % x for x in agree))
        print("filled by mirroring: left %s, right %s" % (mirrored[0], mirrored[1]))
        json.dump({"note": "arcade_mot.py hands: NLPP finger local Euler XYZ per arcade hand mesh "
                           "(lhand_NN / rhand_NN), SVD mean over shared motions",
                   "motions": used, "speed": SPEED,
                   "mirrored": {str(k): v for k, v in mirrored.items()},
                   "frames": {str(s): {str(h): c for h, c in sorted(cnt[s].items())} for s in cnt},
                   "shapes": {str(s): {str(h): {str(b): list(e) for b, e in sorted(bones.items())}
                                       for h, bones in sorted(shapes[s].items())} for s in shapes}},
                  open(a.out or HANDS_JSON, "w"), indent=1)
        print("%d motions; shapes left %s right %s -> %s" % (
            used, sorted(cnt[0].items()), sorted(cnt[1].items()), a.out or HANDS_JSON))
    elif a.cmd == "validate":
        rows = cmd_validate(aidx, nidx, nsk, template, hands, a.every, a.offset)
        r = np.array([x[5:7] + (x[8], x[9]) for x in rows])
        print("%d motions: body mean %.2f deg (median %.2f), worst-bone mean %.1f, fingers %.1f deg (median %.1f), "
              "hips %.2f cm (median %.2f)" % (
                  len(rows), r[:, 0].mean(), np.median(r[:, 0]), r[:, 1].mean(), r[:, 2].mean(), np.median(r[:, 2]),
                  r[:, 3].mean(), np.median(r[:, 3])))
        ro = np.array([x[10:12] for x in rows])
        print("root motion: both %d, ours only %d, NLPP only %d" % (
            int(np.sum(ro[:, 0] & ro[:, 1])), int(np.sum(ro[:, 0] & (1 - ro[:, 1]))), int(np.sum((1 - ro[:, 0]) & ro[:, 1]))))
        if a.out:
            with open(a.out, "w", encoding="utf-8") as f:
                f.write("arcade\tnlpp\tarc_frames\tnlpp_frames\tout_frames\tbody_deg\tworst_deg\tworst_bone\t"
                        "fingers_deg\thips_cm\n")
                for x in rows:
                    f.write("\t".join(str(round(y, 3)) if isinstance(y, float) else str(y) for y in x) + "\n")
    elif a.cmd == "plot":
        if a.name.endswith(".mot"):
            m = mot.parse(open(a.name, "rb").read())
            title = os.path.basename(a.name)
        else:
            an, v = aidx.load(a.name)
            m = convert(an, v, nsk, template, hands, girl_of(a.name), a.speed)
            title = a.name
        frames = [int(x) for x in a.frames.split(",")] if a.frames else None
        nlpp_plot(m, nsk, a.png, frames, title)
        print("wrote", a.png)


if __name__ == "__main__":
    main(sys.argv)
