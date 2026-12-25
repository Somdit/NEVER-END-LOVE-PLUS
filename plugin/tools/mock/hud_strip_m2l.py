# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The school strip during NLPP's 予定入力."""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hud_strip_m2h as h
import hud_strip_m2j as j
import hud_strip_m2k as k8
import school_mock as sm

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
TW, TH = h.TW, h.TH
OUT = os.path.join(local_paths.WORK, "plugin", "host_m2l")
EMU = os.path.join(local_paths.WORK, "plugin", "host_emu")
CAP_IDLE = os.path.join(EMU, "10_idle_slot_running_native.png")
CAP_PREV = os.path.join(EMU, "11_cheaper_change_slot_running_native.png")

RING = 34
LAB_H, GAUGE_H, ROW_GAP = k8.LAB_H, k8.GAUGE_H, k8.ROW_GAP
G_RING, G_BAR, G_GROUP, MARGIN = k8.G_RING, k8.G_BAR, k8.G_GROUP, k8.MARGIN
AP_LABEL = k8.AP_LABEL
ATTR_T12 = {1: "運動", 2: "知識", 3: "感性", 4: "魅力"}

EVERY_TIMING = dict(trailWait=1.75, noCardTrailWait=0.35, showAddValueWait=0.35, changeAddValueDuration=0.35,
                    showParamValueWait=0.25, changeParamValueDuration=0.35, maxValueFadeOutDuration=0.35)
LEAD = EVERY_TIMING["showAddValueWait"]
COUNT = EVERY_TIMING["changeParamValueDuration"]
PAUSE = EVERY_TIMING["showParamValueWait"]
FPS = 60.0

STATES = [("idle", dict(ap=(42, 50), after=None), "plan unchanged: 42/50"),
          ("dearer", dict(ap=(42, 50), after=40), "a dearer slot: 40◀42/50"),
          ("cheaper", dict(ap=(42, 50), after=44), "a cheaper slot: 44◀42/50"),
          ("first", dict(ap=(50, 50), after=42), "the day's first 予定入力: 42◀50/50"),
          ("widest", dict(ap=(99, 99), after=59, budget=28, played=0), "two-digit after, 99/99, 28 turns")]
ARRS = [("i", "ring | 行動 block | lettering + bar, stacked"),
        ("ii", "ring | 行動 block | T12 word + bar, stacked")]


def panes():
    pos, scale = j.pane_pos()
    return pos, scale


def digit_offsets():
    """the digit part manl_pts_btn02_0.bclyt: one picture per digit, each its texture's size."""
    if not hasattr(digit_offsets, "v"):
        lay = h.nl.parse_bclyt(h.nl.arc_files(h.CLOCK_ARC)["manl_pts_btn02_0.bclyt"])
        v = {}
        for q in lay:
            if q["kind"] == "pic1" and q["tex"]:
                assert abs(q["t"][1]) < 1e-3
                v[q["tex"][:-len(".bclim")]] = q["t"][0]
        digit_offsets.v = v
    return digit_offsets.v


def part(pos, scale, pane, tex, rgb=None):
    cx, cy = pos[pane]
    s = scale[pane]
    t = h.ntex(tex, h.CLOCK_ARC)
    img = h.tint(t, rgb) if rgb else h.premul(t)
    if s != 1.0:
        img = cv2.resize(img, (int(round(t.shape[1] * s)), int(round(t.shape[0] * s))), interpolation=cv2.INTER_AREA)
    off = digit_offsets().get(tex, 0.0) * s
    return img, int(round(cx + off - img.shape[1] / 2.0)), int(round(cy - img.shape[0] / 2.0))


def nlpp_line(pal, cur, mx, after):
    """NLPP's footer line in NLPP's own coordinates: [(name, img, x, y)]."""
    pos, scale = panes()
    out = []
    if after is not None:
        if after < 0:
            out.append(("sign",) + part(pos, scale, "manl_pos_btn20_0", "main_left_tex_mainasu", pal["ap"]))
        s = "%d" % abs(after)
        for pane, c in zip(("manl_pos_btn21_0", "manl_pos_btn12_0"), s):
            out.append(("after",) + part(pos, scale, pane, "main_left_tex_" + c, pal["ap"]))
        out.append(("◀",) + part(pos, scale, "manl_pos_app13_0", "main_left_sannkaku"))
    s = "%d" % cur
    if len(s) == 2:
        out.append(("current",) + part(pos, scale, "manl_pos_btn13_0", "main_left_tex_" + s[0], pal["ap"]))
    out.append(("current",) + part(pos, scale, "manl_pos_btn14_0", "main_left_tex_" + s[-1], pal["ap"]))
    out.append(("max",) + part(pos, scale, "manl_pos_app07_0", "main_left_surasyu"))
    s = "%02d" % mx
    out.append(("max",) + part(pos, scale, "manl_pos_btn15_0", "main_left_tex_" + s[0]))
    out.append(("max",) + part(pos, scale, "manl_pos_btn16_0", "main_left_tex_" + s[1]))
    return out


def ink_of(items):
    boxes = []
    for _n, img, x, y in items:
        b = h.ink_box(img)
        if b:
            boxes.append([x + b[0], y + b[1], x + b[2], y + b[3]])
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def line_room(pal):
    """the line's reserved room in NLPP's coordinates: left = the sign pane's ink (NLPP's widest line starts there), right = the widest max ones digit."""
    pos, scale = panes()
    sign = ink_of([("s",) + part(pos, scale, "manl_pos_btn20_0", "main_left_tex_mainasu", pal["ap"])])
    right = max(ink_of([("m",) + part(pos, scale, "manl_pos_btn16_0", "main_left_tex_%d" % d)])[2] for d in range(10))
    base = max(ink_of([("c",) + part(pos, scale, "manl_pos_btn14_0", "main_left_tex_%d" % d, pal["ap"])])[3] for d in range(10)) - 1
    tens_left = min(ink_of([("a",) + part(pos, scale, "manl_pos_btn21_0", "main_left_tex_%d" % d, pal["ap"])])[0]
                    for d in range(10))
    return dict(left=sign[0], right=right, digit_base=base, sign_ink=sign, after_tens_left=tens_left)


def line_check(pal):
    c10 = np.asarray(Image.open(CAP_IDLE).convert("RGB")).astype(int)[:, :TW]
    c11 = np.asarray(Image.open(CAP_PREV).convert("RGB")).astype(int)[:, :TW]
    Y0, Y1 = 365, 396

    def runs(mask):
        cols = np.where(mask.any(axis=0))[0]
        out = []
        for g in np.split(cols, np.where(np.diff(cols) > 1)[0] + 1):
            if len(g) and g[0] >= 95:
                rr = np.where(mask[:, g[0]:g[-1] + 1].any(axis=1))[0] + Y0
                out.append([int(g[0]), int(g[-1]), int(rr[0]), int(rr[-1])])
        return out

    def blue(c):
        b = c[Y0:Y1]
        return (b[..., 2] > 150) & (b[..., 2] - b[..., 0] > 60) & (b[..., 1] < 210)
    diff = (np.abs(c11 - c10).max(axis=2) > 60)[Y0:Y1]
    res = {}
    for key, cap, after in (("10_idle_41of50", c10, None), ("11_preview_43of41", c11, 43)):
        L = np.zeros((TH, TW, 4))
        for _n, img, x, y in nlpp_line(pal, 41, 50, after):
            h.put(L, img, x, y)
        ours = L[Y0:Y1]
        ob = (ours[..., 3] > 0.5) & (ours[..., 2] / np.maximum(ours[..., 3], 1e-6) > 0.6) & (
            ours[..., 2] / np.maximum(ours[..., 3], 1e-6) - ours[..., 0] / np.maximum(ours[..., 3], 1e-6) > 0.2)
        res[key] = dict(capture_blue=runs(blue(cap)), ours_blue=runs(ob))
    res["preview_diff_capture"] = runs(diff)
    L = np.zeros((TH, TW, 4))
    for n, img, x, y in nlpp_line(pal, 41, 50, 43):
        if n == "◀":
            b = h.ink_box(img)
            res["ours_triangle_ink"] = [x + b[0], x + b[2] - 1, y + b[1], y + b[3] - 1]
    return res


def base_frame(pal):
    cap = k8.load_rgb(CAP_IDLE)[:, :TW].copy()
    pos, scale = panes()
    lay = np.zeros((TH, TW, 4))
    h.put(lay, *part(pos, scale, "manl_pos_app05_0", "main_left_tex_koudoupoint"))
    for _n, img, x, y in nlpp_line(pal, 41, 50, None):
        h.put(lay, img, x, y)
    m = lay[..., 3] > 0.02
    m = cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    fit = banner_model(cap[..., :3], m)
    model = fit.pop("model")
    out = cap.copy()
    out[m, :3] = model[m]
    return cap, out, m, fit


def banner_model(cap, mask):
    U0 = h.ntex("main_left_underflame", h.CLOCK_ARC)

    def rows_at(t, y0):
        out = np.zeros((TH, TW, 4))
        out[y0:y0 + t.shape[0]] = t[:TH - y0]
        return out

    def layers(mode, uy, k, py, o):
        t = U0 if mode == "1:1" else cv2.resize(U0, (TW, 44), interpolation=cv2.INTER_LINEAR)
        U = rows_at(t, uy)
        P = rows_at(h.ntex("main_left_anime_plus%02d" % k, h.CLOCK_ARC), py)
        ap, au = P[..., 3:4] * o, U[..., 3:4]
        return P[..., :3] * ap, ap, U[..., :3] * au, au

    def photo_of(Pp, ap, Up, au):
        return ((cap - Pp) / np.maximum(1 - ap, 1e-3) - Up) / np.maximum(1 - au, 1e-3)
    band = slice(361, 399)
    tried = []
    for mode in ("1:1", "stretch 44/40"):
        for uy in (359, 360):
            for kk in range(4):
                for py in (359, 360, 361):
                    for o in (0.6, 0.7, 0.8, 0.9, 1.0):
                        Pp, ap, Up, au = layers(mode, uy, kk, py, o)
                        ok = ((((1 - ap) * (1 - au))[..., 0] > 0.08) & ~mask)[band]
                        ph = photo_of(Pp, ap, Up, au)[band]
                        e = float(np.abs(ph - cv2.GaussianBlur(ph, (0, 0), 1.5))[ok].mean())
                        tried.append((e, mode, uy, kk, py, o))
    tried.sort()
    e, mode, uy, kk, py, o = tried[0]
    Pp, ap, Up, au = layers(mode, uy, kk, py, o)
    ph = photo_of(Pp, ap, Up, au)
    bad = mask | (((1 - ap) * (1 - au))[..., 0] < 0.08)
    ph8 = np.round(np.clip(ph, 0, 1) * 255).astype(np.uint8)
    fill = cv2.inpaint(ph8, bad.astype(np.uint8), 4, cv2.INPAINT_TELEA).astype(np.float64) / 255
    model = Pp + (1 - ap) * (Up + (1 - au) * fill)
    clean = ~mask
    clean[:361] = False
    clean[399:] = False
    return dict(model=model, underflame=mode, underflame_row=uy, pattern="main_left_anime_plus%02d" % kk,
                pattern_row=py, pattern_opacity=o, hf_energy=round(e, 4),
                model_vs_capture_mean_abs=round(float(np.abs(model - cap)[clean].mean()), 4), masked_px=int(mask.sum()))


def vertical(bx):
    c2 = 2 * bx.y + bx.h
    pair = 2 * GAUGE_H + ROW_GAP + (LAB_H - GAUGE_H)
    assert (c2 - pair) % 2 == 0
    bars_top = (c2 - pair) // 2
    plates = [bars_top - (LAB_H - GAUGE_H) // 2 + i * (LAB_H + ROW_GAP) for i in range(2)]
    nm = k8.nlpp_measures()
    g0, g1 = nm["glyph_rows"]
    return c2, plates, plates[0] + g0, plates[1] + g1, nm


def strip(arr, pal, D, room, ap, after=None, played=None, preds=True):
    L = h.Layer("strip round 9 (%s)" % arr)
    bx = k8.banner()
    c2, plates, glyph_top, glyph_bottom, nm = vertical(bx)
    rg, rmeta, badge = h.ring(RING, 2, 1, pal, k8.ring_digits(pal), h.BADGE, played)
    x0 = bx.x + MARGIN
    ry = (c2 - RING) // 2
    assert (c2 - RING) % 2 == 0, "the ring centres exactly"
    ringe = h.place_ring(L, rg, rmeta, x0, ry, RING)
    ax = x0 + RING + G_RING
    dx = ax - room["left"]
    dy = glyph_bottom - room["digit_base"]
    block_w = room["right"] - room["left"]
    lab, _ = h.F12.run(AP_LABEL, pal["ink"])
    lb = h.ink_box(lab)
    e = L.add(lab, ax - lb[0], glyph_top - lb[1], AP_LABEL, "text", [ax, glyph_top, block_w, 12], [0, 0],
              glyph_top - lb[1] + h.F12.baseline, "FNTB 12x13", "OURS compact label of NLPP's 行動ポイント")
    e["glyph_h"] = lb[3] - lb[1]
    groups = {}
    for n, img, x, y in nlpp_line(pal, ap[0], ap[1], after):
        groups.setdefault(n, []).append((img, x + dx, y + dy))
    names = {"sign": "sign -", "after": "after %s" % (after if after is None else abs(after)), "◀": "preview ◀",
             "current": "AP %d" % ap[0], "max": "/%d" % ap[1]}
    for n, items in groups.items():
        x_min = min(x for _, x, _ in items)
        y_min = min(y for _, _, y in items)
        w = max(x + i.shape[1] for i, x, _ in items) - x_min
        hh = max(y + i.shape[0] for i, _, y in items) - y_min
        img = np.zeros((hh, w, 4))
        for i, x, y in items:
            h.put(img, i, x - x_min, y - y_min)
        e = L.add(img, x_min, y_min, names[n], "nlpp", None, None, None, "manl_lyt_left_0 panes 1:1 / 0.8",
                  "NLPP's line, moved by (%d, %d)" % (dx, dy))
        e["glyph_h"] = (e["ink"][3] - e["ink"][1]) if e["ink"] else None
    block = [ax, ax + block_w]
    tx = block[1] + G_GROUP
    right = bx.x1 - MARGIN
    tw = right - tx
    widths = dict(ring=RING, ap_block=block_w, targets=tw)
    if arr == "i":
        lab = {a: h.premul(h.ntex(h.ATTR_TEX[a], h.STAT_ARC)) for a, _, _, _ in D["targets"]}
        w_lab = max(h.width(i) for i in lab.values())
        gw = tw - w_lab - G_BAR
        g0, g1 = nm["glyph_rows"]
        for i, (a, val, goal, pred) in enumerate(D["targets"]):
            py = plates[i]
            e = L.add(lab[a], tx, py, h.ATTR_NAME[a], "lettering", [tx, py, w_lab, LAB_H], [0, 0], py + g1,
                      "NLPP lettering 32x14", h.ATTR_TEX[a])
            e["glyph_h"] = g1 - g0 + 1
            add_gauge(L, pal, a, val, goal, pred if preds else 0, tx + w_lab + G_BAR, py + (LAB_H - GAUGE_H) // 2, gw)
        widths.update(lettering=w_lab, bar=gw)
    else:
        words = {a: h.F12.run(ATTR_T12[a], pal["ink"])[0] for a, _, _, _ in D["targets"]}
        w_lab = max(h.width(i) for i in words.values())
        gw = tw - w_lab - G_BAR
        for i, (a, val, goal, pred) in enumerate(D["targets"]):
            t = words[a]
            tb = h.ink_box(t)
            ty = glyph_top - tb[1] if i == 0 else glyph_bottom + 1 - tb[3]
            e = L.add(t, tx - tb[0], ty, ATTR_T12[a], "text", [tx, ty + tb[1], w_lab, tb[3] - tb[1]], [0, 0],
                      ty + h.F12.baseline, "FNTB 12x13", "NLPP's word of %s" % h.ATTR_TEX[a])
            e["glyph_h"] = tb[3] - tb[1]
            add_gauge(L, pal, a, val, goal, pred if preds else 0, tx + w_lab + G_BAR,
                      plates[i] + (LAB_H - GAUGE_H) // 2, gw)
        widths.update(lettering=w_lab, bar=gw)
    h.place_badge(L, ringe, badge)
    L.meta = dict(arrangement=arr, ring=[x0, ry, RING], plates=plates, block_x=block, line_shift=[dx, dy],
                  text_lines=dict(row1_glyph_top=glyph_top, row2_glyph_bottom=glyph_bottom), widths=widths,
                  gaps=dict(ring=G_RING, group=G_GROUP, margin=MARGIN, lettering_bar=G_BAR),
                  ap=dict(current=ap[0], max=ap[1], after=after), band=list(map(float, bx)))
    return L


def add_gauge(L, pal, a, val, goal, pred, x, y, w):
    gimg, gmeta = h.nlpp_gauge(w, min(1.0, val / float(goal)), pred / float(goal), pal["bar%d" % a], pal["rise%d" % a])
    assert gimg.shape[0] == GAUGE_H
    e = L.add(gimg, x, y, "gauge %s" % h.ATTR_NAME[a], "gauge", [x, y, w, GAUGE_H], [0, 1],
              src="stat_obj_wakuubase + stat_obj_gage")
    e["gauge"] = dict(gmeta, value=val, goal=goal)
    return e


def checks(L):
    bx = k8.banner()
    centre = bx.y + bx.h / 2.0
    ring = next(e for e in L.els if e["kind"] == "ring")
    rx, ry, RD = L.meta["ring"]
    gauges = [e for e in L.els if e["kind"] == "gauge"]
    c = lambda s: (s[0] + s[1]) / 2.0 - centre
    span = lambda es: [min(e["ink"][1] for e in es), max(e["ink"][3] for e in es)]
    lab = next(e for e in L.els if e["text"] == AP_LABEL)
    cur = next(e for e in L.els if e["text"].startswith("AP "))
    mx = next(e for e in L.els if e["text"].startswith("/"))
    block_ink = [lab["ink"][1], cur["ink"][3]]
    xs = [e["ink"] for e in L.els if e["ink"] and e["kind"] != "badge"]
    left, right = min(b[0] for b in xs), max(b[2] for b in xs)
    bx0, bx1 = L.meta["block_x"]
    labels = [e for e in L.els if e["kind"] in ("lettering", "text") and e is not lab]
    order = [ring, dict(text="行動 block", ink=[bx0, 0, bx1, 0])] + sorted(labels + gauges, key=lambda e: e["ink"][0])
    gaps = []
    for a, b in zip(order, order[1:]):
        if b["ink"][0] >= a["ink"][2]:
            gaps.append((a["text"], b["text"], b["ink"][0] - a["ink"][2]))
    rows = {}
    for e in L.els:
        if e["kind"] in ("text", "lettering") and e["ink"]:
            rows.setdefault("row1" if e["ink"][1] < centre else "row2", []).append((e["text"], e["ink"][1]))
    return dict(
        banner_rows=[bx.y, bx.y1], banner_centre=centre,
        ring_rows=[ry, ry + RD - 1], ring_centre_dy=(ry + RD / 2.0) - centre,
        bars_frames=[[e["ink"][1], e["ink"][3] - 1] for e in gauges], bars_centre_dy=c(span(gauges)),
        ap_block_ink_rows=[block_ink[0], block_ink[1] - 1], ap_block_centre_dy=c(block_ink),
        max_below_digits=mx["ink"][3] - cur["ink"][3],
        margins_ink=[left - bx.x, bx.x1 - right], ink_gaps=gaps,
        label_tops=rows.get("row1"), line_rows=[min(e["ink"][1] for e in L.els if e["kind"] == "nlpp"),
                                                 max(e["ink"][3] for e in L.els if e["kind"] == "nlpp") - 1],
        badge=ring.get("badge_px"))


def count_value(v0, v1, t, start):
    """EVERY's count: its first tick reports 0, each later frame adds deltaTime."""
    if t <= start:
        return v0
    n = int(round((t - start) * FPS))
    u = min(1.0, max(0.0, (n - 1) / FPS / COUNT)) if n >= 1 else 0.0
    if t >= start + COUNT + 1.0 / FPS:
        u = 1.0
    return int(np.round(v0 + (v1 - v0) * u))


def turn_plan(turns, played0, D):
    """[(start, gains)]: turn i's count starts at LEAD + i * (COUNT + 1 frame + PAUSE) (OURS order: EVERY's count then its ring step, ShowChangedMentality; one turn after the other)."""
    out = []
    for i, gains in enumerate(turns):
        out.append((LEAD + i * (COUNT + 1.0 / FPS + PAUSE), gains))
    return out


def state_at(t, plan, played0, vals0):
    vals = list(vals0)
    played = played0
    for start, gains in plan:
        end = start + COUNT + 1.0 / FPS
        before = list(vals)
        after = [v + g for v, g in zip(before, gains)]
        if t >= end:
            vals = after
            played += 1
        else:
            vals = [count_value(a, b, t, start) for a, b in zip(before, after)]
            break
    return vals, played


def sequence(arr, pal, D, room, base, name, turns, played0, times, notes):
    plan = turn_plan(turns, played0, D)
    vals0 = [v for _, v, _, _ in D["targets"]]
    frames = []
    for t in times:
        vals, played = state_at(t, plan, played0, vals0)
        D2 = dict(D, targets=[(a, v, g, 0) for (a, _, g, _), v in zip(D["targets"], vals)])
        L = strip(arr, pal, D2, room, (42, 50), None, played=played, preds=False)
        ring = next(e for e in L.els if e["kind"] == "ring")
        img = h.compose(base, L.img)
        gs = [e["gauge"] for e in L.els if e["kind"] == "gauge"]
        cap = "t = %.3f s  (frame %d)   ring %d left, rank %s   %s" % (
            t, int(round(t * FPS)), ring["ring"]["rest"], ring["ring"]["rank"] or "-",
            "   ".join("%s %d/%d = %d px" % (h.ATTR_NAME[a], g["value"], g["goal"], g["cur_px"])
                       for (a, _, _, _), g in zip(D["targets"], gs)))
        frames.append(dict(t=t, played=played, values=vals, rest=ring["ring"]["rest"], rank=ring["ring"]["rank"],
                           bar_px=[g["cur_px"] for g in gs], bar_w=gs[0]["bar_w"], note=notes.get(t, ""),
                           caption=cap, img=img))
    return frames, plan


def seq_sheet(frames, title, path, y0=352, k=3):
    f16, f13 = h.font(16), h.font(13)
    crops = []
    for fr in frames:
        z = h.zoom(fr["img"], y0, TH, k)
        a = np.clip(z, 0, 1)
        crops.append(Image.fromarray(np.round(a[..., :3] * 255).astype(np.uint8), "RGB"))
    W = crops[0].width + 24
    H = 40 + sum(c.height + 46 for c in crops)
    sheet = Image.new("RGB", (W, H), (36, 36, 40))
    d = ImageDraw.Draw(sheet)
    d.text((12, 10), title, font=f16, fill=(240, 240, 240))
    y = 40
    for fr, c in zip(frames, crops):
        d.text((12, y), fr["caption"], font=f13, fill=(220, 220, 230))
        d.text((12, y + 17), fr["note"], font=f13, fill=(160, 200, 160))
        sheet.paste(c, (12, y + 36))
        y += c.height + 46
    sheet.save(path)


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    pal, _src = h.palette()
    D = h.data()
    room = line_room(pal)
    lc = line_check(pal)
    cap, base, mask, bfit = base_frame(pal)
    bx = k8.banner()
    y0, k = int(bx.y) - 8, 3
    h.save_rgb(np.concatenate([h.zoom(cap, y0, TH, k), h.zoom(base, y0, TH, k)], axis=0),
               os.path.join(out, "base_inpaint_3x.png"))
    c11 = k8.load_rgb(CAP_PREV)[:, :TW]
    Lc = np.zeros((TH, TW, 4))
    for _n, img, x, y in nlpp_line(pal, 41, 50, 43):
        h.put(Lc, img, x, y)
    h.save_rgb(np.concatenate([h.zoom(c11, y0, TH, k), h.zoom(h.compose(base, Lc), y0, TH, k)], axis=0),
               os.path.join(out, "line_check_3x.png"))
    shots, audits = {}, {}
    for arr, _acap in ARRS:
        for key, kw, _cap in STATES:
            kw = dict(kw)
            with k8.Budget(kw.pop("budget", None)):
                pl = kw.pop("played", None)
                L = strip(arr, pal, D, room, played=pl, **kw)
                A = h.audit(L, ())
                A["outside_band"] = j.in_band(L)
                A["badge_sweep"] = h.badge_sweep(lambda p, kw=kw: strip(arr, pal, D, room, played=p, **kw))
            A["rules"] = checks(L)
            audits["%s_%s" % (arr, key)] = dict(A, meta=L.meta)
            img = h.compose(base, L.img)
            h.save_rgb(img, os.path.join(out, "%s_%s_1x.png" % (arr, key)))
            z = h.zoom(img, y0, TH, k)
            h.save_rgb(z, os.path.join(out, "%s_%s_3x.png" % (arr, key)))
            shots[(arr, key)] = (img, z)
    (a1, v1, g1, p1), (a2, v2, g2, _p2) = D["targets"]
    two = [(p1, 0), (0, 300)]
    st = LEAD
    e1 = st + COUNT + 1.0 / FPS
    s2 = e1 + PAUSE
    e2 = s2 + COUNT + 1.0 / FPS
    times_two = [0.0, st + COUNT * 0.25, st + COUNT * 0.5, e1 - 1.0 / FPS, e1, s2 + COUNT * 0.5, e2 - 1.0 / FPS, e2]
    notes_two = {0.0: "予定入力 opens: the strip as last shown (before the slots ran)",
                 st + COUNT * 0.25: "turn 1 count (linear, EVERY changeParamValueDuration 0.35 s)",
                 e1 - 1.0 / FPS: "last frame before the step",
                 e1: "count ends; the ring steps one turn at once (EVERY: SetGauge / SetRankIcon, no tween)",
                 s2 + COUNT * 0.5: "turn 2 count, after the 0.25 s pause (EVERY showParamValueWait, OURS reuse)",
                 e2: "final: the strip's current state; 予想 segment back on the selected slot"}
    seqs = {}
    for arr, acap in ARRS:
        fr, plan = sequence(arr, pal, D, room, base, "two_turns", two, 3, times_two, notes_two)
        seq_sheet(fr, "(%s) two turns played (ring 9 -> 7 left, rank S kept): %s" % (arr, acap),
                  os.path.join(out, "seq_%s_two_turns.png" % arr))
        seqs["%s_two_turns" % arr] = [dict((kk, v) for kk, v in f.items() if kk != "img") for f in fr]
        drop = [(p1, 0)]
        times_drop = [0.0, st + COUNT * 0.5, e1 - 1.0 / FPS, e1, e1 + 0.5]
        notes_drop = {0.0: "before: 6 left, badge S at the ring's end",
                      st + COUNT * 0.5: "count (bars only; the ring waits for the count's end)",
                      e1 - 1.0 / FPS: "last frame with S",
                      e1: "step: 5 left, the badge jumps to the new end and reads A (EVERY: one frame, no tween)",
                      e1 + 0.5: "hold (MovingRank's Animator RestLuckyTurn is disabled in level4: no pulse)"}
        fr2, _ = sequence(arr, pal, D, room, base, "rank_drop", drop, 6, times_drop, notes_drop)
        seq_sheet(fr2, "(%s) rank drop S -> A (one turn, ring 6 -> 5 left): %s" % (arr, acap),
                  os.path.join(out, "seq_%s_rank_drop.png" % arr))
        seqs["%s_rank_drop" % arr] = [dict((kk, v) for kk, v in f.items() if kk != "img") for f in fr2]
    rows = [("NLPP's own footer (capture 11, 43◀41/50) | the base (capture 10, NLPP's footer AP removed: SIMULATED)",
             [("capture 11 3x", h.zoom(c11, y0, TH, k)), ("base 3x", h.zoom(base, y0, TH, k))])]
    for arr, acap in ARRS:
        for key, _kw, scap in STATES:
            imgs = [("3x", shots[(arr, key)][1])]
            rows.append(("(%s) %s - %s: bars %d px" % (arr, acap, scap, audits["%s_%s" % (arr, key)]["meta"]["widths"]["bar"]),
                         imgs))
    h.contact(rows, os.path.join(out, "contact.png"))
    meas = dict(ring=RING, banner=list(map(float, bx)), line_room=room, line_check=lc,
                rules={kk: A["rules"] for kk, A in audits.items()},
                widths={kk: A["meta"]["widths"] for kk, A in audits.items()},
                every_timing=EVERY_TIMING, sequences=seqs, base_fit=bfit,
                palette={kk: h.hexc(v) for kk, v in pal.items()}, data=D)
    dump = dict(ensure_ascii=False, indent=1, default=lambda o: o.item() if isinstance(o, np.generic) else str(o))
    json.dump(audits, open(os.path.join(out, "audit.json"), "w", encoding="utf-8"), **dump)
    json.dump(meas, open(os.path.join(out, "measurements.json"), "w", encoding="utf-8"), **dump)
    for kk, A in audits.items():
        ov = [(e["text"], e["overlaps"]) for e in A["elements"] if e["overlaps"]]
        off = [(e["text"], e["dx"], e["dy"]) for e in A["elements"]
               if e["dx"] not in (None, 0, 0.0) or e["dy"] not in (None, 0, 0.0)]
        hits = [s["hits"] for s in A["badge_sweep"] if s.get("hits")]
        outb = [s["played"] for s in A["badge_sweep"] if s.get("outside_band")]
        print(kk, "widths", A["meta"]["widths"], "overlaps", ov, "offsets", off, "outside", A["outside_band"],
              "badge hits", hits, "badge outside", outb)
        print("   rules", json.dumps(A["rules"], ensure_ascii=False))
    print("room", room)
    print("base fit", bfit)
    print("line_check", json.dumps(lc))
    for kk, fr in seqs.items():
        print(kk, [(round(f["t"], 3), f["values"], f["bar_px"], f["rest"], f["rank"]) for f in fr])
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
