# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Sprites and timeline of the LovePlus Arcade 今日は何の日 calendar for the plugin overlay."""
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "tools", "arcade"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import pythons
import today_movie

BEMANI = os.path.join(local_paths.WORK, "tools", "bemaniutils")
TEX = os.path.join(local_paths.WP, "today_tex")
OUT = os.path.join(local_paths.WP, "gen", "today_sprites.inc")

S = 23 / 64

M = today_movie.numbers()
ROOT_Y = M["ROOT_Y"]
BAND_TOP = M["BAND_TOP"]
ARCADE_CX = M["ARCADE_CX"]
TAB_X, TAB_Y = M["TAB_X"], M["TAB_Y"]
STOP_X = M["STOP_X"]
SCROLL_FRAMES = 15
SCROLL_SPEED = M["SCROLL_SPEED"]
SLOT_PITCH = M["SLOT_PITCH"]
CIRCLE_Y = M["CIRCLE_Y"]
OBI_Y = M["OBI_Y"]
RING_S, RING_A = M["RING_S"], M["RING_A"]
HEART_S = M["HEART_S"]
HEART_OFFSETS = [(k, dx) for k, dx in M["HEART_SLOTS"] if k < 0]
HEART_DY = M["HEART_DY"]
HEART_ZOOM = 1.5
HEART_SHARPEN = (0.7, 60)
BOOK_W = 240
TALK_GAP = 2

RGBA_FILES = ["obi", "day-other", "day-today", "ic-play"] + ["month-%02d" % m for m in range(1, 13)]
MASK_FILES = ["cursor"] + ["num-%02d" % d for d in range(1, 32)]

PHASES = [i / 8 for i in range(-3, 4)]


def extract():
    if os.path.exists(os.path.join(TEX, "tex000_obi.png")):
        return
    from common import DATA
    os.makedirs(TEX, exist_ok=True)
    subprocess.run(pythons.command("3.10") + ["-m", "bemani.utils.afputils", "extract", "-s",
                    os.path.join(DATA, "graphic", "tex_today.bin"), TEX], cwd=BEMANI, check=True)


_src = {}


def source(name):
    """Arcade region as premultiplied RGBa, or (masks) its alpha as L."""
    if name not in _src:
        im = Image.open(os.path.join(TEX, "tex000_%s.png" % name)).convert("RGBA")
        _src[name] = im.getchannel("A") if name in MASK_FILES else im.convert("RGBa")
    return _src[name]


class Sprite:
    """Pre-rendered pixels: top-left (x, y) relative to its anchor, w x h."""

    def __init__(self, x, y, px):
        self.x, self.y, self.px = x, y, px
        self.h, self.w = px.shape[:2]
        self.mask = px.ndim == 2


def render(name, x0, y0, scale, sharpen=None):
    """Resample arcade region `name` so its top-left lands at (x0, y0) (fractional, in px relative to the anchor) at `scale` px per texel."""
    src = source(name)
    w, h = src.size
    pad = int(math.ceil(5 / scale)) + 2
    padded = Image.new(src.mode, (w + 2 * pad, h + 2 * pad), 0)
    padded.paste(src, (pad, pad))
    ix0, iy0 = math.floor(x0) - 3, math.floor(y0) - 3
    ix1, iy1 = math.ceil(x0 + w * scale) + 3, math.ceil(y0 + h * scale) + 3
    box = ((ix0 - x0) / scale + pad, (iy0 - y0) / scale + pad,
           (ix1 - x0) / scale + pad, (iy1 - y0) / scale + pad)
    out = padded.resize((ix1 - ix0, iy1 - iy0), Image.LANCZOS, box=box)
    if sharpen:
        out = out.filter(ImageFilter.UnsharpMask(radius=sharpen[0], percent=sharpen[1], threshold=0))
    px = np.array(out, dtype=np.uint8)
    if px.ndim == 3:
        px[..., :3] = np.minimum(px[..., :3], px[..., 3:4])
        alpha = px[..., 3]
    else:
        alpha = px
    ys, xs = np.nonzero(alpha)
    if not len(xs):
        return Sprite(0, 0, px[:1, :1] * 0)
    px = px[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy()
    return Sprite(ix0 + int(xs.min()), iy0 + int(ys.min()), px)


def crispness(s):
    a = (s.px if s.mask else s.px[..., 3]).astype(np.float64)
    return (a * a).sum() / max(1.0, a.sum())


def render_fitted(name, x0, y0, scale):
    """render() at the phase within +-3/8 px of (x0, y0) that gives the crispest glyph."""
    best = None
    for dy in PHASES:
        for dx in PHASES:
            s = render(name, x0 + dx, y0 + dy, scale)
            c = crispness(s) - 1e-3 * (abs(dx) + abs(dy))
            if best is None or c > best[0]:
                best = (c, s)
    return best[1]


def centred(name, cx, cy, scale, sharpen=None):
    w, h = source(name).size
    return render(name, cx - w * scale / 2, cy - h * scale / 2, scale, sharpen)


def opaque(s, thr=8):
    """Set of (x, y) relative to the anchor where s is visibly opaque."""
    a = s.px if s.mask else s.px[..., 3]
    return {(s.x + int(x), s.y + int(y)) for y, x in zip(*np.nonzero(a > thr))}


class Layout:
    pass


def build():
    """All sprites and tables, in band px."""
    extract()
    L = Layout()
    L.band_w = round(768 * S)
    L.slot_dx = round(SLOT_PITCH * S)
    assert L.band_w == 768 * S and L.slot_dx == SLOT_PITCH * S
    cx, cy = ARCADE_CX * S, (CIRCLE_Y - BAND_TOP) * S
    L.today_x, L.today_y = math.floor(cx), math.floor(cy)
    fx, fy = cx - L.today_x, cy - L.today_y

    L.tabs = [render_fitted("month-%02d" % m, TAB_X * S, 0.0, S) for m in range(1, 13)]
    L.obi = render("obi", 0.0, (OBI_Y - BAND_TOP) * S, S)
    L.day_other = centred("day-other", fx, fy, S)
    L.day_today = centred("day-today", fx, fy, S)
    nw, nh = source("num-01").size
    L.nums = [render_fitted("num-%02d" % d, fx - nw * S / 2, fy - nh * S / 2, S) for d in range(1, 32)]
    L.rings = [centred("cursor", fx, fy, S * k) for k in RING_S]
    tab_px = set().union(*(opaque(t) for t in L.tabs))
    book_left = L.today_x - BOOK_W // 2
    L.hearts, L.heart_nudge = [], []
    for slot, adx in HEART_OFFSETS:
        sx = L.today_x + L.slot_dx * slot
        for n in range(0, 40):
            nudge = n if slot == -2 else -n
            hx, hy = fx + (adx + nudge) * S, fy + HEART_DY * S
            final = centred("ic-play", hx, hy, S * HEART_ZOOM, HEART_SHARPEN)
            px = {(x + sx, y + L.today_y) for x, y in opaque(final)}
            if not (px & tab_px) and min(x for x, _y in px) >= book_left:
                break
        L.heart_nudge.append(nudge)
        L.hearts.append([centred("ic-play", hx, hy, S * HEART_ZOOM * k, HEART_SHARPEN) for k in HEART_S])

    cur = np.array(Image.open(os.path.join(TEX, "tex000_cursor.png")).convert("RGBA")).reshape(-1, 4)
    r, g, b = np.median(cur[cur[:, 3] > 200][:, :3], axis=0).astype(int)
    L.ring_tint = int(r) | int(g) << 8 | int(b) << 16

    band = L.tabs + [L.obi]
    slot = [L.day_other, L.day_today] + L.nums + L.rings + L.hearts[0] + L.hearts[1]
    top = min([s.y for s in band] + [L.today_y + s.y for s in slot])
    for s in band:
        s.y -= top
    L.today_y -= top
    L.band_h = max([s.y + s.h for s in band] + [L.today_y + s.y + s.h for s in slot])

    L.tab_dy = [round((y - (BAND_TOP - ROOT_Y)) * S) for y in TAB_Y]
    xs = [STOP_X[0] + SCROLL_SPEED * (SCROLL_FRAMES - f) for f in range(SCROLL_FRAMES)] + STOP_X
    L.row_dx = [round((x - ARCADE_CX) * S) for x in xs]
    L.ring_alpha = [round(a * 255) for a in RING_A]
    return L


def cname(i):
    return "spr_%d" % i


def emit(L):
    out = ["// Generated by plugin/tools/gen/gen_today.py from the arcade's tex_today.bin - game art,",
           "// keep out of git. Pre-rendered at the final screen size.",
           "// Pixels: premultiplied RGBA as u32 0xAABBGGRR, or 8-bit alpha masks.",
           "",
           "constexpr int TODAY_BAND_W = %d, TODAY_BAND_H = %d;" % (L.band_w, L.band_h),
           "constexpr int TODAY_X = %d, TODAY_Y = %d, SLOT_DX = %d;  // today's slot anchor, slot pitch"
           % (L.today_x, L.today_y, L.slot_dx),
           "constexpr int TAB_FRAMES = %d, ROW_FRAMES = %d, RING_FRAMES = %d, HEART_FRAMES = %d;"
           % (len(L.tab_dy), len(L.row_dx), len(L.rings), len(L.hearts[0])),
           "constexpr u32 RING_TINT = 0x%06x;" % L.ring_tint,
           "constexpr int TODAY_TALK_GAP = %d;  // px between the band and the message window" % TALK_GAP,
           "constexpr int SLOT_MIN = %d, SLOT_MAX = %d;  // day slots drawn, from today"
           % (math.ceil((-L.slot_dx - L.today_x - max(L.row_dx)) / L.slot_dx),
              math.floor((L.band_w + L.slot_dx - L.today_x - min(L.row_dx)) / L.slot_dx)),
           "static const s8 kHeartSlot[%d] = {%s};  // the hearts' days, from today"
           % (len(HEART_OFFSETS), ", ".join(str(k) for k, _ in HEART_OFFSETS)),
           "static const s8 kTabDy[%d] = {%s};" % (len(L.tab_dy), ", ".join(map(str, L.tab_dy))),
           "static const s16 kRowDx[%d] = {%s};" % (len(L.row_dx), ", ".join(map(str, L.row_dx))),
           "static const u8 kRingAlpha[%d] = {%s};" % (len(L.ring_alpha), ", ".join(map(str, L.ring_alpha))),
           ""]
    names = {}
    total = 0

    def put(s):
        n = cname(len(names))
        names[id(s)] = n
        if s.mask:
            vals = ["%d" % v for v in s.px.reshape(-1)]
            out.append("static const u8 %s_px[%d] = {" % (n, len(vals)))
            out.extend(",".join(vals[i:i + 32]) + "," for i in range(0, len(vals), 32))
            out.append("};")
            out.append("static const TodaySprite %s = {%d, %d, %d, %d, nullptr, %s_px};" % (n, s.x, s.y, s.w, s.h, n))
            return len(vals)
        p = s.px.reshape(-1, 4).astype(np.uint32)
        vals = ["0x%08x" % v for v in (p[:, 0] | p[:, 1] << 8 | p[:, 2] << 16 | p[:, 3] << 24)]
        out.append("static const u32 %s_px[%d] = {" % (n, len(vals)))
        out.extend(",".join(vals[i:i + 12]) + "," for i in range(0, len(vals), 12))
        out.append("};")
        out.append("static const TodaySprite %s = {%d, %d, %d, %d, %s_px, nullptr};" % (n, s.x, s.y, s.w, s.h, n))
        return len(vals) * 4

    def table(cn, sprites):
        out.append("static const TodaySprite *const %s[%d] = {%s};"
                   % (cn, len(sprites), ", ".join("&" + names[id(s)] for s in sprites)))

    for s in L.tabs + [L.obi, L.day_other, L.day_today] + L.nums + L.rings + L.hearts[0] + L.hearts[1]:
        total += put(s)
    out.append("#define spr_obi %s" % names[id(L.obi)])
    out.append("#define spr_day_other %s" % names[id(L.day_other)])
    out.append("#define spr_day_today %s" % names[id(L.day_today)])
    table("kMonthTabs", L.tabs)
    table("kDayNumbers", L.nums)
    table("kRing", L.rings)
    out.append("// Hearts beside the circles of the day before yesterday [0] and yesterday [1].")
    out.append("static const TodaySprite *const kHeart[2][%d] = {%s};" % (len(L.hearts[0]), ", ".join(
        "{%s}" % ", ".join("&" + names[id(s)] for s in hs) for hs in L.hearts)))
    return out, total


def main():
    L = build()
    out, total = emit(L)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
    print("band %dx%d px, today anchor (%d, %d), heart nudges %s arcade px, %d bytes of pixels -> %s"
          % (L.band_w, L.band_h, L.today_x, L.today_y, L.heart_nudge, total, OUT))


if __name__ == "__main__":
    main()
