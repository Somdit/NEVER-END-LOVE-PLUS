# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The school strip during NLPP's 予定入力."""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hud_strip_m2h as h
import hud_strip_mock as hs
import hud_options_mock as ho
import school_mock as sm

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
TW, TH = h.TW, h.TH
OUT = os.path.join(local_paths.WORK, "plugin", "host_m2j")
GAP_BLOCK, GAP_ITEM = h.GAP_BLOCK, h.GAP_ITEM
RD = 38
LAB_H = 14
AP_LABEL = "行動"

MODES = [dict(key="rt", name="real time"), dict(key="skip", name="skip mode"), dict(key="friend", name="friends' part"),
         dict(key="retro", name="retrospect")]
ICON = {"rt": "main_left_real", "skip": "main_left_skip", "friend": "main_left_friend", "retro": "main_left_memory"}

def footer_boxes(pal):
    """every footer pane of manl_lyt_left_0 with its box (book view) and when NLPP shows it: 'ap' = real-time HUD, always."""
    _, rects, _ = h.footer_ap(sm.HUD["ap"], sm.HUD["ap_max"], pal)
    out = [(p[9:14], r["ink"], "ap") for p, r in sorted(rects.items())]
    pos, scale = pane_pos()
    hp = hs.hud_panes()

    def centred(pane, w, h_, cat, name=None):
        cx, cy = pos[pane]
        s = scale[pane]
        w, h_ = w * s, h_ * s
        out.append((name or pane[9:14], [int(round(cx - w / 2)), int(round(cy - h_ / 2)), int(round(cx + w / 2)),
                                         int(round(cy + h_ / 2))], cat))
    centred("manl_pos_btn20_0", 16, 16, "preview", "btn20 -/+")
    centred("manl_pos_app13_0", 12, 12, "preview", "app13 ▸")
    for p in ("manl_pos_btn12_0", "manl_pos_btn29_0", "manl_pos_btn30_0", "manl_pos_btn31_0", "manl_pos_btn32_0",
              "manl_pos_btn33_0"):
        centred(p, 16, 20, "preview")
    for tex, nm in (("main_left_icon_type", "app11 TYPE"), ("main_left_icon_feeling", "app04 FEELING"),
                    ("main_left_icon_manaka_feel00", "btn17"), ("main_left_icon_type00", "btn18"),
                    ("main_left_icon_spot", "app00 SPOT")):
        r = hp[tex]
        out.append((nm, [int(round(r.x)), int(round(r.y)), int(round(r.x + r.w)), int(round(r.y + r.h))], "home"))
    for p in ("manl_pos_btn34_0", "manl_pos_app12_0", "manl_pos_btn37_0", "manl_pos_btn21_0"):
        centred(p, 6, 6, "unknown")
    return out


def pane_pos():
    import struct
    files = h.nl.arc_files(h.CLOCK_ARC)
    b = files["manl_lyt_left_0.bclyt"]
    hud = h.nl.parse_bclyt(b)
    pos = {}
    for i, q in enumerate(hud):
        tx, ty = h.nl.abs_t(hud, i)
        pos[q["name"]] = (120 - ty, 200 - tx)
    scale = {}
    p = struct.unpack_from("<H", b, 6)[0]
    while p < len(b):
        sz = struct.unpack_from("<I", b, p + 4)[0]
        if b[p:p + 4] == b"pan1":
            scale[b[p + 12:p + 28].split(b"\0")[0].decode()] = struct.unpack_from("<2f", b, p + 60)[0]
        p += sz
    return pos, scale


SHOWN = {"rt": ("ap", "preview"), "skip": (), "friend": (), "retro": ()}
CAT_RGB = {"ap": (0.10, 0.45, 0.95), "preview": (0.95, 0.55, 0.05), "home": (0.55, 0.55, 0.55),
           "unknown": (0.70, 0.20, 0.70)}


def mode_frame(key, top, pal):
    """the mode's 予定入力 top screen as NLPP shows it."""
    f = top.copy()
    if key != "skip":
        r = hs.hud_panes()[ICON[key]]
        h.put(f, h.premul(h.ntex(ICON[key], h.CLOCK_ARC)), int(round(r.x)), int(round(r.y)))
    if key == "rt":
        f = h.compose(f, h.footer_ap(sm.HUD["ap"], sm.HUD["ap_max"], pal)[0])
    return f


def mark(img3, boxes, k=3, y0=0, cats=None):
    """outline NLPP's pane boxes on a k-times zoom (crop starting at row y0)."""
    im = Image.fromarray(np.round(np.clip(rgb_of(img3), 0, 1) * 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(im)
    f = h.font(11)
    for name, b, cat in boxes:
        if cats is not None and cat not in cats:
            continue
        c = tuple(int(v * 255) for v in CAT_RGB[cat])
        x0, y0b, x1, y1 = b[0] * k, (b[1] - y0) * k, b[2] * k - 1, (b[3] - y0) * k - 1
        if cat == "unknown":
            cx, cy = (x0 + x1) // 2, (y0b + y1) // 2
            d.line([cx - 6, cy, cx + 6, cy], fill=c, width=2)
            d.line([cx, cy - 6, cx, cy + 6], fill=c, width=2)
        else:
            d.rectangle([x0, y0b, x1, y1], outline=c, width=2 if cat in ("ap", "preview") else 1)
        d.text((x0 + 2, max(0, y0b - 12) if cat != "preview" else y1 + 1), name, font=f, fill=c)
    return im


def rgb_of(p):
    a = np.clip(p, 0, 1)
    return np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0)


G_RING = 10
G_BAR = 6
G_AP = 12
MARGIN = 6
ROW_GAP = 8


def strip(pal, D, ap=None, delta=0, played=None):
    """ring | two rows (L14 lettering, NLPP gauge with its 予想 segment) [| 行動 block]."""
    L = h.Layer("strip " + ("rt" if ap else "no-ap"))
    bx = h.band_box()
    cy2 = bx.y * 2 + bx.h
    rg, rmeta, badge = h.ring(RD, 2, 1, pal, lambda s: h.digit_sprites(s), h.BADGE, played)
    lab = {a: h.premul(h.ntex(h.ATTR_TEX[a], h.STAT_ARC)) for a, _, _, _ in D["targets"]}
    w_lab = max(h.width(i) for i in lab.values())
    apb = None
    if ap:
        cur, mx = ap
        after = min(cur + delta, mx)
        short = after < 0
        cur_img, cur_base = h.digit_sprites("%d" % cur, pal["up"] if short else pal["ap"])
        max_img, _ = h.F12.run("/%d" % mx, pal["ink"])
        label_img, _ = h.F12.run(AP_LABEL, pal["ink"])
        cost_img = h.F12.run("-%d" % (-delta), pal["up"] if short else pal["ink"])[0] if delta < 0 else None
        cost_w = max(h.width(h.F12.run("-%d" % c, pal["ink"])[0]) for c in (4, 10, 40))
        cur_w = max(h.width(h.digit_sprites("%d" % v)[0]) for v in range(mx + 1))
        row2_w = cur_w + AP_SLASH_GAP + h.width(max_img)
        row1_w = h.width(label_img) + GAP_ITEM + cost_w
        apb = dict(cur=cur, mx=mx, after=after, short=short, cur_img=cur_img, cur_base=cur_base, max_img=max_img,
                   label_img=label_img, cost_img=cost_img, w=max(row1_w, row2_w), cost_w=cost_w, cur_w=cur_w)
    fixed = RD + G_RING + w_lab + G_BAR + (G_AP + apb["w"] if apb else 0)
    gw = bx.w - 2 * MARGIN - fixed
    total = fixed + gw
    assert gw >= 40 and total <= bx.w, (gw, total, bx.w)
    x0 = bx.x + (bx.w - total) // 2
    rx, ry = x0, (cy2 - RD) // 2
    ringe = h.place_ring(L, rg, rmeta, rx, ry, RD)
    rows_x = rx + RD + G_RING
    top = (cy2 - (2 * LAB_H + ROW_GAP)) // 2
    base = [top + i * (LAB_H + ROW_GAP) + LAB_H - 1 for i in range(2)]
    gx = rows_x + w_lab + G_BAR
    for i, (a, v, g, p) in enumerate(D["targets"]):
        B = base[i]
        e = L.add(lab[a], rows_x, B - LAB_H + 1, h.ATTR_NAME[a], "lettering", [rows_x, B - LAB_H + 1, w_lab, LAB_H],
                  [0, 2], B, "NLPP lettering 32x14", h.ATTR_TEX[a])
        e["glyph_h"] = e["ink"][3] - e["ink"][1]
        gimg, gmeta = h.nlpp_gauge(gw, v / float(g), p / float(g), pal["bar%d" % a], pal["rise%d" % a])
        gy = B - LAB_H + 1 + (LAB_H - gimg.shape[0]) // 2
        e = L.add(gimg, gx, gy, "gauge %s" % h.ATTR_NAME[a], "gauge", [gx, gy, gw, gimg.shape[0]], None,
                  src="stat_obj_wakuubase + stat_obj_gage")
        e["gauge"] = gmeta
    meta = dict(group_x=[x0, x0 + total], ring=[rx, ry, RD], baselines=base, gauge_w=gw,
                margins=[x0 - bx.x, bx.x1 - (x0 + total)], row_gap=ROW_GAP,
                gaps=dict(ring_lettering=G_RING, lettering_bar=G_BAR, bar_ap=G_AP if apb else None),
                widths=dict(ring=RD, lettering=w_lab, bar=gw, ap_block=apb["w"] if apb else 0), band=list(map(float, bx)))
    if apb:
        ax = x0 + total - apb["w"]
        li = apb["label_img"]
        lbb = h.ink_box(li)
        e = L.add(li, ax - lbb[0], base[0] - h.F12.baseline, AP_LABEL, "text", [ax, base[0] - 12, apb["w"], 13], [0, 2],
                  base[0], "FNTB 12x13", "OURS compact label of NLPP's 行動ポイント")
        e["glyph_h"] = min(i[4] - i[2] for i in h.F12.run(AP_LABEL, pal["ink"])[1])
        if apb["cost_img"] is not None:
            ci = apb["cost_img"]
            cb = h.ink_box(ci)
            e = L.add(ci, ax + apb["w"] - cb[2], base[0] - h.F12.baseline, "cost %d" % (-delta), "text",
                      [ax + apb["w"] - apb["cost_w"], base[0] - 12, apb["cost_w"], 13], [2, 2], base[0], "FNTB 12x13",
                      "the plan's committed cost less its live cost")
            e["glyph_h"] = 9
        ci, cbase = apb["cur_img"], apb["cur_base"]
        cbb = h.ink_box(ci)
        e = L.add(ci, ax + apb["cur_w"] - cbb[2], base[1] - cbase, "AP %d" % apb["cur"], "digits",
                  [ax, base[1] - 14, apb["cur_w"], 15], [2, 2], base[1], "main_left_tex_N 1:1 (D15)",
                  "ActionPoint_Get, #4898D6 as NLPP's btn13/14 (their blue animations)")
        e["glyph_h"] = cbb[3] - cbb[1]
        mi = apb["max_img"]
        mb = h.ink_box(mi)
        mx0 = ax + apb["cur_w"] + AP_SLASH_GAP
        e = L.add(mi, mx0 - mb[0], base[1] - h.F12.baseline, "/%d" % apb["mx"], "text", [mx0, base[1] - 12, h.width(mi), 13],
                  [0, 2], base[1], "FNTB 12x13", "ActionPoint max")
        e["glyph_h"] = 9
        meta["ap"] = dict(current=apb["cur"], max=apb["mx"], delta=delta, after=apb["after"], short=apb["short"],
                          block_x=[ax, ax + apb["w"]], cost_w_reserved=apb["cost_w"])
    h.place_badge(L, ringe, badge)
    L.meta = meta
    return L


AP_SLASH_GAP = None


def in_band(L):
    bx = h.band_box()
    return [e["text"] for e in L.els if e["ink"] and (e["ink"][0] < bx.x or e["ink"][2] > bx.x1 or e["ink"][1] < bx.y
                                                      or e["ink"][3] > bx.y1)]


def budget(D, pal):
    """the bar's room in each mode (equal for both targets)."""
    return dict(rt=strip(pal, D, ap=(sm.HUD["ap"], sm.HUD["ap_max"]), delta=-10).meta["widths"],
                no_ap=strip(pal, D).meta["widths"], band_w=h.band_box().w)


def main(argv):
    global AP_SLASH_GAP
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    top, _ = ho.screens(h.CAP_SKIP)
    pal, src = h.palette()
    D = h.data()
    _, rects, _ = h.footer_ap(sm.HUD["ap"], sm.HUD["ap_max"], pal)
    AP_SLASH_GAP = rects["manl_pos_app07_0"]["ink"][0] - rects["manl_pos_btn14_0"]["ink"][2]
    boxes = footer_boxes(pal)
    bx = h.band_box()
    y0 = int(bx.y) - 20
    k = 3
    frames = {m["key"]: mode_frame(m["key"], top, pal) for m in MODES}
    occ = {}
    for m in MODES:
        z = h.zoom(frames[m["key"]], y0, TH, k)
        im = mark(z, boxes, k, y0, cats=SHOWN[m["key"]])
        im.save(os.path.join(out, "occupancy_%s.png" % m["key"]))
        occ[m["key"]] = im
    allm = mark(h.zoom(frames["rt"], y0, TH, k), boxes, k, y0)
    allm.save(os.path.join(out, "occupancy_all_panes.png"))
    states = [("rt_idle", "rt", dict(ap=(sm.HUD["ap"], sm.HUD["ap_max"]), delta=0)),
              ("rt_cost", "rt", dict(ap=(sm.HUD["ap"], sm.HUD["ap_max"]), delta=-4)),
              ("rt_short", "rt", dict(ap=(3, sm.HUD["ap_max"]), delta=-4)),
              ("skip", "skip", dict(ap=None)),
              ("friend", "friend", dict(ap=None)),
              ("retro", "retro", dict(ap=None))]
    shots, audits = {}, {}
    for key, mode, kw in states:
        L = strip(pal, D, **kw)
        base = mode_frame(mode, top, pal) if mode != "rt" else frames["skip"].copy()
        if mode == "rt":
            r = hs.hud_panes()[ICON["rt"]]
            h.put(base, h.premul(h.ntex(ICON["rt"], h.CLOCK_ARC)), int(round(r.x)), int(round(r.y)))
        img = h.compose(base, L.img)
        A = h.audit(L, ())
        A["would_collide_if_nlpp_ap_shown"] = sorted(set(
            n for e in L.els if e["ink"] for n, b, c in boxes if c in ("ap", "preview") and mode == "rt"
            and min(e["ink"][2], b[2]) > max(e["ink"][0], b[0]) and min(e["ink"][3], b[3]) > max(e["ink"][1], b[1])))
        A["outside_band"] = in_band(L)
        A["badge_sweep"] = h.badge_sweep(lambda pl, kw=kw: strip(pal, D, played=pl, **kw))
        audits[key] = dict(A, meta=L.meta)
        h.save_rgb(img, os.path.join(out, "strip_%s_1x.png" % key))
        z = h.zoom(img, y0, TH, k)
        h.save_rgb(z, os.path.join(out, "strip_%s_3x.png" % key))
        shots[key] = (img, z)
    rows = []
    cap = {m["key"]: m for m in MODES}
    for key, mode, _ in states:
        m = cap[mode]
        o = np.asarray(occ[mode]).astype(np.float64) / 255.0
        o4 = np.concatenate([o, np.ones(o.shape[:2] + (1,))], axis=2)
        lbl = {"rt_idle": "plan unchanged", "rt_cost": "plan costs 4 more",
               "rt_short": "3 points left, plan costs 4: short"}.get(key, "")
        rows.append(("%s - %s%s" % (m["name"], key, (" (" + lbl + ")") if lbl else ""),
                     [("NLPP's footer panes in this mode (3x)", o4), ("strip 1x", shots[key][0]),
                      ("strip 3x", shots[key][1])]))
    h.contact(rows, os.path.join(out, "contact.png"))
    meas = dict(
        modes=MODES,
        budget_rt=budget(D, pal), ap_slash_gap=AP_SLASH_GAP,
        footer_panes=[dict(name=n, box=b, shown=c) for n, b, c in boxes],
        palette={kk: h.hexc(v) for kk, v in pal.items()}, data=D)
    json.dump(audits, open(os.path.join(out, "audit.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1,
              default=lambda o: o.item() if isinstance(o, np.generic) else str(o))
    json.dump(meas, open(os.path.join(out, "measurements.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1,
              default=lambda o: o.item() if isinstance(o, np.generic) else str(o))
    for kk, A in audits.items():
        ov = [(e["text"], e["overlaps"]) for e in A["elements"] if e["overlaps"]]
        off = [(e["text"], e["dx"], e["dy"]) for e in A["elements"] if e["dx"] not in (None, 0, 0.0) or e["dy"] not in (None, 0, 0.0)]
        print(kk, "meta", A["meta"]["widths"], "gauge", A["meta"]["gauge_w"], "margins", A["meta"]["margins"],
              "baselines", sorted(int(b) for b in A["baselines"]), "min glyph", A["min_glyph_h"])
        print("   overlaps", ov, "offsets", off, "outside", A["outside_band"],
              "badge hits", [s["hits"] for s in A["badge_sweep"] if s.get("hits")],
              "would collide", A["would_collide_if_nlpp_ap_shown"])
        print("   gaps", sorted(set(g for _, _, g in A["neighbour_gaps"])))
    print("budget", meas["budget_rt"], "slash gap", AP_SLASH_GAP)
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
