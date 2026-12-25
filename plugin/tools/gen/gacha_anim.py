# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's gacha draw presentation (prefab GachaEffect, sharedassets8.assets."""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import every_date_ui as ed
import every_ui as eu

FPS = 30
PREFAB = ("sharedassets8.assets", "GachaEffect")
BASE = "GachaEffect/Canvas01/Gacha0101/"
CANVAS = (750.0, 1334.0)
GIRLS = ("manaka", "rinko", "nene")
SP_CARD, SP_BG, SP_QUOTE, SP_CARD4 = "@CARD", "@BG", "@QUOTE", "@CARD4"
PLACEHOLDER = {"GachaDummyCard0101": SP_CARD, "GachaDummyBg0101": SP_BG, "GachaDummyBg0101s": SP_BG,
               "GachaDummyQuote0101": SP_QUOTE}
SKIP_PARTS = ("/Cardname", "/Girlname", "/StarGroup_SRT", "Cardname_Bg", "/Frame_Btm_img", "/Frame_Top_img",
              "Book01_SRT", "Desktop01_SRT", "_ptcl", "/Sparkle_img", "/Hex_SRT")


def clip_names():
    out = []
    for r in (2, 3, 4):
        for g in (range(3) if r >= 3 else (None,)):
            stem = "Gacha0101_eject_rare%d" % r + ("_" + GIRLS[g] if g is not None else "")
            for part in ("on", "loop", "off"):
                out.append((r, g, part, stem + "_" + part))
    out.append((0, None, "start", "Gacha0101_start"))
    out.append((0, None, "exit", "Gacha0101_book_exit"))
    return out


class Node:
    def __init__(self, ui, path):
        self.ui, self.path = ui, path
        self.active = ui.active
        self.rt = dict(ui.rt) if ui.rt else None
        self.tf = getattr(ui, "tf", None)
        self.scale = tuple(self.rt["scale"]) if self.rt else ((self.tf[2], self.tf[3]) if self.tf else (1.0, 1.0))
        self.euler = 0.0
        self.tpos = None
        self.cg = ui.cg_alpha
        self.image = dict(ui.image) if ui.image else None
        self.children = []


_ROOTS = {}


def build(L):
    if id(L) not in _ROOTS:
        _ROOTS[id(L)] = L.load(*PREFAB)
    root = _ROOTS[id(L)][0]

    def mk(ui, path):
        n = Node(ui, path)
        n.children = [mk(c, path + "/" + c.name) for c in ui.children]
        return n
    return mk(root, root.name)


def walk(n):
    yield n
    for c in n.children:
        yield from walk(c)


def apply(tree, clip, t):
    paths = {}
    for n in walk(tree):
        rel = n.path[len(BASE):] if n.path.startswith(BASE) else n.path.split("/", 1)[-1]
        paths[eu.crc(rel)] = n
    for h, cls, prop, vals in clip.sample(t):
        n = paths.get(h)
        if n is None:
            continue
        v = vals[0]
        if prop == "m_IsActive":
            n.active = v > 0.5
        elif cls == "RectTransform" and prop.startswith("m_AnchoredPosition") and n.rt:
            pos = list(n.rt["pos"])
            pos["xy".index(prop[-1])] = v
            n.rt["pos"] = tuple(pos)
        elif cls == "RectTransform" and prop.startswith("m_SizeDelta") and n.rt:
            sz = list(n.rt["size"])
            sz["xy".index(prop[-1])] = v
            n.rt["size"] = tuple(sz)
        elif cls == "CanvasGroup" and prop == "m_Alpha":
            n.cg = v
        elif cls == "MonoBehaviour" and prop.startswith("m_Color.") and n.image is not None:
            c = list(n.image["color"])
            c["rgba".index(prop[-1])] = v
            n.image["color"] = tuple(c)
        elif cls == "Transform" and prop == "scale":
            n.scale = (vals[0], vals[1])
        elif cls == "Transform" and prop == "euler":
            n.euler = vals[2]
        elif cls == "Transform" and prop == "position":
            n.tpos = (vals[0], vals[1])


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def affine(tx, ty, rot, sx, sy):
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return [[c * sx, -s * sy, tx], [s * sx, c * sy, ty], [0, 0, 1]]


def layout(n, prect, M, alpha, out, skip):
    """prect: the parent's rect (x0, y0, x1, y1) in the parent's local units (y up)."""
    if not n.active:
        return
    if any(p in n.path for p in SKIP_PARTS):
        return
    rect = prect
    if n.rt:
        r = n.rt
        px0, py0, px1, py1 = prect
        ax0 = px0 + (px1 - px0) * r["amin"][0]
        ay0 = py0 + (py1 - py0) * r["amin"][1]
        ax1 = px0 + (px1 - px0) * r["amax"][0]
        ay1 = py0 + (py1 - py0) * r["amax"][1]
        w = (ax1 - ax0) + r["size"][0]
        h = (ay1 - ay0) + r["size"][1]
        cx = ax0 + (ax1 - ax0) * r["pivot"][0] + r["pos"][0]
        cy = ay0 + (ay1 - ay0) * r["pivot"][1] + r["pos"][1]
        if n.tpos is not None:
            cx, cy = n.tpos
        M = mat_mul(M, affine(cx, cy, n.euler, n.scale[0], n.scale[1]))
        rect = (-w * r["pivot"][0], -h * r["pivot"][1], w * (1 - r["pivot"][0]), h * (1 - r["pivot"][1]))
    elif n.tf is not None:
        tx, ty = (n.tpos if n.tpos is not None else (n.tf[0], n.tf[1]))
        M = mat_mul(M, affine(tx, ty, n.euler, n.scale[0], n.scale[1]))
        rect = (0, 0, 0, 0)
    if n.cg is not None:
        alpha *= n.cg
    im = n.image
    if im and im.get("enabled", True) and im.get("sprite") and alpha > 0.002:
        mat = im.get("material") or ""
        k = 2.0 if mat.startswith("Eff_UI") else 1.0
        col = im["color"]
        a = col[3] * k * alpha if not mat.startswith("Eff_UIad") else col[3] * k * alpha
        if a > 0.004:
            name = PLACEHOLDER.get(im["sprite"], im["sprite"])
            x0, y0, x1, y1 = rect
            cxl, cyl = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            wx = M[0][0] * cxl + M[0][1] * cyl + M[0][2]
            wy = M[1][0] * cxl + M[1][1] * cyl + M[1][2]
            sx = math.hypot(M[0][0], M[1][0])
            sy = math.hypot(M[0][1], M[1][1])
            rot = math.degrees(math.atan2(M[1][0], M[0][0]))
            tint = tuple(min(2.0, c * k) for c in col[:3])
            out.append(dict(sprite=name, node=n.path, w=abs(x1 - x0), h=abs(y1 - y0), x=wx, y=wy, sx=sx, sy=sy,
                            rot=rot, alpha=min(1.0, a), tint=tint, add=mat.startswith("Eff_UIad"),
                            ref=im.get("sprite_ref"), itype=im.get("type", 0)))
    for c in n.children:
        layout(c, rect, M, alpha, out, skip)


def frames(L, clip_name):
    clip = eu.clip_by_name(L.env, clip_name)
    if clip is None:
        return None, None
    n = max(1, int(round(clip.length * FPS)))
    out = []
    for f in range(n):
        tree = build(L)
        apply(tree, clip, f / float(FPS))
        ops = []
        g = tree
        for p in walk(tree):
            if p.path == BASE.rstrip("/"):
                g = p
        layout(g, (-CANVAS[0] / 2, -CANVAS[1] / 2, CANVAS[0] / 2, CANVAS[1] / 2),
               [[1, 0, 0], [0, 1, 0], [0, 0, 1]], 1.0, ops, ())
        out.append(ops)
    return out, clip
