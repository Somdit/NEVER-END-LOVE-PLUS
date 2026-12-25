# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Checks that convert --split-legs keeps the shape."""
import sys
import numpy as np
import every_outfit as eo

TOL = 0.01


def meshes(path):
    part = eo.NlppPart(eo.pack_entries(open(path, 'rb').read())[1])
    return [(pos.astype(float), tris) for pos, tris, uv, ids, w, mat in part.triangles()]


def area(pos, tris):
    return float(np.linalg.norm(np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]]), axis=1).sum() / 2)


def off_faces(pts, pos, tris):
    """distance of each point to the nearest triangle of the mesh (closest point on a triangle, by its regions)."""
    a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    ab, ac = b - a, c - a
    out = []
    for p in pts:
        ap, bp, cp = p - a, p - b, p - c
        d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
        d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
        d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
        va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
        den = np.where(np.abs(va + vb + vc) > 1e-18, va + vb + vc, 1e-18)
        q = a + ab * (vb / den)[:, None] + ac * (vc / den)[:, None]
        cand = [q]
        for s, e in ((a, b), (b, c), (c, a)):
            se = e - s
            t = np.clip(((p - s) * se).sum(1) / np.maximum((se * se).sum(1), 1e-12), 0, 1)
            cand.append(s + t[:, None] * se)
        inside = (va >= 0) & (vb >= 0) & (vc >= 0)
        dist = np.stack([np.linalg.norm(x - p, axis=1) for x in cand], 1)
        dist[:, 0] = np.where(inside, dist[:, 0], np.inf)
        out.append(dist.min())
    return np.array(out)


def compare(plain, split, log=print):
    """-> problems (empty: the split pack has the plain pack's shape)."""
    A, B = meshes(plain), meshes(split)
    if len(A) != len(B):
        return ['mesh count %d != %d' % (len(A), len(B))]
    probs = []
    for k, ((pa, ta), (pb, tb)) in enumerate(zip(A, B)):
        d = np.linalg.norm(pb[:, None, :] - pa[None, :, :], axis=2).min(1)
        new = pb[d > 0]
        off = off_faces(new, pa, ta) if len(new) else np.zeros(0)
        kept = np.linalg.norm(pa[:, None, :] - pb[None, :, :], axis=2).min(1)
        aa, ab = area(pa, ta), area(pb, tb)
        log('mesh %d: %d -> %d vertices, %d new, furthest from a face %.4f cm, plain vertices off %.4f cm, '
            'area %.3f -> %.3f cm2' % (k, len(pa), len(pb), len(new), off.max() if len(off) else 0.0, kept.max(), aa, ab))
        if len(off) and off.max() > TOL:
            probs.append('mesh %d: a new vertex %.4f cm off the plain faces' % (k, off.max()))
        if kept.max() > 0:
            probs.append('mesh %d: a plain vertex moved %.4f cm' % (k, kept.max()))
        if abs(aa - ab) > 1e-4 * aa:
            probs.append('mesh %d: area %.3f -> %.3f cm2' % (k, aa, ab))
    return probs


def main(plain, split):
    probs = compare(plain, split)
    for p in probs:
        print(p)
    return 1 if probs else 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]))
