# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The school strip during NLPP's 予定入力."""
import json
import os
import struct
import sys

import cv2
import numpy as np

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
import every_growth as eg
import every_school as es
import school_mock as sm
import hud_options_mock as ho
import hud_strip_mock as hs
import home_page2 as nl

TW, TH = gm.TW, gm.TH
OUT = os.path.join(local_paths.WORK, "plugin", "host_m2g")
STAT_ARC = os.path.join(local_paths.WORK, "nlpp", "img", "d05", "05501_KareshiPower", "KareshiPower.arc")
STAT_LYT = "stat_lyt_left_0.bclyt"
STAT_TEX = "stat_lyt_left_0_tex.bclyt"
CODE_BIN = local_paths.CODE_BIN
CLEAR = 2
STRIP_GAP = 4
GAP = hs.GAP


def groups():
    """{k: [pos pane names]} of NLPP's attribute k (0 運動 .. 3 魅力)."""
    g = {}
    for k in range(4):
        names = ["stat_pos_app%02d_0" % (3 * k + j) for j in range(3)]
        names += ["stat_pos_app%02d_0" % (12 + k), "stat_pos_app%02d_1" % (12 + k)]
        names += ["stat_pos_btn%02d_0" % k, "stat_pos_btn%02d_0" % (4 + k)]
        names += ["stat_pos_btn%02d_0" % (8 + 6 * k + j) for j in range(6)]
        g[k] = names
    return g


def _pane_offsets(b):
    """{pane name: file offset of its translation} of a bclyt (the bytes a layout edit changes)."""
    out = {}
    p = struct.unpack_from("<H", b, 6)[0]
    while p < len(b):
        m = b[p:p + 4]
        sz = struct.unpack_from("<I", b, p + 4)[0]
        if m in (b"pan1", b"pic1", b"txt1", b"wnd1", b"bnd1", b"prt1"):
            out[b[p + 12:p + 28].split(b"\0")[0].decode()] = p + 36
        p += sz
    return out


def stat_pics():
    """every visible picture of the panels, book view: [(pos pane, texture name, Rect)]: the pos pane's translation from the runtime layout, the pictures and their offsets from the _tex layout (the same pos pane names)."""
    files = nl.arc_files(STAT_ARC)
    run = {p["name"]: p for p in nl.parse_bclyt(files[STAT_LYT])}
    tex = nl.parse_bclyt(files[STAT_TEX])
    out = []
    for i, p in enumerate(tex):
        if p["kind"] != "pic1" or not p["tex"] or p["parent"] is None:
            continue
        pos = tex[p["parent"]]["name"]
        if not pos.startswith("stat_pos_") or pos not in run or not p["visible"]:
            continue
        tx, ty = run[pos]["t"]
        lx, ly = p["t"]
        w, h = p["size"]
        out.append((pos, p["tex"][:-len(".bclim")], lay.Rect(120 - ty + lx - w / 2.0, 200 - tx - ly - h / 2.0, w, h)))
    return out


def _tex(name):
    """an NLPP KareshiPower texture, straight RGBA."""
    return nl.tex_img(name, STAT_ARC)


def render_pics(pics, size=(TH, TW)):
    """the pictures drawn into a book-view canvas (straight RGBA): colour and coverage."""
    out = np.zeros(size + (4,), np.float32)
    for _, t, r in pics:
        im = _tex(t)
        w, h = int(round(r.w)), int(round(r.h))
        if im.shape[1] != w or im.shape[0] != h:
            im = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)
        x, y = int(round(r.x)), int(round(r.y))
        a = im[..., 3:4]
        y0, y1, x0, x1 = max(0, y), min(size[0], y + h), max(0, x), min(size[1], x + w)
        if y0 >= y1 or x0 >= x1:
            continue
        s = im[y0 - y:y1 - y, x0 - x:x1 - x]
        sa = a[y0 - y:y1 - y, x0 - x:x1 - x]
        d = out[y0:y1, x0:x1]
        d[..., :3] = s[..., :3] * sa + d[..., :3] * (1 - sa)
        d[..., 3:4] = sa + d[..., 3:4] * (1 - sa)
    return out


def masks(pics):
    """{k: coverage (H, W) of attribute k's pictures}."""
    g = groups()
    return {k: render_pics([p for p in pics if p[0] in names])[..., 3] for k, names in g.items()}


def register(top, pics):
    static = [p for p in pics if any(s in p[0] for s in ("app00", "app01", "app02", "app03", "app04", "app05",
                                                         "app06", "app07", "app08", "app09", "app10", "app11"))]
    r = render_pics(static)
    m = r[..., 3] > 0.95
    cap = top[..., :3].astype(np.float32)
    best = None
    for dy in range(-4, 5):
        for dx in range(-4, 5):
            sh = np.roll(np.roll(r, dy, axis=0), dx, axis=1)
            mm = np.roll(np.roll(m, dy, axis=0), dx, axis=1)
            d = float(np.abs(sh[..., :3] - cap)[mm].mean() * 255)
            if (dx, dy) == (0, 0):
                d0 = d
            if best is None or d < best[0]:
                best = (d, dx, dy)
    return dict(mad_at_layout=round(d0, 1), best_offset=[best[1], best[2]], mad_best=round(best[0], 1),
                opaque_px=int(m.sum())), r


def season_mask(panes):
    """coverage of NLPP's header (topflame) and season badge (ClockInfo manl_lyt_left_0) in the book view: what the first panel must not touch."""
    out = np.zeros((TH, TW), np.float32)
    for name in ("main_left_topflame", "main_left_seazon_autumn"):
        r = panes[name]
        t = nl.tex_img(name, hs.CLOCK_ARC)
        w, h = int(round(r.w)), int(round(r.h))
        a = cv2.resize(t[..., 3], (w, h), interpolation=cv2.INTER_AREA) if t.shape[:2] != (h, w) else t[..., 3]
        x, y = int(round(r.x)), int(round(r.y))
        y0, y1, x0, x1 = max(0, y), min(TH, y + h), max(0, x), min(TW, x + w)
        out[y0:y1, x0:x1] = np.maximum(out[y0:y1, x0:x1], a[y0 - y:y1 - y, x0 - x:x1 - x])
    return out


def _dilate(m, r):
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return cv2.dilate((m > 0.25).astype(np.uint8), k) > 0


def _shift(a, dy):
    """a moved up by dy px (rows from below fill with 0)."""
    if dy == 0:
        return a.copy()
    out = np.zeros_like(a)
    out[:-dy] = a[dy:]
    return out


def max_lift(mask, obstacle, clear, limit=80):
    """the largest upward move (px) of mask that keeps `clear` px from obstacle (both coverage maps; touching = any pixel of mask within `clear` of a covered pixel of obstacle)."""
    ob = _dilate(obstacle, clear)
    m = mask > 0.25
    assert not (m & ob).any() or clear == 0, "already within the clearance"
    best = 0
    for dy in range(1, limit):
        if (_shift(m, dy) & ob).any():
            break
        best = dy
    return best


def plan_moves(pm, badge):
    """the moves (px up) of the four panels: the first as high as CLEAR from the badge / header, each next as high as CLEAR from the moved one above."""
    moves, orig = [], []
    for k in range(4):
        above = badge if k == 0 else _shift(pm[k - 1], moves[k - 1])
        moves.append(max_lift(pm[k], above, CLEAR))
        c = 0
        prev = badge if k == 0 else pm[k - 1]
        while c < 40 and not (_dilate(prev, c + 1) & (pm[k] > 0.25)).any():
            c += 1
        orig.append(c)
    return moves, orig


def bottom_row(m):
    ys = np.where((m > 0.25).any(axis=1))[0]
    return int(ys[-1]) + 1


def recomposite(top, pm, moves):
    """SIMULATION: the frame with the panels' pixels moved up by `moves`, over the frame with all panels removed and inpainted."""
    cap = np.clip(top[..., :3] * 255, 0, 255).astype(np.uint8)
    hole = np.zeros((TH, TW), bool)
    for k in range(4):
        hole |= _dilate(pm[k], 1)
    bg = cv2.inpaint(np.ascontiguousarray(cap[..., ::-1]), hole.astype(np.uint8), 5, cv2.INPAINT_TELEA)[..., ::-1]
    out = bg.astype(np.float32) / 255.0
    capf = top[..., :3].astype(np.float32)
    for k in range(4):
        a = np.clip(cv2.dilate(pm[k], np.ones((3, 3), np.uint8)), 0, 1)
        a = _shift(a, moves[k])[..., None]
        src = _shift(capf, moves[k])
        out = src * a + out * (1 - a)
    res = np.ones((TH, TW, 4))
    res[..., :3] = out
    return res


def code_evidence():
    """what code.bin knows of the layout: the strings, the record table entry that loads it and the sites that request record 5501 (0x157d)."""
    try:
        code = open(CODE_BIN, "rb").read()
    except OSError:
        return {"code_bin": "not found: " + CODE_BIN}
    B = 0x100000

    def find_all(s):
        out, i = [], code.find(s)
        while i >= 0:
            out.append(i)
            i = code.find(s, i + 1)
        return out

    def words(v):
        return [hex(o + B) for o in find_all(struct.pack("<I", v)) if o % 4 == 0]

    ev = {}
    for s in (b"stat_lyt_left_0.bclyt", b"stat_pi_app12_00", b"stat_pi_app13_00", b"stat_pos_", b"stat_pts_",
              b"KareshiPower"):
        hits = [o for o in find_all(s)]
        ev[s.decode()] = [dict(at=hex(o + B), xrefs=words(o + B)) for o in hits if code[o - 1:o] == b"\0"]
    lit = []
    for o in range(0, min(len(code), 0x690000), 4):
        if struct.unpack_from("<I", code, o)[0] == 0x157d:
            lit.append(hex(o + B))
    ev["literal_0x157d (record 5501) at"] = lit
    return ev


def layout_users():
    """every NLPP arc whose layouts or dmst name a stat_ pane or this layout (should be only KareshiPower itself)."""
    users = []
    idx = os.path.join(local_paths.WORK, "nlpp", "img", "index.tsv")
    for line in open(idx, encoding="utf-8").read().splitlines()[1:]:
        f = line.split("\t")
        if len(f) < 8 or f[5] not in ("darc", "dmst"):
            continue
        path = os.path.join(local_paths.WORK, "nlpp", "img", f[7])
        try:
            b = open(path, "rb").read()
        except OSError:
            continue
        if b"stat_lyt_left_0" in b or b"stat_pos_app00" in b:
            users.append(f[7].replace("\\", "/"))
    return users


def edit_table(moves):
    """the layout edit: for each moved pos pane its runtime translation, the new one (tx + move: book y = 200 - tx) and the file offset of the float."""
    files = nl.arc_files(STAT_ARC)
    b = files[STAT_LYT]
    offs = _pane_offsets(b)
    run = {p["name"]: p for p in nl.parse_bclyt(b)}
    rows = []
    for k, names in groups().items():
        for n in names:
            if n not in run:
                continue
            tx, ty = run[n]["t"]
            rows.append(dict(pane=n, attr=k, tx=tx, ty=ty, new_tx=tx + moves[k], file_offset=hex(offs[n])))
    return rows


INCREASE_TINT = (0.0, 1.0, 0.0)
ADD_UNITS = (35.0, 42.0)


def gauge(w, h, value, goal, pred=0):
    """EVERY's mission progress gauge, with, when the selected command trains this target (pred > 0), the gain segment as EVERY's gauges draw a prediction."""
    k = h / hs.GAUGE_UNITS[1]
    bg, r = gm.prefab("sharedassets65.assets", path=hs.NODE, scale=k, pad=0, exact=True,
                      size=(w / k, hs.GAUGE_UNITS[1]), active={"Mask": False, "ProgressText": False, "ClearedText": False},
                      rects=["ProgressBarBg"])
    out = bg
    root = r["ProgressBarBg"]
    full_w = int(round(root.w - 2 * 6 * k))
    bar_h = int(round(21 * k))
    bar = gm.gc.scaled("gauge_quest_bar_l", full_w, bar_h)
    x0, y0 = root.x + 6 * k, root.y + (root.h - bar_h) / 2.0
    if pred > 0:
        inc = bar.copy()
        inc[..., :3] *= np.array(INCREASE_TINT)
        gm.over(out, inc[:, :int(round(full_w * min(1.0, (value + pred) / float(goal))))], x0, y0)
    gm.over(out, bar[:, :int(round(full_w * min(1.0, value / float(goal))))], x0, y0)
    px = max(8, int(26 * k))
    ow = 0.6 * 0.629 * 6.0 * px / 40.0
    t = gm.gc.fit_text("%d/%d" % (value, goal), px, gm.WHITE, False, outline=(0.04, 0.29, 0.34, 1.0, ow),
                       max_w=full_w - 2)
    t = t[0] if isinstance(t, tuple) else t
    lay.place(out, t, root)
    return out


def add_value(n, h):
    """ParamBase's AddValueIndicator at h px high: text_add_plus then the digits text_add_N, each digit cell 35 x 42 units."""
    w = int(round(ADD_UNITS[0] * h / ADD_UNITS[1]))
    cells = [gm.gc.scaled("text_add_plus", w, int(round(h * 40 / 42.0)))]
    cells += [gm.gc.scaled("text_add_%d" % int(c), w, h) for c in str(n)]
    out = np.zeros((h, w * len(cells), 4))
    for i, c in enumerate(cells):
        gm.over(out, c, i * w, (h - c.shape[0]) / 2.0)
    return out


def ring(h):
    """RestTurnIndicator at h px."""
    return hs.ring(h)


def ring_legibility(h):
    """px of the ring's digits and of its rank badge at h px high (RestTurnIndicator 161 units: SpriteValueIndicator 52 units high, MovingRank 35 units)."""
    d, b = 52 * h / 161.0, 35 * h / 161.0
    return dict(ring_px=h, digits_px=round(d, 1), rank_badge_px=round(b, 1), legible=bool(d >= 8 and b >= 8))


def targets(pred_on):
    m = eg.cards()
    mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 0]
    deck = sorted(mine, key=lambda i: -es.card_attr_pct(m[i], 1))[:5]
    v = sm.view_ours(m, deck)
    out = []
    for a in sm.MOCK["targets"]:
        value, goal, pred = v["params"][a]
        out.append((a, value, goal, pred if pred_on else 0))
    return out, v


FOOTER_CLEAR = 2


def footer_ink_top():
    ref = _tex("main_status")
    f = int(round(hs.hud_panes()["main_left_underflame"].y))
    dark = (ref[..., :3].max(axis=2) < 140 / 255.0) & (ref[..., 3] > 0.5)
    rows = np.where(dark[f:].any(axis=1))[0]
    return f + int(rows[0])


def _rows(r, n, gap):
    h = (r.h - gap * (n - 1)) / float(n)
    return [lay.Rect(r.x, r.y + i * (h + gap), r.w, h) for i in range(n)]


def target_row(out, variant, r, attr, value, goal, pred, slot_w):
    """one target in r: EVERY's challenge disc, the gauge, and the AddValueIndicator slot (the +n of the prediction, empty without one: EVERY's box keeps its AddValuePane area too)."""
    d = int(r.h)
    disc = hs.disc(attr, d)
    hs.rec(variant, "disc %d" % attr, lay.Rect(r.x, r.y, d, d), "EVERY icon_school_challenge_zokusei")
    gm.over(out, disc, r.x, r.y)
    gw = int(r.w - d - GAP - GAP - slot_w)
    g = gauge(gw, int(r.h), value, goal, pred)
    gr = hs.rec(variant, "gauge %d" % attr, lay.Rect(r.x + d + GAP, r.y, gw, r.h), "EVERY MissionNode gauge")
    lay.place(out, g, gr, box=lay.opaque(g))
    sr = hs.rec(variant, "+n slot %d" % attr, lay.Rect(gr.x1 + GAP, r.y, slot_w, r.h), "EVERY AddValueIndicator")
    if pred > 0:
        a = add_value(pred, int(r.h) - 4)
        lay.place(out, a, sr, halign=2, box=lay.opaque(a))


def slot_width(h):
    """the +n slot: AddValueIndicator with the + and three digits (its 140-unit rect holds + and three cells), the digits 4 px below the row's height."""
    return int(round(4 * ADD_UNITS[0] * (h - 4) / ADD_UNITS[1]))


def variant_v1(base, band, pred_on):
    out = base.copy()
    v = "V1" + ("+pred" if pred_on else "")
    hs.rec(v, "band (measured)", band, "panels' new bottom + STRIP_GAP .. footer ink - FOOTER_CLEAR")
    plate = gm.gc.nine_px("school_name&day_bg", TW - 4, int(band.h), scale=band.h / 40.0)
    pr = hs.rec(v, "plate", lay.Rect(2, band.y, TW - 4, band.h), "EVERY school_name&day_bg")
    gm.over(out, plate, pr.x, pr.y)
    inner = pr.inset(2, 1)
    rg = ring(int(inner.h))
    rr = hs.rec(v, "RestTurnIndicator", lay.Rect(inner.x, inner.y, rg.shape[1], rg.shape[0]), "EVERY level4")
    gm.over(out, rg, rr.x, rr.y)
    lb = hs.level_badge(14)
    col = hs.rec(v, "level badge (column)", lay.Rect(rr.x1 + 2 * GAP, inner.y, lay.opaque(lb)[2], inner.h),
                 "EVERY TypeBg")
    lay.place(out, lb, col, box=lay.opaque(lb))
    rows_r = lay.Rect(col.x1 + 2 * GAP, inner.y + 1, inner.x1 - col.x1 - 2 * GAP, inner.h - 2)
    tg, _ = targets(pred_on)
    for r, (a, val, goal, pred) in zip(_rows(rows_r, 2, 2), tg):
        target_row(out, v, r, a, val, goal, pred, slot_width(r.h))
    return out


def nlpp_panel(h):
    """NLPP's own panel frame (KareshiPower stat_obj_wakuubase, 218 x 64, the four panels' art) at h px high: its tab and top rim (rows 0-13) and bottom rim (rows 60-63) at 1:1, the dark field (rows 28-59, uniform) cut to the rest."""
    t = _tex("stat_obj_wakuubase").astype(np.float64)
    t[..., :3] *= t[..., 3:4]
    top, field, bottom = t[:14], t[28:60], t[60:]
    fh = h - top.shape[0] - bottom.shape[0]
    mid = np.repeat(field[:1], fh, axis=0) if fh > field.shape[0] else field[:fh]
    return np.concatenate([top, mid, bottom], axis=0)


def variant_v2(base, band, pred_on):
    out = base.copy()
    v = "V2" + ("+pred" if pred_on else "")
    hs.rec(v, "band (measured)", band, "panels' new bottom + STRIP_GAP .. footer ink - FOOTER_CLEAR")
    p = nlpp_panel(int(band.h))
    px = 120 - p.shape[1] / 2.0
    pr = hs.rec(v, "NLPP panel frame (1:1, field cut)", lay.Rect(px, band.y, p.shape[1], p.shape[0]),
                "KareshiPower stat_obj_wakuubase")
    gm.over(out, p, pr.x, pr.y)
    rgb = p[..., :3] / np.maximum(p[..., 3:4], 1e-6)
    dark = (rgb.max(axis=2) < 0.4) & (p[..., 3] > 0.9)
    rows = np.where(dark.mean(axis=1) > 0.5)[0]
    cols = np.where(dark[rows[len(rows) // 2]])[0]
    field = hs.rec(v, "dark field (measured)", lay.Rect(pr.x + cols[0], pr.y + rows[0], cols[-1] + 1 - cols[0],
                                                       rows[-1] + 1 - rows[0]), "the cut frame")
    rg = ring(int(band.h))
    rr = hs.rec(v, "RestTurnIndicator (NLPP's disc place)", lay.Rect(30 - rg.shape[1] / 2.0, band.y, rg.shape[1],
                                                                     rg.shape[0]), "EVERY level4, x from layout")
    tab = hs.rec(v, "tab (frame rows 0-9 right of the ring)", lay.Rect(rr.x1 + GAP, pr.y, pr.x + 66 - rr.x1 - GAP,
                                                                        field.y - pr.y - 1), "frame texture")
    lb = hs.level_badge(12)
    lr = hs.rec(v, "level badge (NLPP's label place on the tab)", tab, "EVERY TypeBg")
    lay.place(out, lb, lr, box=lay.opaque(lb))
    gm.over(out, rg, rr.x, rr.y)
    inner = lay.Rect(rr.x1 + GAP, field.y + 2, field.x1 - rr.x1 - 2 * GAP, field.h - 4)
    tg, _ = targets(pred_on)
    half = (inner.w - 2 * GAP) / 2.0
    for i, (a, val, goal, pred) in enumerate(tg):
        r = lay.Rect(inner.x + i * (half + 2 * GAP), inner.y, half, inner.h)
        target_row(out, v, r, a, val, goal, 0, 0)
        if pred > 0:
            d = int(r.h)
            gw = int(r.w - d - 2 * GAP)
            g = gauge(gw, d, val, goal, pred)
            lay.place(out, g, lay.Rect(r.x + d + GAP, r.y, gw, r.h), box=lay.opaque(g))
            ad = add_value(pred, 10)
            ar = hs.rec(v, "+n %d (above its gauge)" % a, lay.Rect(r.x1 - ad.shape[1], pr.y, ad.shape[1], 10),
                        "EVERY AddValueIndicator")
            gm.over(out, ad, ar.x, ar.y)
    return out


_OFF = {"CurrentValueLargeIndicator": False, "MaxValuePane": False, "PredictionPane": False, "AddValueIndicator": False,
        "CurrentValueIndicator": False, "NormaValueText": False, "PatternImage": False}


def _layer(scale, ss, attr, on):
    d = sm.param_defines()[attr]
    act = dict(_OFF, Background=on == "bg", IconImage=on == "icon", NormaPane=on == "bar", GrayOutImage=on == "cover")
    kw = dict(path=sm.PARAM_ROOT, scale=scale, pad=sm.PARAM_PAD, exact=True, colors={"NormaBg": d["color"]},
              sprites={"IconImage": d["icon"]}, active=act)
    if ss == 1:
        return gm.prefab(sm.PARAM_FILE, **kw)
    return sm.supersampled(sm.PARAM_FILE, sm.PARAM_UNITS, ss=ss, **kw)


def _runs(col, thr):
    ys = np.where(col > thr)[0]
    if not len(ys):
        return []
    cuts = np.where(np.diff(ys) > 1)[0]
    starts = np.concatenate([[ys[0]], ys[cuts + 1]])
    ends = np.concatenate([ys[cuts], [ys[-1]]])
    return [(int(a), int(b)) for a, b in zip(starts, ends)]


def param_audit(scale):
    res = {}
    for ss in (1, sm.PARAM_SS):
        bg, icon = _layer(scale, ss, 1, "bg"), _layer(scale, ss, 1, "icon")
        a = bg[..., 3] > 0.5
        x0 = int(np.where(a.any(axis=0))[0][0])
        hgt = np.where(a.any(axis=1))[0]
        diam = hgt[-1] + 1 - hgt[0]
        cols = a[:, x0:x0 + int(diam // 2)]
        ys = np.where(cols.any(axis=1))[0]
        dcx, dcy = x0 + (ys[-1] + 1 - ys[0]) / 2.0, (ys[0] + ys[-1] + 1) / 2.0
        b = icon[..., 3] > 0.5
        iy, ix = np.where(b.any(axis=1))[0], np.where(b.any(axis=0))[0]
        icx, icy = (ix[0] + ix[-1] + 1) / 2.0, (iy[0] + iy[-1] + 1) / 2.0
        r = dict(icon_minus_disc_px=[round(icx - dcx, 2), round(icy - dcy, 2)], disc_diameter_px=int(ys[-1] + 1 - ys[0]))
        x = int(round(sm.PARAM_PAD + 150 * scale))
        bgc, bar, cov = bg[:, x, 3], _layer(scale, ss, 3, "bar")[:, x, 3], _layer(scale, ss, 3, "cover")[:, x, 3]
        pill = _runs(bgc, 0.5)[0]
        barr = _runs(bar, 0.5)[0]
        cr = _runs(cov, 0.25)
        cpill, cbar = cr[0], cr[-1]
        uncovered = int(((bgc > 0.5) & (cov < 0.25)).sum() + ((bar > 0.5) & (cov < 0.25)).sum())
        r.update(active=dict(pill_last=pill[1], bar_first=barr[0], gap_px=barr[0] - pill[1] - 1),
                 gray=dict(pill_last=cpill[1], bar_first=cbar[0], gap_px=cbar[0] - cpill[1] - 1,
                           bar_last=cbar[1], box_bar_last=barr[1], uncovered_rows=uncovered),
                 column_px=x)
        res["before (ss 1)" if ss == 1 else "after (ss %d)" % ss] = r
    return res


def param_zoom(m, deck, out):
    """before | after of the HUD's four boxes (the top screen's rows 60-150) at 4x."""
    def boxes(ss):
        t = sm.top_turn(m, deck, param_ss=ss)
        return t[60:150]
    b, a = boxes(1), boxes(sm.PARAM_SS)
    sep = np.ones((b.shape[0], 4, 4))
    sep[..., :3] = 0.16
    z = np.concatenate([b, sep, a], axis=1)
    z = np.repeat(np.repeat(z, 4, axis=0), 4, axis=1)
    gm.save(z, os.path.join(out, "param_before_after_4x.png"))
    defs = sm.param_defines()
    row = []
    for ss in (1, sm.PARAM_SS):
        for attr, v in ((1, (1480, 2417, 0)), (3, (None, None, 0))):
            p = sm.param(attr, defs[attr], sm.S, *v, ss=ss)
            bgp = np.ones_like(p)
            bgp[..., :3] = 0.85
            gm.gc.over(bgp, p, 0, 0)
            row.append(bgp)
            row.append(np.ones((p.shape[0], 3, 4)) * np.array([0.16, 0.16, 0.16, 1.0]))
    z = np.concatenate(row[:-1], axis=1)
    gm.save(np.repeat(np.repeat(z, 8, axis=0), 8, axis=1), os.path.join(out, "param_boxes_before_after_8x.png"))


def v3_fit(top, pm, badge):
    """the largest ring that fits the free area under NLPP's header without an edit: the rows between the header / season badge and the first panel (masks, CLEAR px from both), right of the badge: the largest free square there."""
    occ = _dilate(badge, CLEAR) | _dilate(pm[0], CLEAR)
    free = ~occ
    free[:40] = False
    H, W = free.shape
    dp = np.zeros((H + 1, W + 1), np.int32)
    best = (0, 0, 0)
    for y in range(40, 140):
        for x in range(W):
            if free[y, x]:
                dp[y + 1, x + 1] = 1 + min(dp[y, x + 1], dp[y + 1, x], dp[y, x])
                if dp[y + 1, x + 1] > best[0]:
                    best = (int(dp[y + 1, x + 1]), x, y)
    s, x1, y1 = best
    r = lay.Rect(x1 - s + 1, y1 - s + 1, s, s)
    out = top.copy()
    rg = ring(s)
    gm.over(out, rg, r.x, r.y)
    return r, ring_legibility(s), out


def zoom2(img, y0, y1):
    return np.repeat(np.repeat(img[max(0, y0):min(TH, y1)], 2, axis=0), 2, axis=1)


def label(img, text):
    """the SIMULATION label on a frame (top-right of the room area)."""
    out = img.copy()
    t = gm.text(text, 8, gm.WHITE, True)
    bgp = np.zeros((t.shape[0] + 2, t.shape[1] + 4, 4))
    bgp[..., 3] = 0.7
    gm.over(bgp, t, 2, 1)
    gm.over(out, bgp, TW - bgp.shape[1] - 1, 41)
    return out


def main(argv):
    global CLEAR
    cap = argv[argv.index("--cap") + 1] if "--cap" in argv else ho.CAP
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    top, bot = ho.screens(os.path.join(cap, "sat1_win.png"))
    pics = stat_pics()
    reg, rendered = register(top, pics)
    pm = masks(pics)
    panes = hs.hud_panes()
    badge = season_mask(panes)
    clear_table = []
    for c in (1, 2, 3, 4):
        CLEAR = c
        mv, orig = plan_moves(pm, badge)
        clear_table.append(dict(clear_px=c, moves_px=mv, last_panel_bottom=bottom_row(_shift(pm[3], mv[3]))))
    CLEAR = 2
    moves, orig = plan_moves(pm, badge)
    fi = footer_ink_top()
    y0 = bottom_row(_shift(pm[3], moves[3])) + STRIP_GAP
    band = lay.Rect(0, y0, TW, fi - FOOTER_CLEAR - y0)
    print("moves", moves, "original clearances", orig, "footer ink", fi, "band", band)
    sim = recomposite(top, pm, moves)
    ov = top.copy()
    a = rendered[..., 3:4] * 0.6
    ov[..., :3] = rendered[..., :3] * a + top[..., :3] * (1 - a)
    sep = np.ones((TH, 4, 4))
    sep[..., :3] = 0.16
    gm.save(np.concatenate([top, sep, label(ov, "NLPP layout over capture"), sep, label(sim, "SIMULATION")], axis=1),
            os.path.join(out, "layout_check.png"))
    shots = []
    for name, fn, cap_t in (("v1_every_strip", variant_v1, "V1 EVERY strip"), ("v2_nlpp_panel", variant_v2, "V2 NLPP panel")):
        for pred_on in (False, True):
            img = label(fn(sim, band, pred_on), "SIMULATION")
            nm = name + ("_pred" if pred_on else "")
            gm.save(gm.pair(img, bot), os.path.join(out, nm + ".png"))
            gm.save(zoom2(img, int(band.y) - 30, TH), os.path.join(out, nm + "_zoom2.png"))
            shots.append((cap_t + (" 予想" if pred_on else ""), img))
    r3, leg3, img3 = v3_fit(top, pm, badge)
    gm.save(zoom2(img3, 0, 140), os.path.join(out, "v3_ring_fit_zoom2.png"))
    shots.append(("V3 ring fit (%d px)" % r3.w, img3))
    gm.contact(shots, os.path.join(out, "contact.png"))
    m = eg.cards()
    mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 0]
    deck = sorted(mine, key=lambda i: -es.card_attr_pct(m[i], 1))[:5]
    param_zoom(m, deck, out)
    gm.save(sm.top_turn(m, deck), os.path.join(out, "hud_ours.png"))
    audit = {"hud_scale_%.2f" % sm.S: param_audit(sm.S), "capture_scale_0.64": param_audit(0.64)}
    cmp_, _ = hs.compare_capture(out)
    feas = dict(
        layout=dict(arc="work/nlpp/img/d05/05501_KareshiPower/KareshiPower.arc (img.bin record 5501)",
                    runtime_layout=STAT_LYT, pictures_from=STAT_TEX, dmst="MenuKareshiPower.dmst (pos -> pts parts)",
                    panes_per_attribute={str(k): v for k, v in groups().items()},
                    mapping="book view x = 120 - ty + lx, y = 200 - tx - ly (pos panes rotated -90)",
                    registration_on_capture=reg,
                    not_these=["ScdKareshi.arc Lyt_Scd_Kareshi_Status (Scd_Kareshi_StatusWin: another screen's art)",
                               "ScdStatus.arc Lyt_Scd_Status (blue / green title tags: another screen)"]),
        code=code_evidence(), arcs_naming_the_layout=layout_users(),
        animations="KareshiPower's bclan animate stat_anm_* / stat_pi_* (children: colour, visibility, SRT), never "
                   "the stat_pos_* panes a move edits",
        moves=dict(clear_px=CLEAR, moves_px_up=moves, original_clearance_px=orig, by_clearance=clear_table,
                   first_panel_limit="the season badge (ClockInfo main_left_seazon_autumn) at x 22-26, y 58"),
        band=dict(y=int(band.y), h=int(band.h), footer_ink_top_normal_mode=fi,
                  footer_ink_from="KareshiPower main_status (NLPP's normal-mode reference: 行動ポイント at 371+)",
                  ring=ring_legibility(int(band.h) - 2)),
        v3=dict(free_square=list(map(int, r3)), ring=leg3),
        edit=edit_table(moves), param_audit=audit,
        hud_vs_capture=dict(scale=cmp_["scale_px_per_unit"], mad=cmp_["mad_opaque"], within_16=cmp_["within_16"],
                            elements=[(e["name"], e["residual_dx"], e["residual_dy"], e["mad_aligned"])
                                      for e in cmp_["elements"]]))
    json.dump(feas, open(os.path.join(out, "feasibility.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(hs.PLACED, open(os.path.join(out, "placements.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(dict(reg=reg, band=feas["band"], v3=feas["v3"], code=feas["code"], users=feas["arcs_naming_the_layout"],
                          audit=audit, hud=feas["hud_vs_capture"]), ensure_ascii=False, indent=1))
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
