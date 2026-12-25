# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Date tags of an outfit part measured from its pack."""
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(HERE, "..", ".."))
import tool_dirs
import every_outfit as eo
import parts

BRIGHT_MIN_L = 57.8
WARM_MIN = 4.2
LENGTH_MIN_HEM = (0.76, 0.46, 0.34)
PANTS_MAX_SPLIT = 4.6

LENGTH_NAMES = ("mini/short", "knee", "long", "full")


def _lab(rgb):
    """sRGB 0..255 (N, 3) -> CIELAB (N, 3), D65."""
    c = rgb / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]).T
    xyz /= np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389.0, np.cbrt(xyz), (24389 / 27.0 * xyz + 16) / 116.0)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], 1)


def _model(strtab, ents):
    """the first model's MDL members -> (texi entry index per texture unit list, NlppPart)."""
    mdl = parts.seri_read(next(d for t, n, d in ents if t == "MDL "))
    return list(mdl.get(strtab, "texi")[2]), eo.NlppPart(ents)


def _texture(strtab, ents, entry, cache):
    """TEXI entry (1-based) -> RGBA array of its second mip level (the first when it has one)."""
    if entry not in cache:
        s = parts.seri_read(ents[entry - 1][2])
        w, h, mip, fmt, tex = (s.get(strtab, k) for k in ("w", "h", "mipmap", "format", "tex"))
        data = ents[tex - 1][2]
        if mip >= 2:
            data, w, h = data[parts.tex_size(w, h, 1, fmt):], w >> 1, h >> 1
        cache[entry] = np.asarray(parts.decode_tex(data, w, h, fmt).convert("RGBA"), float)
    return cache[entry]


def cloth(strtab, ents):
    """-> [(positions, tris, uv, texture RGBA)] of the cloth meshes (one combiner stage)."""
    texi, part = _model(strtab, ents)
    comb = [len(m.chunk("COMB")) for m in part.mats]
    cache, out = {}, []
    for pos, tris, uv, ids, w, mat in part.triangles():
        if comb[mat] != 24:
            continue
        unit = part.mats[mat].texi()[0]
        out.append((pos, tris, uv, _texture(strtab, ents, texi[unit], cache)))
    return out


def colour(meshes):
    """-> (lightness, warmth) of the cloth, area-weighted."""
    labs, wts = [], []
    for pos, tris, uv, tex in meshes:
        a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        ua, ub, uc = uv[tris[:, 0]], uv[tris[:, 1]], uv[tris[:, 2]]
        h, w = tex.shape[:2]
        for s in ((ua + ub + uc) / 3, (ua + ub) / 2, (ub + uc) / 2, (uc + ua) / 2):
            x = np.floor(np.mod(s[:, 0], 1.0) * w).astype(int).clip(0, w - 1)
            y = np.floor(np.mod(1.0 - s[:, 1], 1.0) * h).astype(int).clip(0, h - 1)
            px = tex[y, x]
            keep = px[:, 3] >= 128
            labs.append(_lab(px[keep, :3]))
            wts.append(area[keep] / 4)
    lab, wt = np.concatenate(labs), np.concatenate(wts)
    m = (lab * wt[:, None]).sum(0) / wt.sum()
    return float(m[0]), float(m[1] + m[2])


def shape(meshes, girl):
    """-> (hem share of her crotch height, split cm below the crotch)."""
    crotch = eo.girl_marks(girl)["crotch"]
    hem = min(float(pos[:, 1].min()) for pos, tris, uv, tex in meshes)
    low = crotch
    for pos, tris, uv, tex in meshes:
        p = pos[tris]
        for i, j in ((0, 1), (1, 2), (2, 0)):
            xa, xb = p[:, i, 0], p[:, j, 0]
            cross = (xa <= 0) != (xb <= 0)
            if cross.any():
                t = xa[cross] / (xa[cross] - xb[cross])
                y = p[cross, i, 1] + t * (p[cross, j, 1] - p[cross, i, 1])
                low = min(low, float(y.min()))
    return hem / crotch, crotch - low


def length_class(hem):
    for k, t in enumerate(LENGTH_MIN_HEM):
        if hem >= t:
            return k
    return 3


def tags(strtab, ents, girl, one_piece):
    """-> dict(bright, warm[, skirt, length]) and the measures."""
    meshes = cloth(strtab, ents)
    L, warmth = colour(meshes)
    out = dict(bright=int(L >= BRIGHT_MIN_L), warm=int(warmth >= WARM_MIN), lightness=round(L, 1),
               warmth=round(warmth, 1))
    if one_piece:
        hem, split = shape(meshes, girl)
        out.update(skirt=int(split < PANTS_MAX_SPLIT), length=length_class(hem), hem=round(hem, 3),
                   split=round(split, 1))
    return out


def measure_pack(path, girl, one_piece=True):
    strtab, ents = eo.pack_entries(open(path, "rb").read())
    return tags(strtab, ents, girl, one_piece)


def stock_rows(img):
    """[(girl, table 0/1/2, part, row)] of the colour-0 rows of fashion_cloth_param_<g>.fsp."""
    import new_parts
    out = []
    for g in range(3):
        for t, r in new_parts.fsp_rows(img, g):
            if r[6] == 0:
                out.append((g, t, struct.unpack_from("<h", r)[0], r))
    return out


def best_threshold(xs, ys):
    """1-D threshold t (y = x >= t) with the most agreements -> (t, agreements)."""
    xs, ys = np.asarray(xs, float), np.asarray(ys, int)
    cand = np.unique(np.round(xs, 1))
    best = max(((int(((xs >= t) == ys).sum()), -abs(t - np.median(cand)), t) for t in cand))
    return float(best[2]), best[0]


def calibrate(log=print):
    import unpack_img
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    table = parts.part_table()
    rows, seen = [], {}
    for g, t, pid, r in stock_rows(img):
        if pid not in table:
            continue
        rec = table[pid]
        if rec not in seen:
            try:
                p, ents = parts.read_part(img, rec)
                meshes = cloth(p["strtab"], ents)
                seen[rec] = (colour(meshes), shape(meshes, "mrn"[g]) if t != 1 else None) if meshes else None
            except (StopIteration, KeyError, ValueError, IndexError) as e:
                seen[rec] = None
                log("record %d (part %d): not measured (%s)" % (rec, pid, e.__class__.__name__))
        if seen[rec] is not None:
            rows.append((g, t, pid, r, seen[rec]))
    img.f.close()
    log("measured %d colour-0 rows (%d records)" % (len(rows), sum(v is not None for v in seen.values())))
    L = [m[0][0] for g, t, pid, r, m in rows]
    W = [m[0][1] for g, t, pid, r, m in rows]
    bright = [r[7] >> 4 & 1 for g, t, pid, r, m in rows]
    warm = [r[7] >> 5 & 1 for g, t, pid, r, m in rows]
    tb, nb = best_threshold(L, bright)
    tw, nw = best_threshold(W, warm)
    log("bright: lightness >= %.1f agrees on %d of %d rows (%.1f %%; all-bright %.1f %%)" % (
        tb, nb, len(rows), 100.0 * nb / len(rows), 100.0 * sum(bright) / len(rows)))
    log("warm:   warmth >= %.1f agrees on %d of %d rows (%.1f %%; all-warm %.1f %%)" % (
        tw, nw, len(rows), 100.0 * nw / len(rows), 100.0 * sum(warm) / len(rows)))
    girl = np.array([g for g, t, pid, r, m in rows])
    for name, xs, ys in (("bright", L, bright), ("warm", W, warm)):
        xs, ys, hit = np.array(xs), np.array(ys), 0
        for g in range(3):
            t, _ = best_threshold(xs[girl != g], ys[girl != g])
            hit += int(((xs[girl == g] >= t) == ys[girl == g]).sum())
        log("  %s, each girl with the other two girls' threshold: %d of %d (%.1f %%)" % (
            name, hit, len(xs), 100.0 * hit / len(xs)))
    op = [(m[1], r[16], r[15]) for g, t, pid, r, m in rows if t == 0 and m[1] is not None]
    ln = [(s[0], k) for s, k, sk in op if k <= 3]
    hv, kv = np.array([h for h, k in ln]), np.array([k for h, k in ln])
    grid, best = np.round(np.arange(0.0, 1.21, 0.02), 2), None
    for i0, t0 in enumerate(grid):
        for i1 in range(i0):
            for t2 in grid[:i1]:
                t1 = grid[i1]
                pred = np.where(hv >= t0, 0, np.where(hv >= t1, 1, np.where(hv >= t2, 2, 3)))
                n = int((pred == kv).sum())
                if best is None or n > best[0]:
                    best = (n, (float(t0), float(t1), float(t2)))
    log("length: hem share thresholds %s agree on %d of %d one-pieces (%.1f %%; the commonest class %.1f %%)" % (
        best[1], best[0], len(ln), 100.0 * best[0] / max(1, len(ln)), 100.0 * np.bincount(kv).max() / max(1, len(ln))))
    t0, t1, t2 = best[1]
    pred = np.where(hv >= t0, 0, np.where(hv >= t1, 1, np.where(hv >= t2, 2, 3)))
    log("  rows per class (NLPP / measured): %s" % ", ".join(
        "%s %d / %d" % (LENGTH_NAMES[k], (kv == k).sum(), (pred == k).sum()) for k in range(4)))
    sp = [(s[1], sk) for s, k, sk in op if sk <= 1]
    t, n = best_threshold([x for x, sk in sp], [sk == 0 for x, sk in sp])
    log("skirt:  split >= %.1f cm agrees on %d of %d one-pieces (%.1f %%; all-skirt %.1f %%)" % (
        t, n, len(sp), 100.0 * n / max(1, len(sp)), 100.0 * sum(sk == 0 for x, sk in sp) / max(1, len(sp))))
    return rows


def main(argv):
    if len(argv) >= 2 and argv[1] == "calibrate":
        calibrate()
        return 0
    if len(argv) >= 4 and argv[1] == "measure":
        print(measure_pack(argv[2], argv[3]))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
