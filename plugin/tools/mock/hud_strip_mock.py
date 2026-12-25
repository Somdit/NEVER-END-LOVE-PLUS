# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The base of the school strip during NLPP's 予定入力."""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image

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
import home_page2 as nl

TW, TH = gm.TW, gm.TH
OUT = os.path.join(local_paths.WORK, "plugin", "host_m2f")
NLPP_D00 = os.path.join(local_paths.WORK, "nlpp", "img", "d00")
CLOCK_ARC = os.path.join(local_paths.WORK, "nlpp", "img", "d04", "05402_ClockInfo", "ClockInfo.arc")
KARESHI_ARC = os.path.join(NLPP_D00, "05254_ScdKareshi", "ScdKareshi.arc")
HUD_LYT = "manl_lyt_left_0.bclyt"
NODE = "MissionNode/Progress/ProgressBarBg"
GAUGE_UNITS = (272.0, 31.0)
GAP = 2
NLPP_INK = (0.29, 0.29, 0.29, 1.0)
EVERY_CAPTURE = os.path.join(local_paths.WORK, "every_ref", "user_school", "every_school_hud_ref.png")
ELEMENTS = (("RestTurnIndicator", 375 - 264.5, 100 - 4.5, 161, 161),
            ("NameAndDayBg", 375 + 90, 100 - 44, 510, 40),
            ("SpiritGauge", 375 + 48, 125, 424 + 2 * 46, 60),
            ("Param01", 200, 274, 358, 107 + 30), ("Param02", 550, 274, 358, 107 + 30),
            ("Param03", 200, 409, 358, 107 + 30), ("Param04", 550, 409, 358, 107 + 30))
PLACED = {}


def rec(variant, name, r, src):
    PLACED.setdefault(variant, []).append(dict(name=name, x=round(float(r.x), 2), y=round(float(r.y), 2),
                                               w=round(float(r.w), 2), h=round(float(r.h), 2), src=src))
    return r


def nlpp_tex(name, arc):
    """a texture of an NLPP darc, premultiplied (gen_cards_ui's convention)."""
    t = nl.tex_img(name, arc).astype(np.float64)
    t[..., :3] *= t[..., 3:4]
    return t


def hud_panes():
    """{texture: Rect} of the visible pics of NLPP's top-screen HUD (ClockInfo manl_lyt_left_0, every slot's part), in the book view: (u, v) = (120 - ty, 200 - tx) as gen_osd_ui.clock_rect."""
    files = nl.arc_files(CLOCK_ARC)
    hud = nl.parse_bclyt(files[HUD_LYT])
    out = {}
    for i, p in enumerate(hud):
        if not p["name"].startswith("manl_pos_"):
            continue
        part = p["name"].replace("manl_pos_", "manl_pts_") + ".bclyt"
        if part not in files:
            continue
        tx, ty = nl.abs_t(hud, i)
        pp = nl.parse_bclyt(files[part])
        for j, q in enumerate(pp):
            if q["kind"] != "pic1" or not q["tex"]:
                continue
            lx, ly = nl.abs_t(pp, j)
            w, h = q["size"]
            out.setdefault(q["tex"][:-len(".bclim")], lay.Rect(120 - (ty + ly) - w / 2.0, 200 - (tx + lx) - h / 2.0,
                                                               w, h))
    return out


def status_panel():
    """one panel of NLPP's 予定入力 status window (Scd_Kareshi_StatusWin, four panels): the first, cut at the first fully transparent row."""
    t = nlpp_tex("Scd_Kareshi_StatusWin", KARESHI_ARC)
    a = t[..., 3]
    empty = np.where(a.max(axis=1) < 0.02)[0]
    panel = t[:empty[0]]
    rgb = panel[..., :3] / np.maximum(panel[..., 3:4], 1e-6)
    dark = (rgb.max(axis=2) < 0.35) & (panel[..., 3] > 0.9)
    rows = np.where(dark.mean(axis=1) > 0.5)[0]
    cols = np.where(dark[rows[len(rows) // 2]])[0]
    field = lay.Rect(int(cols[0]), int(rows[0]), int(cols[-1]) + 1 - int(cols[0]), int(rows[-1]) + 1 - int(rows[0]))
    tab_cols = np.where(a[1] > 0.5)[0]
    tab = lay.Rect(int(tab_cols[0]), 0, int(tab_cols[-1]) + 1 - int(tab_cols[0]), field.y)
    return panel, field, tab


def belt(attr):
    """NLPP's attribute belt (運動 / 知識 / 感性 / 魅力 in NLPP's colours and lettering)."""
    return nlpp_tex("Scd_Kareshi_Belt_" + ("Mv", "Kw", "Sn", "Cm")[attr - 1], KARESHI_ARC)


def ring(h):
    """RestTurnIndicator at h px high (its 161 units), as EVERY's code sets it."""
    return sm.ring_small(h / 161.0)


def level_badge(h):
    """MissionNode's TypeBg (school_mission_caption_bg, 89 x 30 units) at h px, the level in TypeText (white)."""
    w = int(round(89 * h / 30.0))
    b = gm.gc.nine_px("school_mission_caption_bg", w, h, scale=h / 30.0)
    return lay.badge_label(b, gm.text(es.LEVELS[sm.MOCK["level"]][0], 8, gm.WHITE, True))


def gauge(w, h, value, goal):
    k = h / GAUGE_UNITS[1]
    bg, r = gm.prefab("sharedassets65.assets", path=NODE, scale=k, pad=0, exact=True,
                      size=(w / k, GAUGE_UNITS[1]), active={"Mask": False, "ProgressText": False, "ClearedText": False},
                      rects=["ProgressBarBg"])
    out = bg
    root = r["ProgressBarBg"]
    full_w = int(round(root.w - 2 * 6 * k))
    bar_h = int(round(21 * k))
    bar = gm.gc.scaled("gauge_quest_bar_l", full_w, bar_h)
    fill = int(round(full_w * min(1.0, value / float(goal))))
    gm.over(out, bar[:, :fill], root.x + 6 * k, root.y + (root.h - bar_h) / 2.0)
    px = max(8, int(26 * k))
    ow = 0.6 * 0.629 * 6.0 * px / 40.0
    t = gm.gc.text_img("%d/%d" % (value, goal), px, gm.WHITE, False, outline=(0.04, 0.29, 0.34, 1.0, ow))
    t = t[0] if isinstance(t, tuple) else t
    lay.place(out, t, root)
    return out


def disc(attr, d):
    return gm.spr("icon_school_challenge_zokusei_%02d" % attr, d, d)


def target_row(attr, value, goal, w, h, with_belt=False):
    """one target: its attribute (EVERY's challenge disc, or NLPP's belt) then the gauge."""
    head = belt(attr) if with_belt else disc(attr, h)
    hb = lay.opaque(head)
    hw = hb[2] - hb[0]
    g = gauge(w - hw - GAP, h, value, goal)
    out = np.zeros((max(h, hb[3] - hb[1]), w, 4))
    lay.place(out, head, lay.Rect(0, 0, hw, out.shape[0]), box=hb)
    lay.place(out, g, lay.Rect(hw + GAP, 0, g.shape[1], out.shape[0]), box=lay.opaque(g))
    return out


def target_rows(out, variant, rows, h, with_belt=False, src="EVERY gauge + challenge disc"):
    """the two targets stacked in rows (each half of its height)."""
    goals = sm.goals()
    for k, a in enumerate(sm.MOCK["targets"]):
        r = rec(variant, "target %d" % (k + 1), lay.Rect(rows.x, rows.y + k * rows.h / 2.0, rows.w, rows.h / 2.0), src)
        row = target_row(a, sm.MOCK["progress"][k], goals[k], int(r.w), h, with_belt)
        lay.place(out, row, r, box=lay.opaque(row))


def variant_a(top, bands, panes):
    """A: EVERY's HUD parts on NLPP's footer (its pattern stays): the ring at the band's height, the level badge centred in its column, the two targets as EVERY gauges in the rest."""
    out = top.copy()
    f = panes["main_left_underflame"]
    band = lay.Rect(0, bands["footer"].y, TW, bands["footer"].h)
    rec("A", "band (NLPP footer, measured)", band, "hud_options_mock.bands + ClockInfo underflame pane")
    inner = band.inset(GAP, GAP)
    rg = ring(int(inner.h))
    rr = rec("A", "RestTurnIndicator", lay.Rect(inner.x, inner.y, rg.shape[1], rg.shape[0]), "EVERY level4")
    gm.over(out, rg, rr.x, rr.y)
    lb = level_badge(13)
    col = rec("A", "level badge (column, centred)", lay.Rect(rr.x1 + GAP, inner.y, lay.opaque(lb)[2], inner.h),
              "EVERY TypeBg")
    lay.place(out, lb, col, box=lay.opaque(lb))
    target_rows(out, "A", lay.Rect(col.x1 + GAP * 2, inner.y, inner.x1 - col.x1 - GAP * 2, inner.h), 14)
    return out, band, f


def variant_b(top, bands):
    """B: a fifth NLPP status panel (Scd_Kareshi_StatusWin's panel at 1:1) under NLPP's four, over the free band and the footer."""
    out = top.copy()
    panel, field, tab = status_panel()
    ph, pw = panel.shape[:2]
    area = lay.Rect(0, bands["below"].y, TW, TH - bands["below"].y)
    rec("B", "area (free band + footer, measured)", area, "hud_options_mock.bands")
    px = lay.between(0, TW, pw)
    py = int(round(area.y + (area.h - ph) / 2.0))
    pr = rec("B", "NLPP panel (1:1)", lay.Rect(px, py, pw, ph), "ScdKareshi Scd_Kareshi_StatusWin panel 1")
    gm.over(out, panel, px, py)
    fr = rec("B", "dark field (measured)", field.moved(px, py), "the panel's texture")
    tr = rec("B", "tab (measured)", tab.moved(px, py), "the panel's texture")
    lay.place(out, gm.text("ス ク ー ル", 8, NLPP_INK, True), tr)
    lb = level_badge(13)
    lr = rec("B", "level badge (right of the tab)", lay.Rect(tr.x1 + GAP, pr.y, lay.opaque(lb)[2], tr.h), "EVERY TypeBg")
    lay.place(out, lb, lr, halign=0, box=lay.opaque(lb))
    inner = fr.inset(GAP, GAP)
    rg = ring(int(inner.h))
    rr = rec("B", "RestTurnIndicator", lay.Rect(inner.x, inner.y, rg.shape[1], rg.shape[0]), "EVERY level4")
    gm.over(out, rg, rr.x, rr.y)
    target_rows(out, "B", lay.Rect(rr.x1 + GAP * 2, inner.y, inner.x1 - rr.x1 - GAP * 2, inner.h), 12, True,
                "NLPP belt + EVERY gauge")
    return out, lay.Rect(0, pr.y, TW, pr.h), None


def variant_c(top, bands, panes):
    """C: the mission line in the free gap under NLPP's header, the two targets across the footer."""
    out = top.copy()
    gap = bands["gap"]
    season = panes["main_left_seazon_autumn"]
    sr = rec("C", "season badge (NLPP layout)", season, "ClockInfo manl_lyt_left_0")
    g = rec("C", "gap right of the badge", lay.Rect(sr.x1 + GAP, gap.y, TW - sr.x1 - 2 * GAP, gap.h),
            "bands + layout")
    lb = level_badge(13)
    plate_h = 15
    turns = sm.MOCK["budget"] - sm.MOCK["played"]
    t = gm.text("今週のミッション　残り %02d ターン" % turns, 8, gm.WHITE, True)
    tb = lay.ink(t)
    plate = gm.gc.nine_px("school_time_bg", tb[2] - tb[0] + 12, plate_h, scale=plate_h / 32.0)
    plate = lay.badge_label(plate, t)
    line, _ = lay.icon_label(lb, plate, gap=GAP)
    rec("C", "mission line (level badge + time plate)", g, "EVERY TypeBg + school_time_bg")
    lay.place(out, line, g, halign=0, box=lay.opaque(line))
    band = lay.Rect(0, bands["footer"].y, TW, bands["footer"].h)
    rec("C", "band (NLPP footer, measured)", band, "bands")
    target_rows(out, "C", band.inset(GAP, GAP), 14)
    return out, lay.Rect(0, 0, TW, TH), None


def _rgb(p):
    """straight RGB (0..1) of a premultiplied image."""
    return np.where(p[..., 3:4] > 0, p[..., :3] / np.maximum(p[..., 3:4], 1e-6), 0)


def _best(img, tmpl, mask, margin):
    """offset (dx, dy) of tmpl in img (both float32 RGB, img padded by margin on each side) that minimises the masked squared difference (cv2 TM_SQDIFF with mask), and that minimum per masked pixel and channel."""
    r = cv2.matchTemplate(img, tmpl, cv2.TM_SQDIFF, mask=np.repeat(mask[..., None], 3, axis=2))
    _, _, loc, _ = cv2.minMaxLoc(r)
    v = r[loc[1], loc[0]] / max(1.0, 3.0 * mask.sum())
    return loc[0] - margin, loc[1] - margin, float(v)


def compare_capture(out):
    cap = np.asarray(Image.open(EVERY_CAPTURE).convert("RGB"), dtype=np.float32) / 255.0
    ch, cw = cap.shape[:2]
    M = 40
    capp = cv2.copyMakeBorder(cap, M, M, M, M, cv2.BORDER_REPLICATE)
    K0 = 0.68
    base = sm.hud(sm.VIEW_EVERY, scale=K0, units_h=ch / 0.56, cards=False)
    scan = []
    for k in np.arange(0.560, 0.7001, 0.005):
        w, h = int(round(base.shape[1] * k / K0)), int(round(base.shape[0] * k / K0))
        r = cv2.resize(base.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA)
        r = r[:ch, :cw]
        mask = (r[..., 3] > 0.9).astype(np.float32)
        dx, dy, v = _best(capp, _rgb(r).astype(np.float32), mask, M)
        scan.append((v, round(float(k), 3), dx, dy))
    v, k, dx, dy = min(scan)
    ours = sm.hud(sm.VIEW_EVERY, scale=k, units_h=ch / k, cards=False)
    o = ours[:ch, :cw].astype(np.float32)
    mask = (o[..., 3] > 0.9).astype(np.float32)
    dx, dy, v = _best(capp, _rgb(o).astype(np.float32), mask, M)
    canvas = np.zeros((ch, cw, 4), np.float32)
    x0, y0 = dx, dy
    sx0, sy0 = max(0, -x0), max(0, -y0)
    ex, ey = min(o.shape[1], cw - x0), min(o.shape[0], ch - y0)
    canvas[y0 + sy0:y0 + ey, x0 + sx0:x0 + ex] = o[sy0:ey, sx0:ex]
    on_cap = canvas[..., :3] + cap * (1 - canvas[..., 3:4])
    m = canvas[..., 3] > 0.9
    diff = np.abs(_rgb(canvas) - cap).mean(axis=2)
    elements = []
    P = M + 12
    cape = cv2.copyMakeBorder(cap, P, P, P, P, cv2.BORDER_REPLICATE)
    for name, cx, cy, uw, uh in ELEMENTS:
        x, y = int(round((cx - uw / 2.0) * k)), int(round((cy - uh / 2.0) * k))
        w, h = int(round(uw * k)), int(round(uh * k))
        x, y, w, h = max(0, x), max(0, y), min(w, o.shape[1] - max(0, x)), min(h, o.shape[0] - max(0, y))
        t = o[y:y + h, x:x + w]
        em = (t[..., 3] > 0.9).astype(np.float32)
        S2 = 12
        win = cape[P + y + dy - S2:P + y + dy + h + S2, P + x + dx - S2:P + x + dx + w + S2]
        ex_, ey_, ev = _best(win, _rgb(t).astype(np.float32), em, S2)
        ed_ = np.abs(_rgb(t) - win[S2 + ey_:S2 + ey_ + h, S2 + ex_:S2 + ex_ + w])[em > 0].mean() * 255
        e0 = np.abs(_rgb(t) - win[S2:S2 + h, S2:S2 + w])[em > 0].mean() * 255
        elements.append(dict(name=name, rect_px=[x + dx, y + dy, w, h], residual_dx=int(ex_), residual_dy=int(ey_),
                             mad_at_global=round(float(e0), 1), mad_aligned=round(float(ed_), 1),
                             opaque_px=int(em.sum())))
    res = dict(capture=os.path.relpath(EVERY_CAPTURE, ROOT).replace("\\", "/"), capture_px=[cw, ch],
               scale_px_per_unit=k, canvas_units_wide=round(cw / k, 1), offset_px=[dx, dy],
               scale_scan=[dict(k=s[1], rms=round(float(np.sqrt(s[0])) * 255, 2)) for s in sorted(scan, key=lambda s: s[1])],
               mad_opaque=round(float(diff[m].mean() * 255), 1), opaque_px=int(m.sum()),
               within_16=round(float((diff[m] * 255 <= 16).mean()), 3), elements=elements)
    json.dump(res, open(os.path.join(out, "hud_compare.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    d = np.where(m[..., None], np.clip(diff[..., None] * 3, 0, 1).repeat(3, axis=2), 0.25)
    sep = np.ones((ch, 6, 3), np.float32) * 0.16
    strip = np.concatenate([cap, sep, on_cap, sep, d], axis=1)
    Image.fromarray(np.round(np.clip(strip, 0, 1) * 255).astype(np.uint8), "RGB").save(
        os.path.join(out, "hud_compare.png"))
    a = np.concatenate([strip, np.ones((strip.shape[0], strip.shape[1], 1), np.float32)], axis=2)
    return res, a


def zoom2(img, r):
    y0, y1 = int(max(0, r.y)), int(min(img.shape[0], r.y1))
    c = img[y0:y1]
    return np.repeat(np.repeat(c, 2, axis=0), 2, axis=1)


def main(argv):
    cap = argv[argv.index("--cap") + 1] if "--cap" in argv else ho.CAP
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    top, bot = ho.screens(os.path.join(cap, "sat1_win.png"))
    bands = ho.bands(top)
    panes = hud_panes()
    f = panes["main_left_underflame"]
    print("bands:", {k: (r.y, r.y1) for k, r in bands.items()})
    print("NLPP footer pane (underflame): y %.1f..%.1f, measured footer %d..%d" % (f.y, f.y1, bands["footer"].y,
                                                                                    bands["footer"].y1))
    shots = []
    for name, cap_t, fn in (("a_footer", "A EVERY の HUD 部品を NLPP のフッターに", lambda: variant_a(top, bands, panes)),
                            ("b_panel", "B NLPP の 5 枚目のパネル（スクール）", lambda: variant_b(top, bands)),
                            ("c_gap_footer", "C ヘッダー下にミッション行、フッターに目標",
                             lambda: variant_c(top, bands, panes))):
        img, zr, _ = fn()
        pair = gm.pair(img, bot)
        gm.save(pair, os.path.join(out, name + ".png"))
        if name == "c_gap_footer":
            z = np.concatenate([zoom2(img, lay.Rect(0, bands["gap"].y - 4, TW, bands["gap"].h + 8)),
                                np.ones((6, TW * 2, 4)),
                                zoom2(img, lay.Rect(0, bands["footer"].y - 4, TW, bands["footer"].h + 4))], axis=0)
        else:
            z = zoom2(img, lay.Rect(0, min(zr.y, bands["footer"].y) - 4, TW, TH))
        gm.save(z, os.path.join(out, name + "_zoom2.png"))
        shots.append((cap_t, pair))
    m = eg.cards()
    mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 0]
    deck = sorted(mine, key=lambda i: -es.card_attr_pct(m[i], 1))[:5]
    hud = sm.top_turn(m, deck)
    gm.save(hud, os.path.join(out, "hud_ours.png"))
    shots.append(("HUD（ページ2 → スクール）", hud))
    res, strip = compare_capture(out)
    print("HUD vs capture: scale %.3f px/unit, offset %s, mean |diff| %.1f over %d opaque px, %.1f %% within 16" % (
        res["scale_px_per_unit"], res["offset_px"], res["mad_opaque"], res["opaque_px"], 100 * res["within_16"]))
    for e in res["elements"]:
        print("  %-18s residual dx %3d dy %3d  |diff| %.1f -> %.1f" % (e["name"], e["residual_dx"], e["residual_dy"],
                                                                     e["mad_at_global"], e["mad_aligned"]))
    gm.contact(shots, os.path.join(out, "contact.png"))
    PLACED["bands"] = [dict(name=k, y=int(r.y), h=int(r.h)) for k, r in bands.items()]
    PLACED["nlpp_layout"] = [dict(name=k, x=round(float(r.x), 1), y=round(float(r.y), 1), w=float(r.w), h=float(r.h))
                             for k, r in panes.items() if k in ("main_left_underflame", "main_left_topflame",
                                                                 "main_left_seazon_autumn")]
    json.dump(PLACED, open(os.path.join(out, "placements.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for v in ("A", "B", "C"):
        for e in PLACED[v]:
            print("%s  %-40s x %6.1f y %6.1f w %6.1f h %5.1f  (%s)" % (v, e["name"], e["x"], e["y"], e["w"], e["h"],
                                                                     e["src"]))
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
