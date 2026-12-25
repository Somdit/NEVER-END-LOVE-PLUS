# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Framing of the 今日は何の日 scene in NLPP."""
import math
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
import unpack_img

OUT = os.path.join(local_paths.WORK, "arcade", "today", "framing")
CAM_RECORD = 4067
POOL_NAME = "UniqIndex.cdb"

TOP_WINDOW = (56, 56, 296, 456)
BOTTOM_WINDOW = (376, 96, 616, 416)
SCREEN_W, SCREEN_H = 240, 320

ARCADE_EYE, ARCADE_TARGET, ARCADE_FOV, ARCADE_H = (0.0, 133.0, 230.0), (0.0, 113.0, 0.0), 30.0, 1360

RINKO_PARTS = (1593, 1519, 1522, 1523)
RINKO_IDLE = os.path.join(local_paths.WORK, "nlpp", "img", "d00", "02526_m_00011_40", "m_00011_41.mot")


_cams = None
_pool = None


def cameras(img=None):
    """{cdb name without .cdb: dict(variant, eye, target, fov, values, index)} from img.bin record 4067 (index = the 35 u16 pool indices of the file, values = the floats)."""
    global _cams, _pool
    if _cams is not None:
        return _cams
    img = img or unpack_img.Img(unpack_img.DEFAULT_IMG)
    p = img.pack_header(CAM_RECORD)
    data = {e["name"]: img.entry_data(p, e) for e in p["entries"]}
    raw = data.pop(POOL_NAME)
    _pool = struct.unpack("<%df" % (len(raw) // 4), raw)
    out = {}
    for name, d in data.items():
        if len(d) != 70:
            continue
        idx = struct.unpack("<35H", d)
        v = [_pool[i] for i in idx]
        out[name[:-4]] = dict(variant=int(v[0]), eye=tuple(v[1:4]), target=tuple(v[4:7]), fov=v[7], values=v,
                              index=idx)
    _cams = out
    return out


def pool_index(value):
    """index of `value` in the float pool (exact), else KeyError."""
    cameras()
    for i, v in enumerate(_pool):
        if v == value:
            return i
    raise KeyError("%g is not in the camera pool" % value)


TODAY_CAM_BASE = {0: "CAMERA_TYPE_TKN_NORMAL_FAR", 1: "CAMERA_TYPE_KBY_NORMAL_FAR", 2: "CAMERA_TYPE_ANG_NORMAL_FAR"}
TODAY_CAM_TYPE = {0: 59, 1: 142, 2: 226}
GIRL_HEIGHT_OFFSET = {0: 0, 1: -5, 2: 3}
TODAY_FOV = 20.0


def today_camera(girl, variant):
    """the scene camera for `girl` and camera variant: dict like cameras() rows, plus `base` (the NORMAL_FAR row it replaces)."""
    base = cameras()[cam_name(TODAY_CAM_BASE[girl], variant)]
    dy = GIRL_HEIGHT_OFFSET[girl]
    eye = (ARCADE_EYE[0], ARCADE_EYE[1] + dy, ARCADE_EYE[2])
    target = (ARCADE_TARGET[0], ARCADE_TARGET[1] + dy, ARCADE_TARGET[2])
    idx = list(base["index"])
    for k, v in zip(range(1, 8), eye + target + (TODAY_FOV,)):
        idx[k] = pool_index(v)
    vals = [_pool[i] for i in idx]
    return dict(variant=variant, eye=eye, target=target, fov=TODAY_FOV, values=vals, index=tuple(idx), base=base)


def cam_name(type_name, variant):
    """CAMERA_TYPE_KBY_NORMAL_FAR, 1 -> cam_kby_normal_far_1."""
    return "cam_" + type_name[len("CAMERA_TYPE_"):].lower() + "_%d" % variant


def view_basis(eye, target):
    E, T = np.array(eye, float), np.array(target, float)
    f = T - E
    f /= np.linalg.norm(f)
    r = np.cross(f, (0.0, 1.0, 0.0))
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return E, r, u, f


def px_per_cm(eye, target, fov, half_px):
    """screen px per cm at the point where the view axis meets her plane z = 0."""
    E, r, u, f = view_basis(eye, target)
    t = -E[2] / f[2]
    return half_px / math.tan(math.radians(fov / 2)) / t


def axis_height(eye, target):
    """height (cm) at which the view axis crosses her plane z = 0."""
    E, r, u, f = view_basis(eye, target)
    return E[1] + f[1] * (-E[2] / f[2])


def project(points, eye, target, fov, w=SCREEN_W, h=SCREEN_H):
    """(N,3) cm -> screen x, y (px, y down) and depth."""
    E, r, u, f = view_basis(eye, target)
    d = np.asarray(points, float) - E
    xc, yc, zc = d @ r, d @ u, d @ f
    F = (w / 2) / math.tan(math.radians(fov / 2))
    return w / 2 - F * xc / zc, h / 2 - F * yc / zc, zc


def wallpaper_scale(cam):
    """NLPP picture px per arcade stage px that keeps the wallpaper's symbols the size they have next to her in the arcade: her size on screen (px per cm at her plane) in NLPP over the same in the arcade."""
    nlpp = px_per_cm(cam["eye"], cam["target"], cam["fov"], SCREEN_W / 2)
    arcade = px_per_cm(ARCADE_EYE, ARCADE_TARGET, ARCADE_FOV, ARCADE_H / 2)
    return nlpp / arcade


def rinko_triangles(mot=None, frame=0):
    """Rinko's parts posed on a .mot frame (default: her standing idle, frame 0)."""
    import every_outfit as eo
    if mot is None and os.path.exists(RINKO_IDLE):
        mot = RINKO_IDLE
    tl = []
    for rec in RINKO_PARTS:
        p, ents = eo.read_part_cached(rec)
        tl += eo.posed_triangles(p["strtab"], ents, mot, frame)
    return tl


def landmarks(tl):
    allp = np.vstack([t[0] for t in tl])
    return dict(top=float(allp[:, 1].max()), bottom=float(allp[:, 1].min()))


def raster(tl, cam, bg, w=SCREEN_W, h=SCREEN_H, light=(0.3, 0.4, 1.0)):
    """perspective z-buffer raster of [(pos, tris, uv, texture, normals)] over bg (RGB)."""
    img = np.asarray(bg.convert("RGB"), float).copy()
    zb = np.full((h, w), np.inf)
    L = np.array(light, float)
    L /= np.linalg.norm(L)
    E, r, u, f = view_basis(cam["eye"], cam["target"])
    for pos, tris, uv, tex, _ in tl:
        sx, sy, sz = project(pos, cam["eye"], cam["target"], cam["fov"], w, h)
        T = np.asarray(tex.convert("RGB"), float) if tex is not None else None
        for a, b, c in tris:
            if min(sz[a], sz[b], sz[c]) <= 1:
                continue
            xs = np.array([sx[a], sx[b], sx[c]])
            ys = np.array([sy[a], sy[b], sy[c]])
            if (xs[1] - xs[0]) * (ys[2] - ys[0]) - (xs[2] - xs[0]) * (ys[1] - ys[0]) < 0:
                continue
            x0, x1 = int(max(0, np.floor(xs.min()))), int(min(w - 1, np.ceil(xs.max())))
            y0, y1 = int(max(0, np.floor(ys.min()))), int(min(h - 1, np.ceil(ys.max())))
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
            iz = l0 / sz[a] + l1 / sz[b] + l2 / sz[c]
            z = 1 / np.maximum(iz, 1e-9)
            sub = zb[y0:y1 + 1, x0:x1 + 1]
            upd = inside & (z < sub)
            if not upd.any():
                continue
            sub[upd] = z[upd]
            if T is not None:
                uu = (l0 * uv[a, 0] / sz[a] + l1 * uv[b, 0] / sz[b] + l2 * uv[c, 0] / sz[c]) * z
                vv = (l0 * uv[a, 1] / sz[a] + l1 * uv[b, 1] / sz[b] + l2 * uv[c, 1] / sz[c]) * z
                th, tw = T.shape[:2]
                px = np.clip((uu % 1.0) * tw, 0, tw - 1).astype(int)
                py = np.clip((1.0 - (vv % 1.0)) * th, 0, th - 1).astype(int)
                col = T[py, px]
            else:
                col = np.full(gx.shape + (3,), 200.0)
            n = np.cross(pos[b] - pos[a], pos[c] - pos[a])
            n /= max(np.linalg.norm(n), 1e-9)
            nv = np.array([n @ r, n @ u, -(n @ f)])
            col = col * (0.6 + 0.4 * abs(float(nv @ L)))
            img[y0:y1 + 1, x0:x1 + 1][upd] = np.clip(col[upd], 0, 255)
    return Image.fromarray(img.astype(np.uint8))


def wallpaper_picture():
    p = os.path.join(local_paths.WORK, "arcade", "today", "bg", "wallpaper_nlpp.png")
    return Image.open(p).convert("RGB") if os.path.exists(p) else Image.new("RGB", (672, 512), (230, 230, 230))


def overlay_ui(bottom, month=10, day=6, played=(0, 2, 5)):
    sys.path.insert(0, os.path.join(ROOT, "plugin", "tools"))
    import preview_today as pt
    screen, view, top = pt.place(0)
    up = bottom.convert("RGBA")
    up.alpha_composite(pt.message_window(view.lw, view.lh))
    fb = view.to_native(up.convert("RGB"))
    pt.draw(fb, view, top, 60, month, day, set(played))
    return view.player(fb), top


def preview(cam_names, out_png, label=True, mot=None, frame=0):
    tl = rinko_triangles(mot, frame)
    lm = landmarks(tl)
    pic = wallpaper_picture()
    shots = []
    for name in cam_names:
        if name.startswith("today_"):
            g, v = (int(x) for x in name.split("_")[1:3])
            cam = today_camera(g, v)
        else:
            cam = cameras()[name]
        bottom = raster(tl, cam, pic.crop(BOTTOM_WINDOW))
        bottom, band_top = overlay_ui(bottom)
        top = pic.crop(TOP_WINDOW)
        im = Image.new("RGB", (240 + 12 + 240, 400), (20, 20, 24))
        im.paste(top, (0, 0))
        im.paste(bottom, (252, 40))
        if label:
            d = ImageDraw.Draw(im)
            _, hy, _ = project([(0, lm["top"], 0)], cam["eye"], cam["target"], cam["fov"])
            d.text((256, 4), name, fill=(255, 255, 255))
            d.text((256, 16), "head top y %.0f, band top %d, %.2f px/cm" % (
                hy[0], band_top, px_per_cm(cam["eye"], cam["target"], cam["fov"], 120)), fill=(255, 255, 255))
        shots.append(im)
    sheet = Image.new("RGB", (sum(s.width for s in shots) + 16 * (len(shots) - 1), 400), (0, 0, 0))
    x = 0
    for s in shots:
        sheet.paste(s, (x, 0))
        x += s.width + 16
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    sheet.save(out_png)
    print(out_png, "model height %.1f cm" % lm["top"])
    return sheet


def main(argv):
    cmd = argv[0] if argv else "cams"
    if cmd == "cams":
        names = argv[1:] or sorted(n for n in cameras() if n.startswith("cam_kby_normal") or "standing" in n)
        for n in names:
            c = cameras()[n]
            print("%-40s eye (%g, %g, %g) target (%g, %g, %g) fov %g: %.2f px/cm, axis at %.1f cm, "
                  "wallpaper scale %.3f" % ((n,) + c["eye"] + c["target"] + (
                      c["fov"], px_per_cm(c["eye"], c["target"], c["fov"], 120), axis_height(c["eye"], c["target"]),
                      wallpaper_scale(c))))
    elif cmd == "preview":
        args = list(argv[1:])
        mot, frame, out = None, 0, "framing.png"
        if "--mot" in args:
            i = args.index("--mot")
            spec = args.pop(i + 1)
            args.pop(i)
            mot, _, fr = spec.rpartition(":") if spec.rpartition(":")[2].isdigit() else (spec, "", "0")
            frame = int(fr or 0)
        if "--out" in args:
            i = args.index("--out")
            out = args.pop(i + 1)
            args.pop(i)
        names = args or ["cam_kby_normal_mid_1", "cam_kby_normal_far_1", "cam_kby_normal_far_2"]
        preview(names, os.path.join(OUT, out), mot=mot, frame=frame)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
