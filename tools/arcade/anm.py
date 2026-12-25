# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""LovePlus Arcade skeletal motions (.pc.anm) and mesh motions (.pc.vanm)."""
import glob
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA

KIND_ROT = 1
KIND_TRANS = 0x1D
KIND_MESH = 0x20
MOTION_DIR = os.path.join(DATA, "img", "motion")
N_HANDS = 17


class Track:
    def __init__(self, kind, flags, target, frames, values):
        self.kind = kind
        self.flags = flags
        self.bone = target
        self.frames = frames
        self.values = values

    def sample(self, f):
        """value at frame f (lerp / slerp between keys, clamped)."""
        fr, va = self.frames, self.values
        if len(va) == 1 or f <= fr[0]:
            return va[0]
        if f >= fr[-1]:
            return va[-1]
        lo, hi = 0, len(fr) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if fr[mid] <= f:
                lo = mid
            else:
                hi = mid
        if self.kind == KIND_MESH:
            return va[lo]
        s = (f - fr[lo]) / float(fr[hi] - fr[lo])
        a, b = va[lo], va[hi]
        if self.kind == KIND_ROT:
            return slerp(a, b, s)
        return tuple(x + (y - x) * s for x, y in zip(a, b))


def slerp(a, b, s):
    d = sum(x * y for x, y in zip(a, b))
    if d < 0:
        b = tuple(-x for x in b)
        d = -d
    if d > 0.9995:
        q = tuple(x + (y - x) * s for x, y in zip(a, b))
    else:
        th = math.acos(min(1.0, d))
        sa = math.sin((1 - s) * th) / math.sin(th)
        sb = math.sin(s * th) / math.sin(th)
        q = tuple(sa * x + sb * y for x, y in zip(a, b))
    n = math.sqrt(sum(x * x for x in q)) or 1.0
    return tuple(x / n for x in q)


class Anm:
    """a .pc.anm or .pc.vanm."""

    def __init__(self, data, name=""):
        self.name = name
        ver, tag, self.last_frame, self.h08, self.h0c = struct.unpack_from("<HHIII", data, 0)
        if tag != 0xFF01:
            raise ValueError("not an arcade motion: %s" % name)
        chunks = []
        p = 0x10
        while True:
            o = struct.unpack_from("<I", data, p)[0]
            p += 4
            if o == 0:
                break
            chunks.append(o)
        self.parents = None
        self.tracks = []
        for c in chunks:
            ct = struct.unpack_from("<H", data, c)[0]
            if ct == 3:
                _, _, n, hs, size = struct.unpack_from("<HHIII", data, c)
                pairs = struct.unpack_from("<%dB" % (2 * n), data, c + hs)
                self.parents = [None] * n
                for i in range(n):
                    b, par = pairs[2 * i], pairs[2 * i + 1]
                    self.parents[b] = -1 if par == 0xFF else par
            elif ct in (2, 0x0B):
                self._tracks(data, c)
            else:
                raise ValueError("%s: unknown chunk type %d" % (name, ct))

    def _tracks(self, data, base):
        p = base + 8
        offs = []
        while True:
            o = struct.unpack_from("<I", data, p)[0]
            p += 4
            if o == 0:
                break
            offs.append(o)
        for o in offs:
            a = base + o
            kind, flags, nk, target, fo, vo = struct.unpack_from("<HHHHII", data, a)
            frames = list(struct.unpack_from("<%dH" % nk, data, a + fo)) if fo else list(range(nk))
            if kind == KIND_ROT:
                vals = [struct.unpack_from("<4f", data, a + vo + 16 * k) for k in range(nk)]
            elif kind == KIND_TRANS:
                vals = [struct.unpack_from("<3f", data, a + vo + 12 * k) for k in range(nk)]
            elif kind == KIND_MESH:
                vals = list(struct.unpack_from("<%dB" % nk, data, a + vo))
            else:
                raise ValueError("%s: unknown track kind 0x%x" % (self.name, kind))
            self.tracks.append(Track(kind, flags, target, frames, vals))

    def rot(self, bone):
        for t in self.tracks:
            if t.bone == bone and t.kind == KIND_ROT:
                return t
        return None

    def trans(self, bone):
        for t in self.tracks:
            if t.bone == bone and t.kind == KIND_TRANS:
                return t
        return None

    def hands(self, f):
        """(left, right) hand mesh index shown at frame f (vanm), None if none."""
        out = []
        for side in (0, 1):
            shown = None
            for t in self.tracks:
                mesh = t.bone >> 8
                if t.kind == KIND_MESH and 1 + N_HANDS * side <= mesh < 1 + N_HANDS * (side + 1):
                    if t.sample(f):
                        shown = mesh - 1 - N_HANDS * side
                        break
            out.append(shown)
        return tuple(out)


def load(path):
    return Anm(open(path, "rb").read(), os.path.basename(path))


def motion_ifs():
    """[(girl, ifs path)] for every motion IFS of the dump."""
    out = []
    for girl in ("m", "r", "n"):
        for sub in ("ds", "am"):
            d = os.path.join(MOTION_DIR, girl, sub)
            for p in sorted(glob.glob(os.path.join(glob.escape(d), "*.ifs"))):
                if os.path.getsize(p) >= 64:
                    out.append((girl, p))
    return out


def iter_motions(kinds=(".pc.anm",)):
    """(girl, ifs path, entry name, bytes) for every motion in the dump."""
    from ifs import IFS
    for girl, p in motion_ifs():
        ifs = IFS(p)
        for e in ifs.files:
            if e[0].endswith(kinds):
                yield girl, p, e[0], ifs.read(e)


def main(argv):
    if not argv:
        print(__doc__)
        return
    if argv[0] == "info":
        a = load(argv[1])
        print("%s: last frame %d, h08 %d h0c %d, %d bones, %d tracks" % (
            a.name, a.last_frame, a.h08, a.h0c, len(a.parents or []), len(a.tracks)))
        for t in a.tracks:
            kind = {KIND_ROT: "rot  ", KIND_TRANS: "trans", KIND_MESH: "mesh "}[t.kind]
            first = t.values[0] if t.kind == KIND_MESH else " ".join("%.4f" % v for v in t.values[0])
            print("  target 0x%04x %s %s %3d keys  first %s" % (
                t.bone, kind, "const" if t.flags == 3 else "     ", len(t.values), first))
    elif argv[0] == "stats":
        from collections import Counter
        c = Counter()
        n = 0
        for girl, p, name, d in iter_motions((".pc.anm", ".pc.vanm")):
            a = Anm(d, name)
            n += 1
            ext = name.split(".", 1)[1] if "_eye" not in name else "eye.vanm"
            c[(ext, "h08", a.h08)] += 1
            c[(ext, "h0c", a.h0c)] += 1
            c[(ext, "bones", len(a.parents or []))] += 1
            c[(ext, "kinds", tuple(sorted(set((t.kind, t.flags) for t in a.tracks))))] += 1
        print(n, "files")
        for k, v in sorted(c.items(), key=str):
            print(" ", k, v)


if __name__ == "__main__":
    main(sys.argv[1:])
