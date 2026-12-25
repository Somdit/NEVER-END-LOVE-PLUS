# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The school strip during NLPP's 予定入力."""
import json
import math
import os
import struct
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import growth_mock as gm
import layout as lay
import every_school as es
import school_mock as sm
import hud_options_mock as ho
import hud_strip_mock as hs
import hud_strip_m2g as m2g
import mock_audit as ma
import home_page2 as nl

TW, TH = gm.TW, gm.TH
OUT = os.path.join(local_paths.WORK, "plugin", "host_m2h")
CLOCK_ARC = hs.CLOCK_ARC
STAT_ARC = m2g.STAT_ARC
FONT12 = os.path.join(local_paths.WORK, "nlpp", "img", "d00", "05370_FNTB.fntb")
FONT14 = os.path.join(local_paths.WORK, "nlpp", "img", "d00", "05371_FNTB.fntb")
CAP_SKIP = os.path.join(ho.CAP, "sat1_win.png")
CAP_NORMAL = os.path.join(ho.CAP, "e1_win.png")
NOTO = local_paths.NOTO_JP
ATTR_TEX = {1: "stat_tex_undo", 2: "stat_tex_chisiki", 3: "stat_tex_kanse", 4: "stat_tex_miryoku"}
ATTR_NAME = {1: "運動", 2: "知識", 3: "感性", 4: "魅力"}
GAUGE_BAR = ((0x58, 0xCB, 0xC4), (0x76, 0xBF, 0x6F), (0xF2, 0xB2, 0x43), (0x9F, 0x7B, 0xB3))
GAUGE_RISE = ((0xB0, 0xF4, 0xEA), (0xAE, 0xD9, 0x97), (0xF8, 0xDC, 0x88), (0xBB, 0xA4, 0xC9))
GAP_BLOCK, GAP_ITEM = 4, 3
CLEAR = 2
DIGIT_GAP = 2
BADGE = 11


def premul(t):
    t = t.astype(np.float64).copy()
    t[..., :3] *= t[..., 3:4]
    return t


def tint(t, rgb):
    """an NLPP texture with its colour replaced (as NLPP's code tints its white / ink pictures), straight alpha kept."""
    out = np.zeros(t.shape[:2] + (4,))
    out[..., 3] = t[..., 3]
    out[..., :3] = np.array(rgb, np.float64)[None, None] * t[..., 3:4]
    return out


def ntex(name, arc):
    return nl.tex_img(name, arc).astype(np.float64)


def ap_black():
    """the black colour (0..1) of the current 行動ポイント digits: the most common one the ten blue digit animations manl_pts_btn02_0_tag_act10..19 key on their digit's material (CLMC 0-2; '4' keys blue 205, the others 203)."""
    import bclan_dump
    files = nl.arc_files(CLOCK_ARC)
    seen = []
    for d in range(10):
        a = bclan_dump.parse(files["manl_pts_btn02_0_tag_act%02d.bclan" % (10 + d)])
        for ent, tags in a["entries"]:
            rgb = {int(t): keys[0][1] for magic, t, _typ, keys in tags if magic == "CLMC" and t in ("0", "1", "2")}
            if ent.endswith("_%02d" % d) and len(rgb) == 3:
                seen.append(tuple(int(round(rgb[c])) for c in range(3)))
    keys, counts = np.unique(np.array(seen), axis=0, return_counts=True)
    return keys[np.argmax(counts)] / 255.0


def mode_rgb(t, amin=0.99):
    """the most frequent colour of a texture's opaque texels (0..1)."""
    px = np.round(t[t[..., 3] >= amin][:, :3] * 255).astype(int)
    keys, counts = np.unique(px, axis=0, return_counts=True)
    return tuple(keys[np.argmax(counts)] / 255.0)


def hexc(c):
    return "#%02X%02X%02X" % tuple(int(round(v * 255)) for v in c[:3])


def put(dst, src, x, y):
    """src (premultiplied) over dst at integer (x, y): every placement is pixel-snapped."""
    assert float(x).is_integer() and float(y).is_integer(), (x, y)
    gm.gc.over(dst, src, int(x), int(y))


class Fntb(object):

    def __init__(self, path):
        self.path = path
        self.d = d = open(path, "rb").read()
        self.base, n, self.cw, self.ch = struct.unpack_from("<IHHH", d, 0)
        self.ent = {}
        for i in range(n):
            c, sz, xo, adv, off = struct.unpack_from("<IHBBI", d, 0x10 + 12 * i)
            self.ent[c.to_bytes((c.bit_length() + 7) // 8, "big").decode("utf-8")] = (sz, xo, adv, off)
        ys = np.where(self.glyph("0")[0].max(axis=1) > 0)[0]
        self.baseline = int(ys[-1])

    def glyph(self, c):
        if c == " " and c not in self.ent:
            return np.zeros((self.ch, self.cw)), 0, self.cw // 2
        sz, xo, adv, off = self.ent[c]
        b = self.d[self.base + off:self.base + off + sz]
        v = np.frombuffer(b, np.uint8)
        nib = np.stack([v >> 4, v & 15], axis=1).reshape(-1)[:self.cw * self.ch]
        return nib.reshape(self.ch, self.cw) / 15.0, xo, adv

    def run(self, text, rgb):
        """premultiplied image of the cell height, NLPP's own advances (no added tracking), and the glyphs' ink boxes [(char, x0, y0, x1, y1)] in it."""
        cells = [self.glyph(c) for c in text]
        w = sum(adv for _, _, adv in cells)
        out = np.zeros((self.ch, w, 4))
        x, inks = 0, []
        for c, (g, xo, adv) in zip(text, cells):
            win = g[:, xo:xo + adv]
            out[:, x:x + adv, 3] = np.maximum(out[:, x:x + adv, 3], win)
            ys, xs = np.where(win > 0.3)
            if len(ys):
                inks.append((c, x + int(xs[0]), int(ys[0]), x + int(xs[-1]) + 1, int(ys[-1]) + 1))
            x += adv
        out[..., :3] = np.array(rgb, np.float64)[None, None] * out[..., 3:4]
        return out, inks


F12, F14 = Fntb(FONT12), Fntb(FONT14)


def ink_box(img, thr=0.3):
    return ma._box(img, thr)


def palette():
    """every colour from NLPP's data: textures' texels, layout animations and the colours its code sets."""
    pal, src = {}, {}
    digit = ntex("main_left_tex_0", CLOCK_ARC)
    pal["ink"] = mode_rgb(digit)
    src["ink"] = "main_left_tex_0 (ClockInfo) opaque texels' mode: NLPP's digit ink"
    waku = ntex("stat_obj_wakuubase", STAT_ARC)
    pal["trough"] = tuple(waku[18, 140, :3])
    src["trough"] = "stat_obj_wakuubase texel (140, 18): the gauge trough"
    pal["rim"] = tuple(waku[11, 140, :3])
    src["rim"] = "stat_obj_wakuubase texel (140, 11): the white rim"
    pal["edge"] = tuple(waku[10, 140, :3])
    src["edge"] = "stat_obj_wakuubase texel (140, 10): the panel's outer grey edge"
    up = ntex("stat_icon_up", STAT_ARC)
    upc = up[(up[..., 3] >= 0.99) & (up[..., :3].max(axis=2) - up[..., :3].min(axis=2) > 0.3)]
    pal["up"] = mode_rgb(upc.reshape(-1, 1, 4))
    src["up"] = "stat_icon_up (KareshiPower): mode of its opaque red texels (the triangle; the rest is white)"
    for a in (1, 2, 3, 4):
        pal["bar%d" % a] = tuple(v / 255.0 for v in GAUGE_BAR[a - 1])
        src["bar%d" % a] = "GAUGE_BAR: %s's bar as NLPP's code sets it" % ATTR_NAME[a]
        pal["rise%d" % a] = tuple(v / 255.0 for v in GAUGE_RISE[a - 1])
        src["rise%d" % a] = "GAUGE_RISE: %s's bar while it rises, as NLPP's code sets it" % ATTR_NAME[a]
    black = ap_black()
    pal["ap"] = tuple(black + (1.0 - black) * np.array(pal["ink"]))
    src["ap"] = ("manl_pts_btn02_0_tag_act10 (ClockInfo): black colour #%02X%02X%02X, white #FFFFFF, "
                 "over the digit ink" % tuple(int(round(v * 255)) for v in black))
    pal["rank_S"], pal["rank_A"], pal["rank_B"], pal["rank_C"] = pal["up"], pal["bar3"], pal["ap"], pal["bar4"]
    src.update(rank_S="= up (EVERY's S pink)", rank_A="= bar3 感性 (EVERY's A yellow)",
               rank_B="= ap 行動ポイント (EVERY's B blue)", rank_C="= bar4 魅力 (EVERY's C purple)")
    pal["white"] = (1.0, 1.0, 1.0)
    src["white"] = "the rim / face (stat_obj_wakuubase's white)"
    return pal, src


class Layer(object):
    """a top-screen overlay and the record of what was placed on it."""

    def __init__(self, name):
        self.name = name
        self.img = np.zeros((TH, TW, 4))
        self.els = []

    def add(self, img, x, y, name, kind, container=None, align=None, baseline=None, size=None, src=""):
        put(self.img, img, x, y)
        b = ink_box(img)
        e = dict(text=name, kind=kind, ink=[b[0] + x, b[1] + y, b[2] + x, b[3] + y] if b else None,
                 container=[float(v) for v in container] if container is not None else None,
                 align=align, baseline=baseline, size=size, src=src)
        self.els.append(e)
        return e


def text_el(L, font, text, rgb, x, base, name, container=None, align=None, src=""):
    """a FNTB run with its baseline on row `base`."""
    img, inks = font.run(text, rgb)
    y = base - font.baseline
    e = L.add(img, x, y, name, "text", container, align, base, "FNTB %dx%d" % (font.cw, font.ch), src)
    e["glyph_h"] = min(i[4] - i[2] for i in inks if i[0] not in "ー-/+")
    return e, img


def digit_sprites(s, rgb=None):
    """NLPP's digit sprites at 1:1, DIGIT_GAP px between their inks."""
    tex = [ntex("main_left_tex_%s" % c, CLOCK_ARC) for c in s]
    imgs = []
    for t in tex:
        im = tint(t, rgb) if rgb else premul(t)
        b = ink_box(im)
        imgs.append(im[:, b[0]:b[2]])
    w = sum(i.shape[1] for i in imgs) + DIGIT_GAP * (len(imgs) - 1)
    out = np.zeros((tex[0].shape[0], w, 4))
    x = 0
    for im in imgs:
        put(out, im, x, 0)
        x += im.shape[1] + DIGIT_GAP
    ys = np.where(out[..., 3].max(axis=1) > 0.3)[0]
    return out, int(ys[-1])


def width(img):
    b = ink_box(img)
    return b[2] - b[0]


def nlpp_gauge(w, frac, rise, bar, light):
    waku = ntex("stat_obj_wakuubase", STAT_ARC)
    rows = waku[13:25]
    left, mid, right = rows[:, 77:81], rows[:, 140:141], rows[:, 204:207]
    body = np.concatenate([left, np.repeat(mid, w - left.shape[1] - right.shape[1], axis=1), right], axis=1)
    out = premul(body)
    full = w - left.shape[1] - right.shape[1]
    gage = ntex("stat_obj_gage", STAT_ARC)

    def bar_img(n, rgb):
        cols = np.concatenate([gage[:, :1], np.repeat(gage[:, 1:2], max(0, n - 1), axis=1)], axis=1)[:, :n]
        return tint(cols, rgb)
    n_rise = int(round(full * min(1.0, frac + rise)))
    n_cur = int(round(full * min(1.0, frac)))
    if rise > 0 and n_rise > n_cur:
        put(out, bar_img(n_rise, light), left.shape[1], 3)
    if n_cur > 0:
        put(out, bar_img(n_cur, bar), left.shape[1], 3)
    return out, dict(bar_x=left.shape[1], bar_w=full, cur_px=n_cur, rise_px=n_rise - n_cur if rise > 0 else 0)


def ring(D, band, inner, pal, digits_fn, BD=13, played=None):
    st = sm.ring_state(sm.MOCK["budget"], sm.MOCK["played"] if played is None else played)
    fills = st["fills"]
    rank = st["texts"]["MovingRank/RankText"]
    rest = st["values"]["RestTurnPane/SpriteValueIndicator"]
    ratio = rest / float(sm.MOCK["budget"])
    R = D / 2.0
    r_rim_in = R - 1 - 2 if D >= 34 else R - 1 - 1
    r_band_out = r_rim_in - 1
    r_band_in = r_band_out - band
    r_face = r_band_in - inner
    SS = 4
    n = D * SS
    yy, xx = np.mgrid[0:n, 0:n]
    dx = (xx + 0.5) / SS - R
    dy = (yy + 0.5) / SS - R
    r = np.hypot(dx, dy)
    f = (np.arctan2(-dx, -dy) / (2 * math.pi)) % 1.0
    col = np.zeros((n, n, 3))
    a = (r <= R).astype(np.float64)
    col[:] = pal["edge"]
    col[r < R - 1] = pal["white"]
    col[r < r_rim_in] = pal["trough"]
    inb = (r < r_band_out) & (r >= r_band_in)
    for name in ("Gauge_S", "Gauge_A", "Gauge_B", "Gauge_C"):
        m = inb & (f < fills[name])
        col[m] = pal["rank_" + name[-1]]
    col[r < r_band_in] = pal["trough"]
    col[r < r_face] = pal["white"]
    big = np.concatenate([col * a[..., None], a[..., None]], axis=2)
    img = cv2.resize(big, (D, D), interpolation=cv2.INTER_AREA)
    out = np.zeros((D + 8, D + 8, 4))
    put(out, img, 4, 4)
    dimg, dbase = digits_fn(str(rest))
    b = ink_box(dimg)
    dx0 = int(round(4 + R - (b[0] + b[2]) / 2.0))
    dy0 = int(round(4 + R - (b[1] + b[3]) / 2.0))
    put(out, dimg, dx0, dy0)
    rm = (r_band_out + r_band_in) / 2.0
    th = 2 * math.pi * ratio
    lh = None
    if rank:
        m = BD * SS
        yy, xx = np.mgrid[0:m, 0:m]
        rr = np.hypot((xx + 0.5) / SS - BD / 2.0, (yy + 0.5) / SS - BD / 2.0)
        bc = np.zeros((m, m, 3))
        bc[:] = pal["rank_" + rank]
        ba = (rr <= BD / 2.0).astype(np.float64)
        badge = cv2.resize(np.concatenate([bc * ba[..., None], ba[..., None]], axis=2), (BD, BD),
                           interpolation=cv2.INTER_AREA)
        letter, _ = F12.run(rank, pal["white"])
        lb = ink_box(letter)
        put(badge, letter, int(round(BD / 2.0 - (lb[0] + lb[2]) / 2.0)), int(round(BD / 2.0 - (lb[1] + lb[3]) / 2.0)))
        lh = lb[3] - lb[1]
    else:
        badge = None
    meta = dict(D=D, radii=dict(outer=R, rim_in=r_rim_in, band_out=r_band_out, band_in=r_band_in, face=r_face),
                rest=rest, ratio=round(ratio, 4), fills={k: round(v, 4) for k, v in fills.items()}, rank=rank,
                digits_ink=[dx0 + b[0] - 4, dy0 + b[1] - 4, dx0 + b[2] - 4, dy0 + b[3] - 4],
                face_chord_at_digit_rows=round(2 * math.sqrt(max(0.0, r_face ** 2 - ((b[3] - b[1]) / 2.0) ** 2)), 1),
                digits_w=b[2] - b[0], badge_d=BD, badge_r=rm, angle=th, letter_h=lh)
    return out, meta, badge


def footer_rect():
    f = hs.hud_panes()["main_left_underflame"]
    return f


def band_box():
    """the footer's visible content box: the underflame pane's rows below its first row, to the screen's last row, inside the screen's columns."""
    f = footer_rect()
    x0 = max(0, int(round(f.x))) + 1
    x1 = min(TW, int(round(f.x1))) - 2
    y0 = int(round(f.y)) + 1
    return lay.Rect(x0, y0, x1 - x0, TH - 1 - y0)


def footer_ap(ap, ap_max, pal):
    files = nl.arc_files(CLOCK_ARC)
    b = files["manl_lyt_left_0.bclyt"]
    scale = {}
    p = struct.unpack_from("<H", b, 6)[0]
    while p < len(b):
        m = b[p:p + 4]
        sz = struct.unpack_from("<I", b, p + 4)[0]
        if m == b"pan1":
            nm = b[p + 12:p + 28].split(b"\0")[0].decode()
            scale[nm] = struct.unpack_from("<2f", b, p + 60)[0]
        p += sz
    hud = nl.parse_bclyt(b)
    pos = {}
    for i, q in enumerate(hud):
        tx, ty = nl.abs_t(hud, i)
        pos[q["name"]] = (120 - ty, 200 - tx)
    out = np.zeros((TH, TW, 4))
    rects = {}

    def place(pane, tex, rgb=None):
        cx, cy = pos[pane]
        s = scale[pane]
        t = ntex(tex, CLOCK_ARC)
        img = tint(t, rgb) if rgb else premul(t)
        if s != 1.0:
            img = cv2.resize(img, (int(round(t.shape[1] * s)), int(round(t.shape[0] * s))), interpolation=cv2.INTER_AREA)
        x, y = int(round(cx - img.shape[1] / 2.0)), int(round(cy - img.shape[0] / 2.0))
        put(out, img, x, y)
        bb = ink_box(img)
        rects[pane] = dict(tex=tex, scale=s, centre=[cx, cy], ink=[x + bb[0], y + bb[1], x + bb[2], y + bb[3]])
    place("manl_pos_app05_0", "main_left_tex_koudoupoint")
    cur = "%02d" % ap
    place("manl_pos_btn13_0", "main_left_tex_" + cur[0], pal["ap"])
    place("manl_pos_btn14_0", "main_left_tex_" + cur[1], pal["ap"])
    place("manl_pos_app07_0", "main_left_surasyu")
    mx = "%02d" % ap_max
    place("manl_pos_btn15_0", "main_left_tex_" + mx[0])
    place("manl_pos_btn16_0", "main_left_tex_" + mx[1])
    others = {}
    for pane in ("manl_pos_btn20_0", "manl_pos_btn12_0", "manl_pos_app13_0", "manl_pos_btn29_0", "manl_pos_btn30_0",
                 "manl_pos_btn31_0", "manl_pos_btn32_0", "manl_pos_btn33_0", "manl_pos_btn37_0"):
        others[pane] = dict(centre=list(pos[pane]), scale=scale[pane])
    return out, rects, others


def check_footer(rects, pal):
    e1 = ho.screens(CAP_NORMAL)[0][..., :3]
    s1 = ho.screens(CAP_SKIP)[0][..., :3]
    d = (np.abs(e1 - s1).max(axis=2) > 70 / 255.0)
    d[:359] = False
    cols = np.where(d.any(axis=0))[0]
    groups = np.split(cols, np.where(np.diff(cols) > 2)[0] + 1)
    cap = []
    for g in groups:
        rr = np.where(d[:, g[0]:g[-1] + 1].any(axis=1))[0]
        cap.append([int(g[0]), int(rr[0]), int(g[-1]) + 1, int(rr[-1]) + 1])
    label = [min(c[0] for c in cap if c[2] < 100), min(c[1] for c in cap if c[2] < 100),
             max(c[2] for c in cap if c[2] < 100), max(c[3] for c in cap if c[2] < 100)]
    right = [c for c in cap if c[0] >= 100]
    cur = [right[0][0], min(right[0][1], right[1][1]), right[1][2], max(right[0][3], right[1][3])]
    ours = {"label": rects["manl_pos_app05_0"]["ink"],
            "current": [rects["manl_pos_btn13_0"]["ink"][0], rects["manl_pos_btn13_0"]["ink"][1],
                        rects["manl_pos_btn14_0"]["ink"][2], rects["manl_pos_btn14_0"]["ink"][3]],
            "slash": rects["manl_pos_app07_0"]["ink"],
            "maximum": [rects["manl_pos_btn15_0"]["ink"][0], rects["manl_pos_btn15_0"]["ink"][1],
                        rects["manl_pos_btn16_0"]["ink"][2], rects["manl_pos_btn16_0"]["ink"][3]]}
    capd = {"label": label, "current": cur, "slash": right[2], "maximum": [right[3][0], right[3][1], right[4][2], right[4][3]]}
    return {k: dict(capture=capd[k], layout=ours[k], delta=[ours[k][i] - capd[k][i] for i in range(4)]) for k in ours}


def data():
    tg, v = m2g.targets(True)
    return dict(level=es.LEVELS[sm.MOCK["level"]][0], targets=tg, ap=sm.HUD["ap"], ap_max=sm.HUD["ap_max"])


def place_ring(L, rg, rmeta, x, y, D):
    e = L.add(rg, x - 4, y - 4, "ring %d" % rmeta["rest"], "ring", [x, y, D, D], [1, 1], src="RestTurnIndicator restyled")
    e["ring"] = rmeta
    e["badge_px"] = None
    return e


def place_badge(L, ringe, badge, fixed=None):
    """MovingRank at the ring's end: EVERY puts it at a fixed radius on the ring."""
    if badge is None:
        return
    m = ringe["ring"]
    x, y = int(ringe["container"][0]), int(ringe["container"][1])
    R, BD, th = m["radii"]["outer"], m["badge_d"], m["angle"]
    r0 = m["badge_r"]
    if fixed:
        th, r0 = 2 * math.pi * fixed[0], fixed[1]
    f = footer_rect()
    rows = (int(round(f.y)), TH)
    obst = [e["ink"] for e in L.els if e is not ringe and e["ink"]]
    d = m["digits_ink"]
    obst.append([x + d[0], y + d[1], x + d[2], y + d[3]])
    def clear_of(cx, cy, o):
        qx = min(max(cx, o[0]), o[2])
        qy = min(max(cy, o[1]), o[3])
        return math.hypot(cx - qx, cy - qy) >= BD / 2.0 + 1
    chosen = None
    cands = sorted(np.arange(0, R + BD / 2.0 + 0.01, 0.5), key=lambda v: (abs(v - r0), -v))
    for r in cands:
        bx = int(round(x + R - r * math.sin(th) - BD / 2.0))
        by = int(round(y + R - r * math.cos(th) - BD / 2.0))
        box = [bx, by, bx + BD, by + BD]
        if rows[0] <= box[1] and box[3] <= rows[1] and all(clear_of(bx + BD / 2.0, by + BD / 2.0, o) for o in obst):
            chosen = (float(r), box)
            break
    if chosen is None:
        r = r0
        bx = int(round(x + R - r * math.sin(th) - BD / 2.0))
        by = int(round(y + R - r * math.cos(th) - BD / 2.0))
        chosen = (None, [bx, by, bx + BD, by + BD])
    r, box = chosen
    e = L.add(badge, box[0], box[1], "badge " + m["rank"], "badge", src="MovingRank restyled")
    e["badge_radius"] = r
    e["glyph_h"] = m["letter_h"]
    ringe["badge_px"] = box
    ringe["badge_radius"] = r


def variant_v1(pal, D, played=None):
    """V1, the group centred on the footer: [level] [ring 38] [two rows: NLPP's attribute lettering | NLPP's gauge | current/goal | +n]."""
    L = Layer("V1")
    bx = band_box()
    RD = 38
    rg, rmeta, badge = ring(RD, 2, 1, pal, lambda s: digit_sprites(s), BADGE, played)
    lv_img, _ = F12.run(D["level"], pal["ink"])
    lab = {a: premul(ntex(ATTR_TEX[a], STAT_ARC)) for a, _, _, _ in D["targets"]}
    nums = {a: F12.run("%d/%d" % (v, g), pal["ink"])[0] for a, v, g, _ in D["targets"]}
    gains = {a: F12.run("+%d" % p, pal["up"])[0] for a, _, _, p in D["targets"] if p > 0}
    w_lab = max(width(i) for i in lab.values())
    w_num = max(width(i) for i in nums.values())
    w_gain = max([width(i) for i in gains.values()] + [width(F12.run("+0000", pal["up"])[0])])
    w_lv = width(lv_img)
    fixed = w_lv + GAP_BLOCK + RD + GAP_BLOCK + w_lab + GAP_ITEM + GAP_ITEM + w_num + GAP_ITEM + w_gain
    gw = bx.w - fixed
    total = fixed + gw
    x0 = bx.x + (bx.w - total) // 2
    cy2 = bx.y * 2 + bx.h
    lb = ink_box(lv_img)
    ly = (cy2 - (lb[1] + lb[3])) // 2
    e = L.add(lv_img, x0 - lb[0], ly, D["level"], "text", [x0, bx.y, w_lv, bx.h], [0, 1],
              ly + F12.baseline, "FNTB 12x13", "es.LEVELS")
    e["glyph_h"] = lb[3] - lb[1]
    rx = x0 + w_lv + GAP_BLOCK
    ry = (cy2 - RD) // 2
    ringe = place_ring(L, rg, rmeta, rx, ry, RD)
    rows_x = rx + RD + GAP_BLOCK
    lab_h = lab[D["targets"][0][0]].shape[0]
    row_gap = 4
    top = (cy2 - (2 * lab_h + row_gap)) // 2
    for i, (a, v, g, p) in enumerate(D["targets"]):
        B = top + i * (lab_h + row_gap) + lab_h - 1
        rowr = [rows_x, B - lab_h + 1, x0 + total - rows_x, lab_h]
        e = L.add(lab[a], rows_x, B - lab_h + 1, ATTR_NAME[a], "lettering", rowr, [0, 2], B,
                  "NLPP lettering 32x14", ATTR_TEX[a])
        e["glyph_h"] = e["ink"][3] - e["ink"][1]
        gx = rows_x + w_lab + GAP_ITEM
        gimg, gm_ = nlpp_gauge(gw, v / float(g), p / float(g), pal["bar%d" % a], pal["rise%d" % a])
        gy = B - lab_h + 1 + (lab_h - gimg.shape[0]) // 2
        e = L.add(gimg, gx, gy, "gauge %s" % ATTR_NAME[a], "gauge", rowr, None, src="stat_obj_wakuubase + stat_obj_gage")
        e["gauge"] = gm_
        nx = gx + gw + GAP_ITEM
        ni = nums[a]
        nb = ink_box(ni)
        e = L.add(ni, nx + w_num - nb[2], B - F12.baseline, "%d/%d" % (v, g), "text", [nx, B - 12, w_num, 13],
                  [2, 2], B, "FNTB 12x13", "School goal / progress")
        e["glyph_h"] = 9
        if p > 0:
            gi = gains[a]
            gb = ink_box(gi)
            e = L.add(gi, nx + w_num + GAP_ITEM - gb[0], B - F12.baseline, "+%d" % p, "text",
                      [nx + w_num + GAP_ITEM, B - 12, w_gain, 13], [0, 2], B, "FNTB 12x13", "School.turn_points")
            e["glyph_h"] = 9
    place_badge(L, ringe, badge)
    L.meta = dict(group_x=[x0, x0 + total], ring=[rx, ry, RD], gauge_w=gw,
                  widths=dict(level=w_lv, lettering=w_lab, numbers=w_num, gain=w_gain), band=list(map(float, bx)))
    return L


def variant_v2(pal, D, normal=False, played=None):
    """V2: line 1 carries all the text on one baseline, the same rows in both modes: target 1's name and current/goal right-aligned towards the centre, the level centred, target 2's name and current/goal."""
    L = Layer("V2" + (" normal" if normal else ""))
    bx = band_box()
    RD = 27
    rg, rmeta, badge = ring(RD, 2, 1, pal, lambda s: (F12.run(s, pal["ink"])[0], F12.baseline), BADGE, played)
    cx2 = bx.x * 2 + bx.w
    desc = ink_box(F12.run("/", pal["ink"])[0])[3] - 1 - F12.baseline
    B1 = NORMAL_INK_TOP - CLEAR - 1 - desc
    assert B1 - F12.baseline + 1 >= bx.y, (B1, bx.y)
    lv_img, _ = F12.run(D["level"], pal["ink"])
    lb = ink_box(lv_img)
    lx = (cx2 - (lb[0] + lb[2])) // 2
    e = L.add(lv_img, lx, B1 - F12.baseline, D["level"], "text", [lx + lb[0], B1 - 12, lb[2] - lb[0], 13], [1, 2], B1,
              "FNTB 12x13", "es.LEVELS")
    e["glyph_h"] = lb[3] - lb[1]
    ry = B1 + 2
    assert ry + RD <= bx.y1, (ry, RD, bx.y1)
    rx = (cx2 - RD) // 2
    ringe = place_ring(L, rg, rmeta, rx, ry, RD)
    widest = width(F12.run(str(sm.MOCK["budget"]), pal["ink"])[0])
    r_fix = widest / 2.0 + BADGE / 2.0 + 1
    badge_x1 = int(math.ceil(rx + RD / 2.0 + r_fix + BADGE / 2.0))
    up = premul(ntex("stat_icon_up", STAT_ARC))
    half = max(cx2 / 2.0 - min(lx + lb[0], rx), max(lx + lb[2], rx + RD, badge_x1) - cx2 / 2.0)
    inner_l = int(math.floor(cx2 / 2.0 - half)) - GAP_BLOCK
    inner_r = int(math.ceil(cx2 / 2.0 + half)) + GAP_BLOCK
    bw = min(inner_l - bx.x, bx.x1 - inner_r)
    blocks = [lay.Rect(inner_l - bw, bx.y, bw, bx.h), lay.Rect(inner_r, bx.y, bw, bx.h)]
    gain_w = width(F12.run("+0000", pal["up"])[0])
    for k, (blk, (a, v, g, p)) in enumerate(zip(blocks, D["targets"])):
        e, nimg = text_el(L, F12, ATTR_NAME[a], pal["ink"], blk.x, B1, ATTR_NAME[a], [blk.x, B1 - 12, blk.w, 13], [0, 2],
                          "NLPP's word, FNTB")
        numt = "%d/%d" % (v, g)
        ni, _ = F12.run(numt, pal["ink"])
        nb = ink_box(ni)
        end = blk.x1 - (up.shape[1] + GAP_ITEM if normal else 0)
        e2 = L.add(ni, end - nb[2], B1 - F12.baseline, numt, "text", [blk.x, B1 - 12, end - blk.x, 13], [2, 2], B1,
                   "FNTB 12x13", "School goal / progress")
        e2["glyph_h"] = 9
        if normal:
            if p > 0:
                ub = ink_box(up)
                L.add(up, blk.x1 - ub[2], B1 - ub[3] + 1, "UP mark", "icon", [blk.x1 - up.shape[1], B1 - 12, up.shape[1], 13],
                      [2, 2], B1, "stat_icon_up 10x10", "NLPP's UP")
            continue
        gw = blk.w - GAP_ITEM - gain_w
        gimg, gmeta = nlpp_gauge(gw, v / float(g), p / float(g), pal["bar%d" % a], pal["rise%d" % a])
        g_top = ry + (RD - gimg.shape[0]) // 2
        e = L.add(gimg, blk.x, g_top, "gauge %s" % ATTR_NAME[a], "gauge", [blk.x, g_top, gw, gimg.shape[0]], None,
                  src="stat_obj_wakuubase + stat_obj_gage")
        e["gauge"] = gmeta
        if p > 0:
            gi, _ = F12.run("+%d" % p, pal["up"])
            gb = ink_box(gi)
            yy = g_top + (gimg.shape[0] - (gb[3] - gb[1])) // 2 - gb[1]
            e = L.add(gi, blk.x + gw + GAP_ITEM - gb[0], yy, "+%d" % p, "text",
                      [blk.x + gw + GAP_ITEM, g_top, gain_w, gimg.shape[0]], [0, 1], yy + F12.baseline,
                      "FNTB 12x13", "School.turn_points")
            e["glyph_h"] = 9
    place_badge(L, ringe, badge, fixed=(0.75, r_fix))
    L.meta = dict(ring=[rx, ry, RD], line1_baseline=B1, badge_fixed=dict(angle="3 o'clock", radius=r_fix), blocks=[list(map(float, b)) for b in blocks],
                  band=list(map(float, bx)))
    return L


def badge_sweep(make, nlpp_boxes=()):
    """the badge at every state of the week (played 0 .. T-1): its box against the other elements' ink, NLPP's ink (CLEAR px) and the band's rows."""
    bx = band_box()
    out = []
    for played in range(sm.MOCK["budget"]):
        L = make(played)
        ringe = next(e for e in L.els if e["kind"] == "ring")
        b = ringe["badge_px"]
        if not b:
            out.append(dict(played=played, rank="", badge=None))
            continue
        hits = [e["text"] for e in L.els if e is not ringe and e["kind"] != "badge" and e["ink"]
                and min(b[2], e["ink"][2]) - max(b[0], e["ink"][0]) > 0 and min(b[3], e["ink"][3]) - max(b[1], e["ink"][1]) > 0]
        hits += ["NLPP " + n for n, c in nlpp_boxes
                 if min(b[2], c[2] + CLEAR) - max(b[0], c[0] - CLEAR) > 0 and min(b[3], c[3] + CLEAR) - max(b[1], c[1] - CLEAR) > 0]
        outside = b[1] < bx.y or b[3] > bx.y1
        out.append(dict(played=played, rest=ringe["ring"]["rest"], rank=ringe["ring"]["rank"], badge=b, hits=hits,
                        outside_band=outside, radius=ringe["badge_radius"], every_radius=ringe["ring"]["badge_r"],
                        digits_w=ringe["ring"]["digits_w"], face_chord=ringe["ring"]["face_chord_at_digit_rows"]))
    return out


NORMAL_INK_TOP = None


def audit(L, nlpp_boxes=()):
    els = [dict(e) for e in L.els if e["ink"]]
    for e in els:
        if e["container"] and e["align"]:
            e["dx"], e["dy"], e["overflow"] = ma.offsets(e)
        else:
            e["dx"] = e["dy"] = None
            e["overflow"] = []
        e["overlaps"] = []
        for f in els:
            if f is e:
                continue
            a, b = e["ink"], f["ink"]
            if min(a[2], b[2]) - max(a[0], b[0]) > 0 and min(a[3], b[3]) - max(a[1], b[1]) > 0:
                if not (e["kind"] == "ring" or f["kind"] == "ring"):
                    e["overlaps"].append(f["text"])
        e["collides_nlpp"] = []
        for name, b in nlpp_boxes:
            a = e["ink"]
            if min(a[2], b[2] + CLEAR) - max(a[0], b[0] - CLEAR) > 0 and min(a[3], b[3] + CLEAR) - max(a[1], b[1] - CLEAR) > 0:
                e["collides_nlpp"].append(name)
    rows = {}
    for e in els:
        if e["baseline"] is not None:
            rows.setdefault(e["baseline"], []).append(e)
    gaps = {}
    for b, es_ in rows.items():
        s = sorted(es_, key=lambda e: e["ink"][0])
        gaps[str(b)] = [(s[i]["text"], s[i + 1]["text"], s[i + 1]["ink"][0] - s[i]["ink"][2]) for i in range(len(s) - 1)]
    nb = []
    for e in els:
        right = [f for f in els if f is not e and f["ink"][0] >= e["ink"][2]
                 and min(e["ink"][3], f["ink"][3]) - max(e["ink"][1], f["ink"][1]) > 0]
        if right:
            f = min(right, key=lambda f: f["ink"][0])
            nb.append((e["text"], f["text"], f["ink"][0] - e["ink"][2]))
    gh = [e["glyph_h"] for e in els if e.get("glyph_h")]
    return dict(elements=els, baselines=gaps, neighbour_gaps=nb, min_glyph_h=min(gh) if gh else None)


def compose(frame, *layers):
    out = frame.copy()
    for l in layers:
        gm.gc.over(out, l, 0, 0)
    return out


def zoom(img, y0, y1, k=3):
    c = img[y0:y1]
    return np.repeat(np.repeat(c, k, axis=0), k, axis=1)


def save_rgb(p, path):
    gm.save(p, path)


def font(px):
    return ImageFont.truetype(NOTO, px)


def typography_sheet(pal, src, Ls, path):
    """the type scale, the colours with their NLPP sources, and the spacing constants."""
    W = 1100
    sheet = Image.new("RGB", (W, 1300), (40, 40, 44))
    d = ImageDraw.Draw(sheet)
    f16, f13 = font(16), font(13)
    y = 12
    d.text((12, y), "Typography / palette / spacing (school strip m2h) - every glyph NLPP's own, 1:1", font=f16, fill=(240, 240, 240))
    y += 30
    samples = []
    di, dbase = digit_sprites("0123456789")
    samples.append(("D15  digit sprites main_left_tex_0..9 (ClockInfo) 1:1, ink 15 px, inks 2 px apart (NLPP's gap in '50')",
                    di, "the ring's turns (V1)"))
    samples.append(("L14  lettering stat_tex_undo/chisiki/kanse/miryoku (KareshiPower) 1:1, 32x14",
                    np.concatenate([premul(ntex(ATTR_TEX[a], STAT_ARC)) for a in (1, 2, 3, 4)], axis=1),
                    "attribute names (V1)"))
    t12, _ = F12.run("中級 運動 知識 1480/2417 +715 SABC", pal["ink"])
    samples.append(("T12  FNTB img.bin 5370, 12x13 cells, NLPP's advances (kanji 12, digits 6); cap 9-10 px, kanji 11 px",
                    t12, "level, numbers, +n, rank letter (V1, V2)"))
    t14, _ = F14.run("0123456789 中級", pal["ink"])
    samples.append(("T14  FNTB img.bin 5371, 14x14 cells (measured, not used: 63 px for 1480/2417 vs 54)", t14, "not used"))
    up = premul(ntex("stat_icon_up", STAT_ARC))
    samples.append(("UP   stat_icon_up (KareshiPower) 10x10 1:1", up, "the rise in normal mode (V2)"))
    for cap, im, use in samples:
        bg = np.ones(im.shape[:2] + (4,))
        bg[..., :3] = 0.9
        gm.gc.over(bg, im, 0, 0)
        rgb = np.round(np.clip(bg[..., :3], 0, 1) * 255).astype(np.uint8)
        i1 = Image.fromarray(rgb)
        i4 = i1.resize((i1.width * 4, i1.height * 4), Image.NEAREST)
        d.text((12, y), cap, font=f13, fill=(230, 230, 230))
        d.text((12, y + 18), "used for: " + use + "   ink h %s px" % (ink_box(im)[3] - ink_box(im)[1]), font=f13,
               fill=(170, 170, 180))
        sheet.paste(i1, (12, y + 40))
        sheet.paste(i4, (12 + i1.width + 16, y + 40))
        y += 40 + i4.height + 16
    d.text((12, y), "Colours (sampled; nothing typed)", font=f16, fill=(240, 240, 240))
    y += 26
    keys = ["ink", "trough", "rim", "edge", "bar1", "bar2", "bar3", "bar4", "rise1", "rise2", "rise3", "rise4", "ap", "up",
            "rank_S", "rank_A", "rank_B", "rank_C"]
    for k in keys:
        c = tuple(int(round(v * 255)) for v in pal[k][:3])
        d.rectangle([12, y, 40, y + 16], fill=c, outline=(200, 200, 200))
        d.text((48, y), "%-7s %s  %s" % (k, hexc(pal[k]), src[k]), font=f13, fill=(225, 225, 225))
        y += 21
    y += 8
    for line in ("Alpha: our strip is opaque (1.0) everywhere except the anti-aliased edges of the ring and badge "
                 "(4x supersampled coverage) and the glyphs' own coverage (FNTB 4 bpp).",
                 "The only translucency is NLPP's own footer main_left_underflame (texel alpha 170 / 221 = 0.67 / 0.87).",
                 "Type scale: V1 = D15 (turns) + L14 (attribute names) + T12 (level, numbers, +n, rank);  "
                 "V2 = T12 only (+ the 10 px UP mark in normal mode)."):
        d.text((12, y), line, font=f13, fill=(225, 225, 225))
        y += 20
    d.text((12, y), "Spacing (OURS): %d px between groups, %d px between an item and its value, %d px from NLPP's ink; "
                    "all positions integer (pixel-snapped), vertical centring on the footer's measured rows."
           % (GAP_BLOCK, GAP_ITEM, CLEAR), font=f13, fill=(225, 225, 225))
    y += 22
    for L, A in Ls:
        d.text((12, y), "%s: baselines %s; min glyph h %s px; neighbour gaps %s" % (
            L.name, sorted(int(b) for b in A["baselines"]), A["min_glyph_h"],
            sorted(set(g for _, _, g in A["neighbour_gaps"]))), font=f13, fill=(200, 220, 200))
        y += 20
    sheet.crop((0, 0, W, y + 12)).save(path)


def contact(rows, path):
    """one row per variant: skip 1x, normal 1x, then the 3x footer crops stacked."""
    pad = 12
    f = font(14)
    blocks = []
    for cap, imgs in rows:
        ims = []
        for c2, p in imgs:
            a = np.clip(p, 0, 1)
            rgb = np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0)
            ims.append((c2, Image.fromarray(np.round(rgb * 255).astype(np.uint8), "RGB")))
        blocks.append((cap, ims))
    W = max(sum(i.width for _, i in ims) + pad * (len(ims) + 1) for _, ims in blocks)
    H = sum(max(i.height for _, i in ims) + 2 * pad + 44 for _, ims in blocks)
    sheet = Image.new("RGB", (W, H), (36, 36, 40))
    d = ImageDraw.Draw(sheet)
    y = pad
    for cap, ims in blocks:
        d.text((pad, y), cap, font=font(16), fill=(240, 240, 240))
        x = pad
        for c2, im in ims:
            d.text((x, y + 22), c2, font=f, fill=(200, 200, 210))
            sheet.paste(im, (x, y + 44))
            x += im.width + pad
        y += max(i.height for _, i in ims) + 2 * pad + 44
    sheet.save(path)


def label(img, text):
    out = img.copy()
    t = gm.text(text, 8, gm.WHITE, True)
    bgp = np.zeros((t.shape[0] + 2, t.shape[1] + 4, 4))
    bgp[..., 3] = 0.7
    gm.over(bgp, t, 2, 1)
    gm.over(out, bgp, TW - bgp.shape[1] - 1, 41)
    return out


def main(argv):
    global NORMAL_INK_TOP
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    top, _ = ho.screens(CAP_SKIP)
    pal, src = palette()
    D = data()
    ap_layer, ap_rects, ap_others = footer_ap(D["ap"], D["ap_max"], pal)
    NORMAL_INK_TOP = min(r["ink"][1] for r in ap_rects.values())
    nlpp_boxes = [(r["tex"], r["ink"]) for r in ap_rects.values()]
    fcheck = check_footer(footer_ap(50, 50, pal)[1], pal)
    normal = compose(top, ap_layer)
    bx = band_box()
    y0 = int(bx.y) - 20
    shots, audits, rows = {}, {}, []
    v1 = variant_v1(pal, D)
    v2s = variant_v2(pal, D, normal=False)
    v2n = variant_v2(pal, D, normal=True)
    for key, L, frame, boxes, cap in (
            ("v1_skip", v1, top, (), "V1 skip"),
            ("v1_normal", v1, normal, nlpp_boxes, "V1 normal (collides)"),
            ("v2_skip", v2s, top, (), "V2 skip"),
            ("v2_normal", v2n, normal, nlpp_boxes, "V2 normal")):
        img = compose(frame, L.img)
        if key == "v1_normal":
            img = label(img, "COLLIDES with NLPP")
        A = audit(L, boxes)
        if key.startswith("v1"):
            sw = badge_sweep(lambda pl: variant_v1(pal, D, played=pl), boxes)
        else:
            sw = badge_sweep(lambda pl, nm=key.endswith("normal"): variant_v2(pal, D, normal=nm, played=pl), boxes)
        audits[key] = dict(A, meta=L.meta, badge_sweep=sw)
        save_rgb(img, os.path.join(out, key + "_1x.png"))
        z = zoom(img, y0, TH)
        save_rgb(z, os.path.join(out, key + "_3x.png"))
        shots[key] = (img, z)
    e1 = ho.screens(CAP_NORMAL)[0]
    chk = compose(top, footer_ap(50, 50, pal)[0])
    sep = np.ones(((TH - y0) * 3, 4 * 3, 4))
    sep[..., :3] = 0.16
    save_rgb(np.concatenate([zoom(e1, y0, TH), sep, zoom(chk, y0, TH)], axis=1), os.path.join(out, "footer_check.png"))
    typography_sheet(pal, src, [(v1, audits["v1_skip"]), (v2s, audits["v2_skip"]), (v2n, audits["v2_normal"])],
                     os.path.join(out, "typography.png"))
    rows = [("V1  level | ring 38 | two rows (D15 digits + L14 lettering + T12)",
             [("skip 1x", shots["v1_skip"][0]), ("normal 1x (collides)", shots["v1_normal"][0]),
              ("skip 3x", shots["v1_skip"][1])]),
            ("V1  normal 3x: level, ring and rows overlap NLPP's 行動ポイント", [("normal 3x", shots["v1_normal"][1])]),
            ("V2  one text line + ring 27 centred between the gauges (T12 only)",
             [("skip 1x", shots["v2_skip"][0]), ("normal 1x", shots["v2_normal"][0]), ("skip 3x", shots["v2_skip"][1])]),
            ("V2  normal 3x: the line above 行動ポイント, the ring in its gap, gauges give way (UP mark)",
             [("normal 3x", shots["v2_normal"][1])])]
    contact(rows, os.path.join(out, "contact.png"))
    meas = dict(
        footer=dict(pane="manl_pos_app01_0 -> main_left_underflame", rect=list(map(float, footer_rect())),
                    content_box=list(map(float, bx)), texel_alpha=[170, 221]),
        normal_mode_ap=dict(panes=ap_rects, ink_top=NORMAL_INK_TOP, vs_capture_e1=fcheck,
                            hidden_footer_panes=ap_others),
        room_left_in_normal_mode=dict(
            above_ink_rows=[int(bx.y), NORMAL_INK_TOP - CLEAR - 1],
            gap_columns=[ap_rects["manl_pos_app05_0"]["ink"][2] + CLEAR, ap_rects["manl_pos_btn13_0"]["ink"][0] - CLEAR - 1]),
        palette={k: hexc(v) for k, v in pal.items()}, palette_src=src,
        type_scale=dict(D15="main_left_tex_N 1:1 (ink 15)", L14="stat_tex_* 1:1 (14)",
                        T12="FNTB 5370 12x13 (digits cap 9-10, kanji 11)", UP="stat_icon_up 10x10"),
        data=D)
    json.dump(audits, open(os.path.join(out, "audit.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1,
              default=lambda o: o if not isinstance(o, np.generic) else o.item())
    json.dump(meas, open(os.path.join(out, "measurements.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1,
              default=lambda o: o.item() if isinstance(o, np.generic) else str(o))
    print(json.dumps(dict(footer=meas["footer"], ap=dict((k, v["ink"]) for k, v in ap_rects.items()),
                          vs_e1=fcheck, room=meas["room_left_in_normal_mode"], palette=meas["palette"]),
                     ensure_ascii=False, indent=1, default=str))
    for k, A in audits.items():
        print(k, "min glyph", A["min_glyph_h"], "baselines", sorted(int(b) for b in A["baselines"]), "meta", A["meta"])
        for e in A["elements"]:
            print("   %-14s %-10s ink %s base %s dx %s dy %s %s%s%s" % (
                e["text"], e["kind"], e["ink"], e["baseline"], e["dx"], e["dy"], " ".join(e["overflow"]),
                (" OVERLAP " + ",".join(e["overlaps"])) if e["overlaps"] else "",
                (" NLPP " + ",".join(e["collides_nlpp"])) if e["collides_nlpp"] else ""))
        print("   gaps", A["neighbour_gaps"])
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
