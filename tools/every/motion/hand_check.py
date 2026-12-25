# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Finger poses of converted motions against NLPP's own."""
import os
import sys

import numpy as np

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs

FAR_MAX = 20.0
TWIST_MAX = 10.0
BACK_MAX = 10.0
TOUCH_MAX = 0.25

LEFT = tuple(range(137, 152))
RIGHT = tuple(range(274, 289))
FINGERS = LEFT + RIGHT
FINGER_NAMES = ("index", "middle", "pinky", "ring", "thumb")
PAIRS = ((0, 1), (1, 3), (3, 2), (0, 3), (1, 2), (0, 2), (4, 0), (4, 1), (4, 3), (4, 2))
SKELETON = "m_00_000.bone"
TIP = 0.85


def _skeleton():
    import mot
    for path in _index("bone"):
        if os.path.basename(path) == SKELETON:
            return {b[0]: b for b in mot.parse_bone(open(path, "rb").read())}
    raise SystemExit("hand_check: %s is not in the extracted dump" % SKELETON)


def _index(ext):
    import mot
    for line in open(os.path.join(mot.IMG_DIR, "index.tsv"), encoding="utf-8"):
        r = line.rstrip("\n").split("\t")
        if len(r) > 7 and r[5] == ext:
            yield os.path.join(mot.IMG_DIR, r[7])


def euler_matrix(e):
    """(..., 3) Euler XYZ -> (..., 3, 3), R = Rz Ry Rx (mot.py)."""
    cx, cy, cz = (np.cos(e[..., i]) for i in range(3))
    sx, sy, sz = (np.sin(e[..., i]) for i in range(3))
    return np.stack([np.stack([cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx], -1),
                     np.stack([sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx], -1),
                     np.stack([-sy, cy * sx, cy * cx], -1)], -2)


def quaternion(R):
    """(..., 3, 3) -> (..., 4) w, x, y, z with w >= 0."""
    t = np.stack([1 + R[..., 0, 0] + R[..., 1, 1] + R[..., 2, 2], 1 + R[..., 0, 0] - R[..., 1, 1] - R[..., 2, 2],
                  1 - R[..., 0, 0] + R[..., 1, 1] - R[..., 2, 2], 1 - R[..., 0, 0] - R[..., 1, 1] + R[..., 2, 2]], -1)
    k = np.argmax(t, -1)[..., None]
    s = np.sqrt(np.maximum(np.take_along_axis(t, k, -1), 1e-12)) * 2
    a, b, c = R[..., 2, 1] - R[..., 1, 2], R[..., 0, 2] - R[..., 2, 0], R[..., 1, 0] - R[..., 0, 1]
    d, e, g = R[..., 0, 1] + R[..., 1, 0], R[..., 0, 2] + R[..., 2, 0], R[..., 1, 2] + R[..., 2, 1]
    s = s[..., 0]
    q = np.where(k == 0, np.stack([s / 4, a / s, b / s, c / s], -1),
                 np.where(k == 1, np.stack([a / s, s / 4, d / s, e / s], -1),
                          np.where(k == 2, np.stack([b / s, d / s, s / 4, g / s], -1),
                                   np.stack([c / s, e / s, g / s, s / 4], -1))))
    return q * np.where(q[..., :1] < 0, -1.0, 1.0)


class Hands:
    """the finger skeleton and NLPP's finger poses."""

    def __init__(self):
        sk = _skeleton()
        self.rest = {b: np.array(sk[b][3]) for b in FINGERS}
        self.offset = {b: np.array(sk[b][2]) for b in FINGERS}
        self.child = {}
        for b in FINGERS:
            kids = [c for c in FINGERS if sk[c][1] >= 0 and _parent_id(sk, c) == b]
            self.child[b] = kids[0] if kids else None
        self.axis = {}
        for b in FINGERS:
            a = self.offset[self.child[b]] if self.child[b] else np.array([0.0, 1.0, 0.0])
            self.axis[b] = a / np.linalg.norm(a)
        self.length = {b: float(np.linalg.norm(self.offset[self.child[b]])) if self.child[b]
                       else TIP * float(np.linalg.norm(self.offset[b])) for b in FINGERS}
        self._nlpp()

    def eulers(self, m):
        """every frame of a parsed motion -> {bone: (F, 3) Euler}."""
        import mot
        frames = np.arange(m.last_frame + 1, dtype=float)
        track = {tr.bone: t for t, tr in enumerate(m.tracks)}
        out = {}
        for b in FINGERS:
            e = np.tile(self.rest[b], (len(frames), 1))
            if b in track:
                for c, ch in enumerate(mot.ROT):
                    keys = m.keys(track[b], ch)
                    if keys:
                        e[:, c] = _eval_keys(keys, frames)
            out[b] = e
        return out

    def features(self, eul):
        f = {}
        for b in FINGERS:
            R = euler_matrix(eul[b])
            f[b] = dict(q=quaternion(R), twist=self._twist(b, R), curl=_curl(b, eul[b]))
        for side, bones in enumerate((LEFT, RIGHT)):
            pts = self._chains(eul, bones)
            for i, j in PAIRS:
                f[side, i, j] = _pair_distance(pts[i], pts[j])
        return f

    def _twist(self, b, R):
        """degrees about the bone's long axis, from NLPP's median pose of the bone."""
        rel = np.swapaxes(self.median.get(b, np.eye(3)), -1, -2) @ R
        q = quaternion(rel)
        ang = 2 * np.arctan2(q[..., 1:] @ self.axis[b], q[..., 0])
        return np.degrees((ang + np.pi) % (2 * np.pi) - np.pi)

    def _chains(self, eul, bones):
        """per finger (F, 4, 3): its three joints and its tip in the wrist's frame."""
        F = len(eul[bones[0]])
        out = []
        for k in range(5):
            Rw = np.tile(np.eye(3), (F, 1, 1))
            p = np.zeros((F, 3))
            pts = []
            for b in bones[3 * k:3 * k + 3]:
                p = p + Rw @ self.offset[b]
                Rw = Rw @ euler_matrix(eul[b])
                pts.append(p)
            pts.append(p + Rw @ (self.axis[b] * self.length[b]))
            out.append(np.stack(pts, 1))
        return out

    def _nlpp(self):
        import mot
        from scipy.spatial import cKDTree
        acc = {b: [] for b in FINGERS}
        files = 0
        for path in _index("mot"):
            m = mot.parse(open(path, "rb").read())
            keyed = {tr.bone for tr in m.tracks if tr.mask & 0x38}
            if not all(b in keyed for b in FINGERS):
                continue
            files += 1
            for b, e in self.eulers(m).items():
                acc[b].append(e)
        if not files:
            raise SystemExit("hand_check: no motion of the extracted dump keys the finger bones")
        eul = {b: np.concatenate(v) for b, v in acc.items()}
        self.files, self.frames = files, len(eul[FINGERS[0]])
        self.median = {b: euler_matrix(np.median(eul[b], 0)) for b in FINGERS}
        f = self.features(eul)
        self.tree = {b: cKDTree(np.vstack([f[b]["q"], -f[b]["q"]])) for b in FINGERS}
        self.twist_range = {b: (f[b]["twist"].min(), f[b]["twist"].max()) for b in FINGERS}
        self.curl_min = {b: f[b]["curl"].min() for b in FINGERS if f[b]["curl"] is not None}
        self.touch_min = {k: f[k].min() for k in f if isinstance(k, tuple)}

    def problems(self, data):
        """.mot bytes -> [(frame, kind, what, value, limit)]."""
        import mot
        eul = self.eulers(mot.parse(data))
        f = self.features(eul)
        out = []
        for b in FINGERS:
            d, _ = self.tree[b].query(f[b]["q"])
            far = np.degrees(4 * np.arcsin(np.clip(d / 2, 0, 1)))
            lo, hi = self.twist_range[b]
            tw = f[b]["twist"]
            for i in np.nonzero(far > FAR_MAX)[0]:
                out.append((i, "far", _bone_name(b), far[i], FAR_MAX))
            for i in np.nonzero((tw < lo - TWIST_MAX) | (tw > hi + TWIST_MAX))[0]:
                out.append((i, "twist", _bone_name(b), tw[i], (lo, hi)))
            if b in self.curl_min:
                for i in np.nonzero(f[b]["curl"] < self.curl_min[b] - BACK_MAX)[0]:
                    out.append((i, "back", _bone_name(b), f[b]["curl"][i], self.curl_min[b]))
        for k, lim in self.touch_min.items():
            for i in np.nonzero(f[k] < lim - TOUCH_MAX)[0]:
                out.append((i, "touch", "%s %s / %s" % (("left", "right")[k[0]], FINGER_NAMES[k[1]],
                                                         FINGER_NAMES[k[2]]), f[k][i], lim))
        return sorted(out, key=lambda r: r[0])

    def margins(self, data):
        """the closest each measure comes to its limit over all frames (negative: past it)."""
        import mot
        f = self.features(self.eulers(mot.parse(data)))
        far, tw, back = [], [], []
        for b in FINGERS:
            d, _ = self.tree[b].query(f[b]["q"])
            far.append(FAR_MAX - np.degrees(4 * np.arcsin(np.clip(d / 2, 0, 1))).max())
            lo, hi = self.twist_range[b]
            tw.append(min((f[b]["twist"] - (lo - TWIST_MAX)).min(), ((hi + TWIST_MAX) - f[b]["twist"]).min()))
            if b in self.curl_min:
                back.append((f[b]["curl"] - (self.curl_min[b] - BACK_MAX)).min())
        touch = [(f[k] - (lim - TOUCH_MAX)).min() for k, lim in self.touch_min.items()]
        return dict(far=min(far), twist=min(tw), back=min(back), touch=min(touch))


def _eval_keys(keys, frames):
    """mot.eval_keys over an array of frames (cubic Hermite, slopes per frame, clamped outside the keys)."""
    kf = np.array([k[0] for k in keys], float)
    if len(kf) == 1:
        return np.full(len(frames), float(keys[0][1]))
    kv, ki, ko = (np.array([k[j] for k in keys], float) for j in (1, 2, 3))
    i = np.clip(np.searchsorted(kf, frames) - 1, 0, len(kf) - 2)
    d = np.maximum(kf[i + 1] - kf[i], 1e-9)
    s = np.clip((frames - kf[i]) / d, 0, 1)
    s2, s3 = s * s, s * s * s
    v = ((2 * s3 - 3 * s2 + 1) * kv[i] + (s3 - 2 * s2 + s) * d * ko[i] +
         (-2 * s3 + 3 * s2) * kv[i + 1] + (s3 - s2) * d * ki[i + 1])
    return np.where(frames <= kf[0], kv[0], np.where(frames >= kf[-1], kv[-1], v))


def _parent_id(sk, c):
    p = sk[c][1]
    ids = list(sk)
    return ids[p] if 0 <= p < len(ids) else None


def _bone_name(b):
    side, k = ("left", b - LEFT[0]) if b in LEFT else ("right", b - RIGHT[0])
    return "%s %s %d (bone %d)" % (side, FINGER_NAMES[k // 3], k % 3 + 1, b)


def _curl(b, e):
    """degrees a joint is bent towards the palm."""
    left = b in LEFT
    k = b - (LEFT[0] if left else RIGHT[0])
    if k == 14:
        return -np.degrees(e[:, 0])
    if k >= 12:
        return None
    return np.degrees(-e[:, 2] if left else e[:, 2])


def _pair_distance(A, B):
    """(F,) closest distance between two fingers' segments, the two knuckle segments not paired."""
    best = None
    for si in range(3):
        for sj in range(3):
            if si == 0 and sj == 0:
                continue
            d = _segment_distance(A[:, si], A[:, si + 1], B[:, sj], B[:, sj + 1])
            best = d if best is None else np.minimum(best, d)
    return best


def _segment_distance(p0, p1, q0, q1):
    d1, d2, r = p1 - p0, q1 - q0, p0 - q0
    a, e = (d1 * d1).sum(-1), (d2 * d2).sum(-1)
    b, c, f = (d1 * d2).sum(-1), (d1 * r).sum(-1), (d2 * r).sum(-1)
    den = a * e - b * b
    s = np.where(den > 1e-12, np.clip((b * f - c * e) / np.maximum(den, 1e-12), 0, 1), 0)
    t = np.clip((b * s + f) / np.maximum(e, 1e-12), 0, 1)
    s = np.where(t <= 0, np.clip(-c / np.maximum(a, 1e-12), 0, 1), s)
    s = np.where(t >= 1, np.clip((b - c) / np.maximum(a, 1e-12), 0, 1), s)
    return np.linalg.norm(p0 + d1 * s[..., None] - q0 - d2 * t[..., None], axis=-1)


def build_check(motions, log=print, who="hands"):
    """motions: [(label, .mot bytes)]."""
    h = Hands()
    bad = []
    for label, data in motions:
        p = h.problems(data)
        if p:
            bad.append((label, p))
    log("%s: fingers of %d motion parts against %d frames of %d NLPP motions: %s" % (
        who, len(motions), h.frames, h.files, "ok" if not bad else "%d parts fail" % len(bad)))
    if bad:
        label, p = bad[0]
        i, kind, what, value, limit = p[0]
        raise SystemExit("%s: %s frame %d: %s %s %.1f (limit %s), %d problems in %d parts (hand_check)" % (
            who, label, i, kind, what, value, limit, sum(len(x) for _, x in bad), len(bad)))


def report(motions, log=print):
    """per motion: ok or its problems, and the closest margin of each measure -> number of failing motions."""
    h = Hands()
    log("NLPP: %d motion files, %d frames" % (h.files, h.frames))
    fails = 0
    for label, data in motions:
        p = h.problems(data)
        m = h.margins(data)
        log("%-34s %s  margins: far %.1f deg, twist %.1f deg, back %.1f deg, touch %.2f cm" % (
            label, "ok" if not p else "%d problems" % len(p), m["far"], m["twist"], m["back"], m["touch"]))
        for i, kind, what, value, limit in p:
            log("    frame %d %s %s %.1f (limit %s)" % (i, kind, what, value, limit))
        fails += bool(p)
    return fails


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    return 1 if report([(os.path.basename(p), open(p, "rb").read()) for p in argv]) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
