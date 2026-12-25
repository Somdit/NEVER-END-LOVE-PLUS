# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's school command buttons (SchoolCommandSprites."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import growth_mock as gm
import gen_cards_ui as gc
import cards_sub_mock as csm

FACE = {5: "btn_command_taiiku", 4: "btn_command_ongaku", 14: "btn_command_yasumu"}
REST = 14
C_FACE, C_ICON = 64.5, 23.5
RING_FACE, RING_ICON = (50.0, 60.0), (17.5, 23.0)
GLYPH_SCALE = 2.464


def pm(name):
    """a sprite at its own pixels, premultiplied."""
    im, _ = gc.sprite(name)
    a = np.asarray(im.convert("RGBA"), np.float64) / 255.0
    a[..., :3] *= a[..., 3:4]
    return a


def icon_of(kind):
    """the command's detail icon: icon_school_<x>_command -> icon_syousai_school_<x>."""
    return csm.KIND_ICON[kind].replace("icon_school_", "icon_syousai_school_").replace("_command", "")


def bilinear(img, x, y):
    h, w = img.shape[:2]
    x0 = np.clip(np.floor(x).astype(int), 0, w - 2)
    y0 = np.clip(np.floor(y).astype(int), 0, h - 2)
    fx, fy = np.clip(x - x0, 0, 1)[..., None], np.clip(y - y0, 0, 1)[..., None]
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy) + img[y0 + 1, x0] * (1 - fx) * fy +
            img[y0 + 1, x0 + 1] * fx * fy)


def rebuilt(icon):
    """a 130 px face from the base and the icon (see the module's text)."""
    face = pm(FACE[REST]).copy()
    h, w = face.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    r = np.hypot(xx - C_FACE, yy - C_FACE)
    face[r < RING_FACE[1] + 0.5] = (1, 1, 1, 1)
    g = pm(icon)
    rs = RING_ICON[0] + (r - RING_FACE[0]) * (RING_ICON[1] - RING_ICON[0]) / (RING_FACE[1] - RING_FACE[0])
    th = np.arctan2(yy - C_FACE, xx - C_FACE)
    ring = bilinear(g, C_ICON + rs * np.cos(th), C_ICON + rs * np.sin(th))
    ring[(r < RING_FACE[0] - 1.0) | (r > RING_FACE[1] + 1.0)] = 0
    gc.over(face, ring, 0, 0)
    gh, gw = g.shape[:2]
    yy2, xx2 = np.mgrid[0:gh, 0:gw]
    gl = g.copy()
    gl[np.hypot(xx2 - C_ICON, yy2 - C_ICON) >= RING_ICON[0] - 0.5] = 0
    lum = gl[..., :3].mean(2) / np.maximum(gl[..., 3], 1e-6)
    gl[lum > 0.85] = 0
    ws, hs = int(round(gw * GLYPH_SCALE)), int(round(gh * GLYPH_SCALE))
    gs = gc.resample_arr(gl, ws, hs)
    gm.over(face, gs, C_FACE - C_ICON * ws / float(gw), C_FACE - C_ICON * hs / float(gh))
    return face


_FACES = {}


def face(kind):
    """the command's 130 px face, premultiplied: the client's own where it has one, else rebuilt."""
    if kind not in _FACES:
        _FACES[kind] = pm(FACE[kind]) if kind in FACE else rebuilt(icon_of(kind))
    return _FACES[kind]


def sprite(kind):
    """the face as a prefab sprite override: the client's own sprite name, or a png sprite ref of the rebuilt face."""
    if kind in FACE:
        return FACE[kind]
    path = os.path.join(gm._ROT_DIR, "command_face_%02d.png" % kind)
    if not os.path.exists(path):
        from PIL import Image
        os.makedirs(gm._ROT_DIR, exist_ok=True)
        a = np.clip(face(kind), 0, 1)
        rgb = np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0)
        Image.fromarray(np.round(np.concatenate([rgb, a[..., 3:4]], -1) * 255).astype(np.uint8), "RGBA").save(path)
    return ("png", path)


def place(dst, kind, rect):
    """the face over dst at a rendered image node's rect (a prefab rendered with that node's image transparent)."""
    f = face(kind)
    w, h = int(round(rect.w)), int(round(rect.h))
    gm.over(dst, gc.resample_arr(f, w, h), rect.x, rect.y)


def main(out, video=None):
    kinds = list(range(1, 15))
    cells = [face(k) for k in kinds]
    cells += [rebuilt(icon_of(5)), rebuilt(icon_of(4))]
    W = 140
    sheet = np.ones((2 * W + 20, 8 * W + 10, 4)) * 0.55
    sheet[..., 3] = 1
    for i, c in enumerate(cells):
        gm.over(sheet, c, 5 + (i % 8) * W, 5 + (i // 8) * W)
    for k in kinds:
        print("%2d %s: %s" % (k, csm.es.KINDS[k] if hasattr(csm, "es") else k,
                              FACE.get(k) or "rebuilt from " + icon_of(k)))
    if video:
        from PIL import Image
        v = np.asarray(Image.open(video).convert("RGBA"), np.float64) / 255.0
        s = sheet.shape[1] / float(v.shape[1])
        v = gc.resample_arr(v, sheet.shape[1], int(v.shape[0] * s))
        sheet = np.concatenate([sheet, v], 0)
    gm.save(sheet, out)
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
