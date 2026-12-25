# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The school strip during NLPP's 予定入力."""
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hud_strip_m2h as h
import hud_strip_m2j as j
import hud_strip_mock as hs
import hud_options_mock as ho
import school_mock as sm

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
TW, TH = h.TW, h.TH
OUT = os.path.join(local_paths.WORK, "plugin", "host_m2k")
ROUND7 = os.path.join(OUT, "b_idle_3x.png")
NAME = "b2"

RING = 33
LAB_H = 14
GAUGE_H = 12
ROW_GAP = 6
G_RING = 10
G_BAR = 6
G_GROUP = 12
MARGIN = 6
AP_LABEL = "行動"
AFTER_RANGE = (-40, 99)
STATES = [("idle", dict(ap=(sm.HUD["ap"], sm.HUD["ap_max"]), delta=0), "plan unchanged: no preview"),
          ("cost", dict(ap=(sm.HUD["ap"], sm.HUD["ap_max"]), delta=-4),
           "the plan costs 4 more: 18 left after it"),
          ("short", dict(ap=(3, sm.HUD["ap_max"]), delta=-4), "3 points, the plan costs 4: 1 short"),
          ("widest", dict(ap=(99, 99), delta=-40, budget=28, played=0),
           "the widest values: 28 turns left, 99/99, 59 left after the plan")]


def banner():
    bx = h.band_box()
    return h.lay.Rect(bx.x, bx.y, bx.w, TH - bx.y)


def nlpp_measures():
    pos, _ = j.pane_pos()
    pitch = pos["manl_pos_btn14_0"][0] - pos["manl_pos_btn13_0"][0]
    _, rects, _ = h.footer_ap(sm.HUD["ap"], sm.HUD["ap_max"], {"ap": (0, 0, 1)})
    slash_off = rects["manl_pos_app07_0"]["ink"][0] - pos["manl_pos_btn14_0"][0]
    tri = hs.hud_panes()["main_left_sannkaku"]
    right = max(int(round(-t.shape[1] / 2.0)) + h.ink_box(h.premul(t))[2]
                for t in (h.ntex("main_left_tex_%d" % d, h.CLOCK_ARC) for d in range(10)))
    tri_gap = int(round(tri.x)) - (int(round(pos["manl_pos_btn12_0"][0])) + right)
    t = h.ntex(h.ATTR_TEX[1], h.STAT_ARC)
    dark = (t[..., 3] > 0.3) & (t[..., :3].mean(axis=2) < 0.5)
    ys = np.where(dark.any(axis=1))[0]
    assert t.shape[0] == LAB_H
    return dict(pitch=int(pitch), slash_from_ones_centre=int(round(slash_off)), preview_triangle_gap=tri_gap,
                glyph_rows=[int(ys[0]), int(ys[-1])])


def cell_digits(value, rgb, pitch):
    """NLPP's 1:1 digit sprites in two fixed cells `pitch` apart, each centred on its cell (as btn13 / btn14)."""
    spr = {c: (h.tint(h.ntex("main_left_tex_%s" % c, h.CLOCK_ARC), rgb)) for c in "0123456789"}
    half = max(s.shape[1] for s in spr.values()) // 2 + 1
    c0 = half
    c1 = c0 + pitch
    out = np.zeros((20, c1 + half, 4))
    s = "%d" % value
    assert len(s) <= 2
    for c, cx in zip(s.rjust(2), (c0, c1)):
        if c != " ":
            im = spr[c]
            h.put(out, im, int(round(cx - im.shape[1] / 2.0)), 0)
    lo = min(int(round(c0 - sp.shape[1] / 2.0)) + h.ink_box(sp)[0] for sp in spr.values())
    hi = max(int(round(c1 - sp.shape[1] / 2.0)) + h.ink_box(sp)[2] for sp in spr.values())
    return out, c1, (lo, hi), 17


def ring_digits(pal):
    """the turns in NLPP's FNTB 14 x 14 digits at the font's own advance."""
    return lambda s: (h.F14.run(s, pal["ink"])[0], h.F14.baseline)


def after_text(after):
    return ("-%d" % -after) if after < 0 else "%d" % after


def ap_block(pal, nm, cur, mx, delta):
    after = min(cur + delta, mx)
    short = after < 0
    vimg, ones_c, (vlo, vhi), vbase = cell_digits(cur, pal["up"] if short else pal["ap"], nm["pitch"])
    max_img, _ = h.F12.run("/%d" % mx, pal["ink"])
    mb = h.ink_box(max_img)
    slash_x = ones_c + nm["slash_from_ones_centre"]
    row2_x0, row2_x1 = vlo, slash_x + (mb[2] - mb[0])
    lab, _ = h.F12.run(AP_LABEL, pal["ink"])
    lb = h.ink_box(lab)
    tri = h.premul(h.ntex("main_left_sannkaku", h.CLOCK_ARC))
    tb = h.ink_box(tri)
    num_w = max(h.width(h.F12.run(after_text(v), pal["ink"])[0]) for v in range(AFTER_RANGE[0], AFTER_RANGE[1] + 1))
    prev_w = num_w + nm["preview_triangle_gap"] + (tb[2] - tb[0])
    num = h.F12.run(after_text(after), pal["up"] if short else pal["ap"])[0] if delta else None
    w = max(row2_x1 - row2_x0, (lb[2] - lb[0]) + h.GAP_ITEM + prev_w)
    shift = w - (row2_x1 - row2_x0)
    return dict(w=w, cur=cur, mx=mx, after=after, short=short, label=lab, label_box=lb, num=num, tri=tri,
                tri_box=tb, prev_w=prev_w, value=vimg, value_x=shift - row2_x0, value_base=vbase,
                value_span=(shift, shift + vhi - vlo), max_img=max_img, max_x=shift + slash_x - row2_x0 - mb[0])


def strip(pal, D, nm, ap, delta=0, played=None):
    L = h.Layer("strip " + NAME)
    bx = banner()
    c2 = 2 * bx.y + bx.h
    pair = 2 * GAUGE_H + ROW_GAP + (LAB_H - GAUGE_H)
    assert (c2 - pair) % 2 == 0, "the bar pair centres exactly"
    rg, rmeta, badge = h.ring(RING, 2, 1, pal, ring_digits(pal), h.BADGE, played)
    lab = {a: h.premul(h.ntex(h.ATTR_TEX[a], h.STAT_ARC)) for a, _, _, _ in D["targets"]}
    w_lab = max(h.width(i) for i in lab.values())
    apb = ap_block(pal, nm, ap[0], ap[1], delta)
    fixed = RING + G_RING + apb["w"] + G_GROUP + w_lab + G_BAR
    gw = bx.w - 2 * MARGIN - fixed
    assert gw >= 40, gw
    x0 = bx.x + MARGIN
    ry = (c2 - RING) // 2
    ringe = h.place_ring(L, rg, rmeta, x0, ry, RING)
    ax = x0 + RING + G_RING
    rows_x = ax + apb["w"] + G_GROUP
    bars_top = (c2 - pair) // 2
    plates = [bars_top - (LAB_H - GAUGE_H) // 2 + i * (LAB_H + ROW_GAP) for i in range(2)]
    g0, g1 = nm["glyph_rows"]
    glyph_top, glyph_bottom = plates[0] + g0, plates[1] + g1
    gx = rows_x + w_lab + G_BAR
    for i, (a, val, goal, pred) in enumerate(D["targets"]):
        py = plates[i]
        e = L.add(lab[a], rows_x, py, h.ATTR_NAME[a], "lettering", [rows_x, py, w_lab, LAB_H], [0, 0],
                  py + g1, "NLPP lettering 32x14", h.ATTR_TEX[a])
        e["glyph_h"] = g1 - g0 + 1
        gimg, gmeta = h.nlpp_gauge(gw, val / float(goal), pred / float(goal), pal["bar%d" % a], pal["rise%d" % a])
        assert gimg.shape[0] == GAUGE_H
        gy = py + (LAB_H - GAUGE_H) // 2
        e = L.add(gimg, gx, gy, "gauge %s" % h.ATTR_NAME[a], "gauge", [gx, py, gw, LAB_H], [0, 1],
                  src="stat_obj_wakuubase + stat_obj_gage")
        e["gauge"] = gmeta
    lb = apb["label_box"]
    e = L.add(apb["label"], ax - lb[0], glyph_top - lb[1], AP_LABEL, "text", [ax, glyph_top, apb["w"], 12], [0, 0],
              None, "FNTB 12x13", "OURS compact label of NLPP's 行動ポイント")
    e["glyph_h"] = lb[3] - lb[1]
    row1_base = e["ink"][3] - 1
    if apb["num"] is not None:
        tb = apb["tri_box"]
        tx = ax + apb["w"] - tb[2]
        e = L.add(apb["tri"], tx, glyph_top - tb[1], "preview ◀", "mark",
                  [ax + apb["w"] - (tb[2] - tb[0]), glyph_top, tb[2] - tb[0], glyph_bottom - glyph_top], [2, 0],
                  None, "main_left_sannkaku 1:1", "NLPP's preview triangle (app13, inferred)")
        nb = h.ink_box(apb["num"])
        nx = tx + tb[0] - nm["preview_triangle_gap"] - nb[2]
        e = L.add(apb["num"], nx, row1_base - h.F12.baseline, "after %s" % after_text(apb["after"]), "text",
                  [ax + apb["w"] - apb["prev_w"], glyph_top, apb["prev_w"] - (tb[2] - tb[0]) - nm["preview_triangle_gap"],
                   row1_base + 1 - glyph_top], [2, 2], row1_base, "FNTB 12x13",
                  "NLPP's preview: min(current + the change, max), '-' only when short")
        e["glyph_h"] = 9
    vx = ax + apb["value_x"]
    vy = glyph_bottom - apb["value_base"]
    e = L.add(apb["value"], vx, vy, "AP %d" % apb["cur"], "digits",
              [ax + apb["value_span"][0], glyph_bottom - 14, apb["value_span"][1] - apb["value_span"][0], 15], [2, 2],
              glyph_bottom, "main_left_tex_N 1:1 in NLPP's 15 px cells", "ActionPoint_Get, tinted as NLPP's btn13/14")
    e["glyph_h"] = 15
    mx_x = ax + apb["max_x"]
    e = L.add(apb["max_img"], mx_x, glyph_bottom - h.F12.baseline, "/%d" % apb["mx"], "text",
              [ax, glyph_bottom - 11, apb["w"], 12], [2, 2], glyph_bottom, "FNTB 12x13", "ActionPoint max")
    e["glyph_h"] = 9
    h.place_badge(L, ringe, badge)
    L.meta = dict(variant=NAME, ring=[x0, ry, RING], plates=plates, text_lines=dict(row1_glyph_top=glyph_top,
                  row1_baseline=row1_base, row2_baseline=glyph_bottom), widths=dict(ring=RING, lettering=w_lab, bar=gw,
                  ap_block=apb["w"]), gaps=dict(ring=G_RING, lettering_bar=G_BAR, group=G_GROUP, margin=MARGIN,
                  row_gap=ROW_GAP), ap=dict(current=apb["cur"], max=apb["mx"], delta=delta, after=apb["after"],
                  short=apb["short"], block_x=[ax, ax + apb["w"]]), band=list(map(float, bx)))
    return L


class Budget(object):

    def __init__(self, t):
        self.t = t

    def __enter__(self):
        self.old = sm.MOCK["budget"]
        if self.t:
            sm.MOCK["budget"] = self.t

    def __exit__(self, *a):
        sm.MOCK["budget"] = self.old


def checks(L):
    """the rules on the placed elements: centres on the banner's line (the bars' frames and their dark troughs as groups), equal margins, the block's shared edges, ink gaps."""
    bx = banner()
    centre = bx.y + bx.h / 2.0
    els = {e["text"]: e for e in L.els if e["ink"]}
    ring = next(e for e in L.els if e["kind"] == "ring")
    rx, ry, RD = L.meta["ring"]
    lett = [e for e in L.els if e["kind"] == "lettering"]
    gauges = [e for e in L.els if e["kind"] == "gauge"]
    ap = [e for e in L.els if e["text"] == AP_LABEL or e["text"].startswith(("after", "preview", "AP ", "/"))]
    span = lambda es: [min(e["ink"][1] for e in es), max(e["ink"][3] for e in es)]
    bars = span(gauges)
    troughs = [[e["ink"][1] + 1, e["ink"][3] - 1] for e in gauges]
    trough = [troughs[0][0], troughs[1][1]]
    ap_ink = [min(e["ink"][1] for e in ap), max(e["ink"][3] for e in ap if not e["text"].startswith("/"))]
    glyph = [L.meta["text_lines"]["row1_glyph_top"], L.meta["text_lines"]["row2_baseline"] + 1]
    xs = [e["ink"] for e in L.els if e["ink"] and e["kind"] != "badge"]
    left, right = min(b[0] for b in xs), max(b[2] for b in xs)
    lab, mx = els[AP_LABEL], next(e for e in ap if e["text"].startswith("/"))
    val = next(e for e in ap if e["text"].startswith("AP "))
    tri = next((e for e in ap if e["text"].startswith("preview")), None)
    rd = ring["ring"]["digits_ink"]
    bx0, bx1 = L.meta["ap"]["block_x"]
    block = dict(text="行動 block", ink=[bx0, 0, bx1, 0])
    order = sorted([ring] + lett[:1] + gauges[:1] + [block], key=lambda e: e["ink"][0])
    c = lambda s: (s[0] + s[1]) / 2.0 - centre
    return dict(
        banner_rows=[bx.y, bx.y1], banner_centre=centre,
        bars_frames=[e["ink"][1:4:2] for e in gauges], bars_frames_centre_dy=c(bars),
        bars_troughs=troughs, bars_troughs_centre_dy=c(trough),
        lettering_plates_centre_dy=c(span(lett)), rows_glyph_ink=glyph, rows_glyph_centre_dy=c(glyph),
        ring_rows=[ry, ry + RD], ring_centre_dy=(ry + RD / 2.0) - centre,
        ap_block_ink=ap_ink, ap_block_ink_centre_dy=c(ap_ink), slash_descender=mx["ink"][3] - glyph[1],
        margins_ink=[left - bx.x, bx.x1 - right],
        ring_turns_centre=[round((rd[0] + rd[2]) / 2.0 - RD / 2.0, 1), round((rd[1] + rd[3]) / 2.0 - RD / 2.0, 1)],
        ring_turns_w=rd[2] - rd[0], ring_face_chord=ring["ring"]["face_chord_at_digit_rows"],
        ap_left_edges=dict(label=lab["ink"][0], value_tens_cell=val["container"][0]),
        ap_right_edges=dict(preview=tri["ink"][2] if tri else None, max=mx["ink"][2], block=bx1),
        lettering_left_edges=[e["ink"][0] for e in lett], bar_left_edges=[e["ink"][0] for e in gauges],
        ink_gaps=[(a["text"], b["text"], b["ink"][0] - a["ink"][2]) for a, b in zip(order, order[1:])],
        badge=ring.get("badge_px"))


def frame(top):
    """sat1 + the real-time mode icon."""
    f = top.copy()
    r = hs.hud_panes()[j.ICON["rt"]]
    h.put(f, h.premul(h.ntex(j.ICON["rt"], h.CLOCK_ARC)), int(round(r.x)), int(round(r.y)))
    return f


def load_rgb(path):
    a = np.asarray(Image.open(path).convert("RGB")).astype(np.float64) / 255.0
    return np.concatenate([a, np.ones(a.shape[:2] + (1,))], axis=2)


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    top, _ = ho.screens(h.CAP_SKIP)
    pal, _src = h.palette()
    D = h.data()
    nm = nlpp_measures()
    base = frame(top)
    bx = banner()
    y0, k = int(bx.y) - 20, 3
    shots, audits = {}, {}
    for key, kw, _cap in STATES:
        kw = dict(kw)
        with Budget(kw.pop("budget", None)):
            L = strip(pal, D, nm, **kw)
            A = h.audit(L, ())
            A["outside_band"] = j.in_band(L)
            A["badge_sweep"] = h.badge_sweep(lambda pl, kw=kw: strip(pal, D, nm, **dict(kw, played=pl)))
        A["rules"] = checks(L)
        audits[key] = dict(A, meta=L.meta)
        img = h.compose(base, L.img)
        h.save_rgb(img, os.path.join(out, "%s_%s_1x.png" % (NAME, key)))
        z = h.zoom(img, y0, TH, k)
        h.save_rgb(z, os.path.join(out, "%s_%s_3x.png" % (NAME, key)))
        shots[key] = (img, z)
    rows = []
    if os.path.exists(ROUND7):
        rows.append(("round 7 B (before): bars 0.5 px high (39-row banner), the cost '-4' instead of NLPP's preview",
                     [("round 7 B idle 3x", load_rgb(ROUND7))]))
    for key, _kw, cap in STATES:
        imgs = [("3x", shots[key][1])]
        if key == "idle":
            imgs.insert(0, ("1x", shots[key][0]))
        rows.append(("round 8 B - %s (%s)" % (key, cap), imgs))
    h.contact(rows, os.path.join(out, "contact_%s.png" % NAME))
    meas = dict(nlpp=nm, ring=RING, banner=list(map(float, bx)),
                rules={kk: A["rules"] for kk, A in audits.items()},
                widths={kk: A["meta"]["widths"] for kk, A in audits.items()},
                palette={kk: h.hexc(v) for kk, v in pal.items()}, data=D)
    dump = dict(ensure_ascii=False, indent=1, default=lambda o: o.item() if isinstance(o, np.generic) else str(o))
    json.dump(audits, open(os.path.join(out, "audit_%s.json" % NAME), "w", encoding="utf-8"), **dump)
    json.dump(meas, open(os.path.join(out, "measurements_%s.json" % NAME), "w", encoding="utf-8"), **dump)
    for kk, A in audits.items():
        ov = [(e["text"], e["overlaps"]) for e in A["elements"] if e["overlaps"]]
        off = [(e["text"], e["dx"], e["dy"]) for e in A["elements"]
               if e["dx"] not in (None, 0, 0.0) or e["dy"] not in (None, 0, 0.0)]
        hits = [s["hits"] for s in A["badge_sweep"] if s.get("hits")]
        print(kk, "widths", A["meta"]["widths"], "overlaps", ov, "offsets", off, "outside", A["outside_band"],
              "badge hits", hits)
        print("   rules", json.dumps(A["rules"], ensure_ascii=False))
    print("nlpp", nm)
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
