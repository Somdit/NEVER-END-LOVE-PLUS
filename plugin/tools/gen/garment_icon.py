# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Flat garment icons from EVERY's outfit prefabs."""
import os
import pickle
import sys

import numpy as np
from PIL import Image
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths

CACHE = os.path.join(local_paths.WORK, "nlpp", "outfits", "cache")
ARM_DEG = 62.0
SS = 3


def pose_arms(m, deg):
    """vertices of mesh m (T pose, mesh space) with the arm bones rotated about their joints (z axis)."""
    inv = np.linalg.inv(m["bind"])
    names = m["bones"]
    delta = np.tile(np.eye(4), (len(names), 1, 1))
    for side, sign in (("Left", 1.0), ("Right", -1.0)):
        j = next((i for i, n in enumerate(names) if n.endswith("/%sArm" % side)), None)
        if j is None:
            continue
        c = inv[j][:3, 3]
        x = c[0]
        a = np.radians(deg) * (-1.0 if x > 0 else 1.0)
        R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        T = np.eye(4)
        T[:3, :3] = R
        T[:3, 3] = c - R @ c
        for i, n in enumerate(names):
            if "/%sArm" % side in n and "%sShoulder" % side in n and "/%sArm" % side + "/" in n + "/":
                delta[i] = T
    pos = np.c_[m["pos"], np.ones(len(m["pos"]))]
    out = np.zeros((len(pos), 3))
    for k in range(m["bone"].shape[1]):
        bi = m["bone"][:, k].astype(int)
        w = m["weight"][:, k]
        out += w[:, None] * np.einsum("nij,nj->ni", delta[bi], pos)[:, :3]
    return out


def render(code, size=256, flip=False, uvflip=True):
    d = pickle.load(open(os.path.join(CACHE, code + "_prefab.pkl"), "rb"))
    tris = []
    for m in d["meshes"]:
        for idx, mat in m["subs"]:
            if mat.endswith("_base"):
                continue
            tex = np.asarray(Image.open(os.path.join(CACHE, mat + ".png")).convert("RGBA"), dtype=np.float64) / 255.0
            tris.append((pose_arms(m, ARM_DEG), m["normal"], m["uv"], np.asarray(idx).reshape(-1, 3), tex))
    return _raster(tris, size, flip, uvflip)


NLPP_IDLE = os.path.join(os.path.dirname(CACHE), "..", "img", "d00", "02523_m_00000_40", "m_00000_41.mot")


def render_nlpp(rec, size=256, mot=NLPP_IDLE, legs_top=None):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
                                    "tools", "nlpp"))
    import every_outfit as eo
    p, ents = eo.read_pack(rec)
    models = [None] if legs_top is None else [n[:-4] for t, n, _d in ents if t == "MDL "]
    tris = []
    for model in models:
        part = eo.NlppPart(ents, model)
        texs = eo.part_textures(p["strtab"], ents, model)
        comb = [len(m.chunk("COMB")) for m in part.mats]
        if 24 not in comb or legs_top is not None:
            comb = [24] * len(comb)
        pose = eo.mot_pose(part.skel, mot, 0) if mot and os.path.exists(mot) else None
        for k, (pos, idx, uv, ids, w, mat) in enumerate(part.triangles()):
            if comb[mat] != 24:
                continue
            nrm = part.meshes[k].verts["nrm"].astype(float)
            if pose is not None:
                pos = eo.skin_positions(pos, ids, w, part.skel, pose)
                nrm = eo.skin_normals(nrm, ids, w, part.skel, pose)
            ti = (part.mats[mat].texi() or [None])[0]
            tex = texs[ti] if ti is not None and ti < len(texs) else None
            t = np.asarray(tex.convert("RGBA"), dtype=np.float64) / 255.0 if tex is not None else np.ones((1, 1, 4))
            idx = np.asarray(idx).reshape(-1, 3)
            if legs_top is not None:
                used = pos[idx][..., 1].max(1) <= legs_top
                if not used.any():
                    continue
                used, idx = np.unique(idx[used], return_inverse=True)
                pos, nrm, uv, idx = pos[used], nrm[used], np.asarray(uv)[used], idx.reshape(-1, 3)
            tris.append((pos, nrm, uv, idx, t))
    return _raster(tris, size)


def _raster(tris, size, flip=False, uvflip=True):
    """[(pos, normals, uv, tris, texture RGBA)] drawn front-on, orthographic, z-buffered, cropped."""
    allp = np.concatenate([t[0] for t in tris])
    lo, hi = allp[:, :2].min(0), allp[:, :2].max(0)
    k = (size * SS) / max(hi - lo)
    W, H = int(np.ceil((hi[0] - lo[0]) * k)) + 2, int(np.ceil((hi[1] - lo[1]) * k)) + 2
    img = np.zeros((H, W, 4))
    zb = np.full((H, W), -1e9)
    sx = -1.0 if flip else 1.0
    for pos, nor, uv, idx, tex in tris:
        px = ((sx * pos[:, 0] - (sx * lo[0] if sx > 0 else sx * hi[0])) * k) + 1
        py = (hi[1] - pos[:, 1]) * k + 1
        th, tw = tex.shape[:2]
        for t in idx:
            a, b, c = t
            xs, ys = px[[a, b, c]], py[[a, b, c]]
            x0, x1 = int(max(0, np.floor(xs.min()))), int(min(W - 1, np.ceil(xs.max())))
            y0, y1 = int(max(0, np.floor(ys.min()))), int(min(H - 1, np.ceil(ys.max())))
            if x1 < x0 or y1 < y0:
                continue
            den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(den) < 1e-9:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / den
            l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / den
            l2 = 1 - l0 - l1
            inside = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
            if not inside.any():
                continue
            z = l0 * pos[a, 2] + l1 * pos[b, 2] + l2 * pos[c, 2]
            u = l0 * uv[a, 0] + l1 * uv[b, 0] + l2 * uv[c, 0]
            v = l0 * uv[a, 1] + l1 * uv[b, 1] + l2 * uv[c, 1]
            n = (l0[..., None] * nor[a] + l1[..., None] * nor[b] + l2[..., None] * nor[c])
            nl = np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
            n = n / nl
            col = tex[np.clip(((1 - v) if uvflip else v) * th, 0, th - 1).astype(int), np.clip(u * tw, 0, tw - 1).astype(int)]
            ndz = np.abs(n[..., 2])
            lit = 0.80 + 0.20 * ndz
            region = img[y0:y1 + 1, x0:x1 + 1]
            zr = zb[y0:y1 + 1, x0:x1 + 1]
            upd = inside & (z > zr)
            region[upd, :3] = (col[..., :3] * lit[..., None])[upd]
            region[upd, 3] = col[..., 3][upd]
            zr[upd] = z[upd]
    pil = Image.fromarray(np.round(np.clip(img, 0, 1) * 255).astype(np.uint8), "RGBA")
    pil = pil.crop(pil.getbbox())
    return pil.resize((max(1, pil.width // SS), max(1, pil.height // SS)), Image.LANCZOS)


if __name__ == "__main__":
    out = sys.argv[2] if len(sys.argv) > 2 else "garment.png"
    render(sys.argv[1], flip="--flip" in sys.argv).save(out)
