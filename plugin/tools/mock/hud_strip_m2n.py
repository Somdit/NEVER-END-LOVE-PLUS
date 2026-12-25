# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The school strip during NLPP's 予定入力."""
import json
import math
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
import hud_strip_m2l as l9
import hud_strip_m2m as m10
import school_mock as sm
import growth_mock as gm

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
TW, TH = h.TW, h.TH
OUT = os.path.join(local_paths.WORK, "plugin", "host_m2n")
LAY = "m60"
RING = m10.RING
SS = 4
LEGIBLE = 8
EVERY_RING = sm.SCENE + "/SchoolHeader/RestTurnIndicator"
CAP_REF = os.path.join(local_paths.WORK, "every_ref", "user_school", "every_school_hud_ref.png")
CAP_PX_PER_UNIT = 0.640
CAP_BADGE_BOX = (40, 15, 85, 45)

VARIANTS = [("m60", "round 10 as approved: 11 px badge, moved along its radius until it clears"),
            ("a", "EVERY's ratios at 34 px, centre on the band's centreline"),
            ("b", "smallest legible badge, centre on the band's centreline, never moved"),
            ("c1", "OURS: no badge, the letter in the face right of the turns"),
            ("c2", "OURS: no badge, the next-turn segment across the ring in the rank colour")]


def radial(name):
    """a square sprite's mean alpha per 1-unit annulus (its own texels are its units: each sprite here is drawn 1:1 in its rect)."""
    im, _ = gm._sprite(name)
    a = np.asarray(im, np.float64)[..., 3] / 255.0
    n = a.shape[0]
    yy, xx = np.mgrid[0:n, 0:n]
    r = np.hypot(xx + 0.5 - n / 2.0, yy + 0.5 - n / 2.0)
    k = np.floor(r).astype(int)
    prof = np.array([a[k == i].mean() if (k == i).any() else 0.0 for i in range(int(n / 2.0) + 1)])
    return n, a, prof


def every_measure():
    roots = gm.gc.L().load("level4")
    head, _, rest = EVERY_RING.partition("/")
    root = next(r for r in roots if r.name == head).find(rest)
    nodes = {p.split("/", 1)[1] if "/" in p else p: n for p, n in root.walk()}
    size = lambda p: nodes[p].rt["size"][0]
    bg, bar, rank = size("Background"), size("Background/Gauges/Gauge_S"), size("MovingRank")
    assert nodes["Background"].image["sprite"] == "school_time_gauge_bg"
    assert nodes["Background/Gauges/Gauge_S"].image["sprite"] == "school_time_bar"
    assert nodes["MovingRank"].image["sprite"] == "icon_school_time_rank_bg"
    n, _a, prof = radial("school_time_bar")
    assert n == bar, "school_time_bar is drawn 1:1 in Gauge_*"
    on = np.where(prof > 0.01)[0]
    stroke = float(prof.sum())
    centre = float((prof[on] * (on + 0.5)).sum() / prof[on].sum())
    n2, a2, _ = radial("icon_school_time_rank_bg")
    assert n2 == rank
    disc = 2 * math.sqrt((a2 > 0.5).sum() / math.pi)
    sc = 4.0
    st = sm.ring_state(12, 0)
    texts = st.pop("texts")
    img, rc = gm.prefab("level4", path=EVERY_RING, scale=sc, pad=int(20 * sc), exact=True, min_px=1,
                        active={"RestTurnText": False, "RestTurnIndicator/Background": False}, texts=texts,
                        rects=["MovingRank"], **st)
    b = rc["MovingRank"]
    sub = img[int(b.y):int(b.y1), int(b.x):int(b.x1)]
    al = sub[..., 3]
    rgb = sub[..., :3] / np.maximum(al[..., None], 1e-6)
    ys, xs = np.where((al > 0.5) & (rgb.min(axis=2) > 0.6))
    letter_h, letter_w = (ys.max() - ys.min() + 1) / sc, (xs.max() - xs.min() + 1) / sc
    cap = np.asarray(Image.open(CAP_REF).convert("RGB"), np.int32)
    x0, y0, x1, y1 = CAP_BADGE_BOX
    c = cap[y0:y1, x0:x1]
    pink = (c[..., 0] > 180) & (c[..., 1] < 100) & (c[..., 2] > 60)
    py, px = np.where(pink)
    inside = np.zeros(pink.shape, bool)
    for y in set(py.tolist()):
        xs_ = px[py == y]
        inside[y, xs_.min() + 1:xs_.max()] = True
    wy, wx = np.where(inside & (c[..., 1] > 140))
    cap_m = dict(badge_px=[int(px.max() - px.min() + 1), int(py.max() - py.min() + 1)],
                 letter_px=[int(wx.max() - wx.min() + 1), int(wy.max() - wy.min() + 1)],
                 letter_rows=[int(wy.min() + y0), int(wy.max() + y0)])
    cap_m["letter_h_units"] = round(cap_m["letter_px"][1] / CAP_PX_PER_UNIT, 1)
    cap_m["badge_units"] = [round(v / CAP_PX_PER_UNIT, 1) for v in cap_m["badge_px"]]
    R = bg / 2.0
    radius = sm.RING_RADIUS
    out = dict(units=dict(ring_outer_d=bg, bar_sprite_d=bar, stroke=round(stroke, 2),
                          stroke_inner_outer=[round(centre - stroke / 2, 2), round(centre + stroke / 2, 2)],
                          stroke_centre_r=round(centre, 2), badge_rect=rank, badge_disc_d=round(disc, 2),
                          badge_centre_r=radius, badge_off_centreline=round(radius - centre, 2),
                          letter_h=letter_h, letter_w=letter_w, tmp_size=nodes["MovingRank/RankText"].tmp["size"]),
               capture=cap_m)
    out["ratios"] = dict(stroke_per_d=round(stroke / bg, 4), stroke_centre_per_R=round(centre / R, 4),
                         badge_per_d=round(disc / bg, 4), letter_per_d=round(letter_h / bg, 4),
                         letter_per_badge=round(letter_h / disc, 3), badge_centre_per_R=round(radius / R, 4),
                         badge_off_centreline_per_d=round((radius - centre) / bg, 4))
    out["at_34px"] = {kk: round(v * RING, 2) for kk, v in dict(
        stroke=stroke / bg, stroke_centre_r=centre / bg, badge_d=disc / bg, letter_h=letter_h / bg,
        badge_centre_r=radius / bg, badge_off_centreline=(radius - centre) / bg).items()}
    return out


def letter_disc(pal):
    """the FNTB 12 rank letters' ink and the smallest disc (centred on the ink box) holding every ink pixel's corners."""
    out = {}
    for r in "SABC":
        img, _ = h.F12.run(r, pal["white"])
        b = h.ink_box(img)
        ys, xs = np.where(img[b[1]:b[3], b[0]:b[2], 3] > 0.3)
        cx, cy = (b[2] - b[0]) / 2.0, (b[3] - b[1]) / 2.0
        d = max(math.hypot(max(abs(x - cx), abs(x + 1 - cx)), max(abs(y - cy), abs(y + 1 - cy))) for y, x in zip(ys, xs))
        out[r] = dict(w=b[2] - b[0], h=b[3] - b[1], min_disc=round(2 * d, 2))
    return out


def ours_measure(meta, disc_d, letters):
    rr = meta["radii"]
    D = meta["D"]
    stroke = rr["band_out"] - rr["band_in"]
    centre = (rr["band_out"] + rr["band_in"]) / 2.0
    lh = max(v["h"] for v in letters.values())
    return dict(px=dict(ring_outer_d=D, radii=rr, stroke=stroke, stroke_centre_r=centre, badge_disc_d=disc_d,
                        badge_centre_r_nominal=meta["badge_r"], letter_h=lh),
                ratios=dict(stroke_per_d=round(stroke / float(D), 4), stroke_centre_per_R=round(centre / (D / 2.0), 4),
                            badge_per_d=round(disc_d / float(D), 4), letter_per_d=round(lh / float(D), 4),
                            letter_per_badge=round(lh / float(disc_d), 3)))


def disc_img(n, cx, cy, d, rgb):
    """an n x n premultiplied image with a disc of diameter d centred on (cx, cy), SSx coverage."""
    m = n * SS
    yy, xx = np.mgrid[0:m, 0:m]
    a = (np.hypot((xx + 0.5) / SS - cx, (yy + 0.5) / SS - cy) <= d / 2.0).astype(np.float64)
    a = cv2.resize(a, (n, n), interpolation=cv2.INTER_AREA)
    out = np.zeros((n, n, 4))
    out[..., :3] = np.array(rgb)[None, None] * a[..., None]
    out[..., 3] = a
    return out


def badge_img(cx, cy, spec, rank, pal):
    """the badge with its disc's centre on (cx, cy) (strip px, float): the disc in the rank's band colour."""
    d = spec["disc"]
    n = int(math.ceil(d)) + 4
    ox, oy = int(math.floor(cx - n / 2.0)), int(math.floor(cy - n / 2.0))
    out = disc_img(n, cx - ox, cy - oy, d, pal["rank_" + rank])
    letter, _ = h.F12.run(rank, pal["white"])
    lb = h.ink_box(letter)
    glyph = letter[lb[1]:lb[3], lb[0]:lb[2]]
    if spec["letter_h"] is None:
        lx = int(round(cx - ox - glyph.shape[1] / 2.0))
        ly = int(round(cy - oy - glyph.shape[0] / 2.0))
        h.put(out, glyph, lx, ly)
        info = dict(letter_rows=glyph.shape[0], letter_off=[round(lx + glyph.shape[1] / 2.0 - (cx - ox), 2),
                                                            round(ly + glyph.shape[0] / 2.0 - (cy - oy), 2)])
    else:
        s = spec["letter_h"] / float(glyph.shape[0])
        big = np.repeat(np.repeat(glyph, SS, axis=0), SS, axis=1)
        w2, h2 = max(1, int(round(glyph.shape[1] * s * SS))), max(1, int(round(glyph.shape[0] * s * SS)))
        g = cv2.resize(big, (w2, h2), interpolation=cv2.INTER_AREA)
        canvas = np.zeros((n * SS, n * SS, 4))
        h.put(canvas, g, int(round((cx - ox) * SS - w2 / 2.0)), int(round((cy - oy) * SS - h2 / 2.0)))
        small = cv2.resize(canvas, (n, n), interpolation=cv2.INTER_AREA)
        h.put(out, small, 0, 0)
        info = dict(letter_rows=round(h2 / float(SS), 2), letter_scale=round(s, 3))
    return out, ox, oy, info


def ring_state(played):
    T = sm.MOCK["budget"]
    st = sm.ring_state(T, sm.MOCK["played"] if played is None else played)
    return T, st["texts"]["MovingRank/RankText"], st["values"]["RestTurnPane/SpriteValueIndicator"]


def make_ring(var, specs, store):
    def fn(pal, played):
        T, rank, rest = ring_state(played)
        digits = k8.ring_digits(pal)
        face_fn = digits
        if var == "c1" and rank:
            def face_fn(s):
                dimg, base = digits(s)
                lt, _ = h.F12.run(rank, pal["ink"])
                db, lb = h.ink_box(dimg), h.ink_box(lt)
                ly = base - h.F12.baseline
                out = np.zeros((max(dimg.shape[0], ly + lt.shape[0]), db[2] + h.DIGIT_GAP + lb[2] - lb[0], 4))
                h.put(out, dimg, 0, 0)
                h.put(out, lt, db[2] + h.DIGIT_GAP - lb[0], ly)
                return out, base
        rg, meta, badge = h.ring(RING, 2, 1, pal, face_fn, h.BADGE, played)
        assert meta["rank"] == rank and meta["rest"] == rest
        meta["face_fit"] = face_fit(meta, face_fn(str(rest))[0])
        if var == "c2" and rank:
            meta["segment"] = paint_segment(rg, meta, T, rank, pal)
        store["ring"] = rg
        if var == "m60":
            return rg, meta, badge
        spec = specs.get(var)
        return rg, meta, (dict(spec, rank=rank) if (spec and rank) else None)
    return fn


def face_fit(meta, face):
    """how far the face's ink (turns, and c1's letter) reaches from the ring's centre against the white face's radius: max over ink pixels' corners."""
    R = meta["radii"]["outer"]
    d = meta["digits_ink"]
    b = h.ink_box(face)
    ys, xs = np.where(face[b[1]:b[3], b[0]:b[2], 3] > 0.3)
    x0, y0 = d[0] - R, d[1] - R
    far = max(math.hypot(max(abs(x0 + x), abs(x0 + x + 1)), max(abs(y0 + y), abs(y0 + y + 1))) for y, x in zip(ys, xs))
    chord = 2 * math.sqrt(max(0.0, meta["radii"]["face"] ** 2 - ((d[3] - d[1]) / 2.0) ** 2))
    return dict(ink_w=d[2] - d[0], ink_h=d[3] - d[1], reach=round(far, 2), face_r=meta["radii"]["face"],
                overflow=round(max(0.0, far - meta["radii"]["face"]), 2), chord_at_ink_rows=round(chord, 1))


def paint_segment(rg, meta, T, rank, pal):
    D = meta["D"]
    rr = meta["radii"]
    ratio = meta["ratio"]
    n = D * SS
    yy, xx = np.mgrid[0:n, 0:n]
    dx, dy = (xx + 0.5) / SS - D / 2.0, (yy + 0.5) / SS - D / 2.0
    r = np.hypot(dx, dy)
    f = (np.arctan2(-dx, -dy) / (2 * math.pi)) % 1.0
    lo = ratio - 1.0 / T
    m = ((r >= rr["face"]) & (r < rr["rim_in"]) & (f >= lo - 1e-9) & (f < ratio - 1e-9)).astype(np.float64)
    if ratio >= 1.0:
        m = ((r >= rr["face"]) & (r < rr["rim_in"]) & (f >= lo - 1e-9)).astype(np.float64)
    a = cv2.resize(m, (D, D), interpolation=cv2.INTER_AREA)
    sub = rg[4:4 + D, 4:4 + D]
    col = np.array(pal["rank_" + rank])
    sub[..., :3] = sub[..., :3] * (1 - a[..., None]) + col[None, None] * a[..., None]
    mid = (lo + ratio) / 2.0
    top = [g for g in ("Gauge_C", "Gauge_B", "Gauge_A", "Gauge_S") if meta["fills"][g] > mid][0]
    assert top[-1] == rank, (top, rank, mid)
    return dict(arc=[round(lo, 4), round(ratio, 4)], degrees=round(360.0 / T, 1),
                arc_px_at_band_centre=round(2 * math.pi * (rr["band_out"] + rr["band_in"]) / 2.0 / T, 2),
                rows_r=[rr["face"], rr["rim_in"]])


def place_centre(pal, store):
    """badge_fn: the disc's centre exactly on the band's centreline at the ring's end (EVERY's SetRankIcon: radius fixed, angle 2 pi ratio from the top, counter-clockwise)."""
    def fn(L, ringe, spec):
        if spec is None:
            return
        m = ringe["ring"]
        x, y = ringe["container"][0], ringe["container"][1]
        R = m["radii"]["outer"]
        r = (m["radii"]["band_out"] + m["radii"]["band_in"]) / 2.0
        cx, cy = x + R - r * math.sin(m["angle"]), y + R - r * math.cos(m["angle"])
        img, ox, oy, info = badge_img(cx, cy, spec, spec["rank"], pal)
        e = L.add(img, ox, oy, "badge " + spec["rank"], "badge", src="MovingRank restyled (round 11)")
        e["glyph_h"] = info["letter_rows"]
        e["badge"] = dict(info, centre=[round(cx, 3), round(cy, 3)], radius=r, disc=spec["disc"])
        ringe["badge_px"] = e["ink"]
        ringe["badge_radius"] = r
        store["badge"] = (img, ox, oy)
    return fn


def place_round10(store):
    def fn(L, ringe, badge):
        h.place_badge(L, ringe, badge)
        if badge is not None:
            store["badge"] = (badge, ringe["badge_px"][0], ringe["badge_px"][1])
    return fn


def digits_mask(L, store):
    """the turns' ink in strip px: the ring image's pixels inside the digits' ink box that are darker than the white face (the box holds nothing else)."""
    ringe = next(e for e in L.els if e["kind"] == "ring")
    x, y = int(ringe["container"][0]), int(ringe["container"][1])
    d = ringe["ring"]["digits_ink"]
    sub = store["ring"][4 + d[1]:4 + d[3], 4 + d[0]:4 + d[2]]
    m = np.zeros((TH, TW), bool)
    m[y + d[1]:y + d[3], x + d[0]:x + d[2]] = sub[..., :3].sum(axis=2) < 1.5 * sub[..., 3]
    return m


def check(L, store):
    """the badge against the turns' digits (pixel ink, alpha > 0.25: the gap between the nearest ink pixels, 0 = touching), the other elements' ink boxes (1 px) and the banner."""
    ringe = next(e for e in L.els if e["kind"] == "ring")
    out = dict(rest=ringe["ring"]["rest"], rank=ringe["ring"]["rank"], face_fit=ringe["ring"]["face_fit"])
    if "segment" in ringe["ring"]:
        out["segment"] = ringe["ring"]["segment"]
    be = next((e for e in L.els if e["kind"] == "badge"), None)
    if be is None:
        out["badge"] = None
        return out
    img, bx0, by0 = store["badge"]
    a = img[..., 3] > 0.25
    bm = np.zeros((TH, TW), bool)
    bm[by0:by0 + a.shape[0], bx0:bx0 + a.shape[1]] = a
    dm = digits_mask(L, store)
    dist = cv2.distanceTransform((~dm).astype(np.uint8), cv2.DIST_L2, 5)
    gap = float(dist[bm].min()) - 1.0
    bx = k8.banner()
    b = be["ink"]
    hits = [e["text"] for e in L.els if e["kind"] not in ("ring", "badge") and e["ink"]
            and min(b[2] + 1, e["ink"][2]) - max(b[0] - 1, e["ink"][0]) > 0
            and min(b[3] + 1, e["ink"][3]) - max(b[1] - 1, e["ink"][1]) > 0]
    out.update(badge=b, centre=be.get("badge", {}).get("centre"), radius=ringe.get("badge_radius"),
               digits_gap=round(gap, 2), digits_overlap_px=int((bm & dm).sum()), hits=hits,
               outside_banner=bool(b[1] < bx.y or b[3] > bx.y1 or b[0] < bx.x or b[2] > bx.x1),
               collides=bool(gap < 1.0 or hits))
    return out


def render(var, pal, D, room, specs, kw, played=None):
    store = {}
    badge_fn = place_round10(store) if var == "m60" else place_centre(pal, store)
    L = m10.strip(LAY, pal, D, room, played=played, ring_fn=make_ring(var, specs, store), badge_fn=badge_fn, **kw)
    return L, store


def tile_caption(c):
    if c["badge"] is None:
        s = "%d left  %s" % (c["rest"], c["rank"] or "-")
        if c["face_fit"]["overflow"] > 0:
            s += "  face +%.1f" % c["face_fit"]["overflow"]
        return s, c["face_fit"]["overflow"] > 0
    return ("%d left  %s  gap %.1f%s" % (c["rest"], c["rank"], c["digits_gap"], "  HIT" if c["collides"] else "")), c["collides"]


def to_pil(p):
    a = np.clip(p, 0, 1)
    rgb = np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0)
    return Image.fromarray(np.round(rgb * 255).astype(np.uint8), "RGB")


def sweep_sheet(title, rows, path, k=4):
    """rows: (caption, [(tile image premultiplied, caption, flagged)]) -> one sheet."""
    pad, f = 8, h.font(13)
    blocks = []
    for cap, tiles in rows:
        blocks.append((cap, [(to_pil(t), c, bad) for t, c, bad in tiles]))
    per = 14
    tw = max(t.width for _, ts in blocks for t, _, _ in ts)
    th = max(t.height for _, ts in blocks for t, _, _ in ts)
    W = pad + per * (tw + pad)
    H = 30
    for _, ts in blocks:
        H += 24 + ((len(ts) + per - 1) // per) * (th + 22 + pad)
    sheet = Image.new("RGB", (W, H), (36, 36, 40))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 6), title, font=h.font(16), fill=(240, 240, 240))
    y = 30
    for cap, ts in blocks:
        d.text((pad, y), cap, font=h.font(14), fill=(220, 220, 225))
        y += 24
        for i, (t, c, bad) in enumerate(ts):
            x = pad + (i % per) * (tw + pad)
            yy = y + (i // per) * (th + 22 + pad)
            d.text((x, yy), c, font=f, fill=(255, 110, 110) if bad else (200, 200, 210))
            sheet.paste(t, (x, yy + 18))
            if bad:
                d.rectangle([x - 1, yy + 17, x + t.width, yy + 18 + t.height], outline=(255, 70, 70))
        y += ((len(ts) + per - 1) // per) * (th + 22 + pad)
    sheet.save(path)


def every_ref():
    cap = np.asarray(Image.open(CAP_REF).convert("RGB"), np.float64) / 255.0
    c = cap[0:110, 0:110]
    c = np.concatenate([c, np.ones(c.shape[:2] + (1,))], axis=2)
    st = sm.ring_state(12, 0)
    texts = st.pop("texts")
    img = gm.prefab("level4", path=EVERY_RING, scale=RING / 161.0, pad=6, exact=True, min_px=1,
                    active={"RestTurnText": False}, texts=texts, **st)
    bg = np.ones(img.shape[:2] + (4,))
    bg[..., :3] = 0.85
    out = bg * (1 - img[..., 3:4]) + img
    z1 = np.repeat(np.repeat(c, 3, axis=0), 3, axis=1)
    z2 = np.repeat(np.repeat(out, 6, axis=0), 6, axis=1)
    return [("EVERY capture (12 left, S at the top), 3x", z1), ("EVERY's prefab at 34 px (scale 34/161), 6x", z2)]


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    pal, _src = h.palette()
    D = h.data()
    room = l9.line_room(pal)
    _cap, base, _mask, _fit = l9.base_frame(pal)
    bx = k8.banner()
    ev = every_measure()
    letters = letter_disc(pal)
    _rg, meta0, _b = h.ring(RING, 2, 1, pal, k8.ring_digits(pal), h.BADGE, 0)
    ours = ours_measure(meta0, h.BADGE, letters)
    b_disc = int(math.ceil(max(v["min_disc"] for v in letters.values())))
    specs = {"a": dict(disc=ev["at_34px"]["badge_d"], letter_h=ev["at_34px"]["letter_h"]),
             "b": dict(disc=float(b_disc), letter_h=None)}
    legible = dict(every_letter_at_34=ev["at_34px"]["letter_h"], floor=LEGIBLE,
                   a_legible=bool(ev["at_34px"]["letter_h"] >= LEGIBLE),
                   fntb12_letters=letters, b_disc=b_disc,
                   b_disc_per_d=round(b_disc / float(RING), 4),
                   ring_d_for_b_at_every_ratio=round(b_disc / ev["ratios"]["badge_per_d"], 1),
                   ring_d_for_8px_letter_at_every_ratio=round(LEGIBLE / ev["ratios"]["letter_per_d"], 1))
    idle_kw = dict(l9.STATES[0][1])
    wide_kw = dict(l9.STATES[-1][1])
    wide_T, _p0 = wide_kw.pop("budget"), wide_kw.pop("played")
    y0 = int(bx.y) - 8
    audits, contact_rows = {}, []
    refs = every_ref()
    h.save_rgb(refs[0][1], os.path.join(out, "every_capture_3x.png"))
    h.save_rgb(refs[1][1], os.path.join(out, "every_prefab_34px_6x.png"))
    contact_rows.append(("EVERY: the capture's ring and EVERY's own prefab scaled to our 34 px", refs))
    for var, vcap in VARIANTS:
        L, store = render(var, pal, D, room, specs, idle_kw)
        A = h.audit(L, ())
        A["outside_band"] = j.in_band(L)
        A["rules"] = m10.checks(L)
        A["idle"] = check(L, store)
        img = h.compose(base, L.img)
        h.save_rgb(img, os.path.join(out, "%s_idle_1x.png" % var))
        z3 = h.zoom(img, y0, TH, 3)
        h.save_rgb(z3, os.path.join(out, "%s_idle_3x.png" % var))
        crop = img[int(bx.y) - 2:TH, 0:54]
        z6 = np.repeat(np.repeat(crop, 6, axis=0), 6, axis=1)
        h.save_rgb(z6, os.path.join(out, "%s_ring_6x.png" % var))
        sweeps, rows, week = {}, [], None
        for name, T, kw in (("week 12", None, idle_kw), ("widest 28", wide_T, wide_kw)):
            tiles, res = [], []
            with k8.Budget(T):
                for p in range(sm.MOCK["budget"]):
                    Lp, sp = render(var, pal, D, room, specs, kw, played=p)
                    c = check(Lp, sp)
                    c["played"] = p
                    c["outside_band"] = j.in_band(Lp)
                    res.append(c)
                    im = h.compose(base, Lp.img)[int(bx.y) - 2:TH, 0:54]
                    cap, bad = tile_caption(c)
                    tiles.append((np.repeat(np.repeat(im, 4, axis=0), 4, axis=1), cap, bad or bool(c["outside_band"])))
            sweeps[name] = res
            week = week if week is not None else np.concatenate([t for t, _, _ in tiles], axis=1)
            rows.append(("%s (%d states)" % (name, len(res)), tiles))
        sweep_sheet("(%s) %s: every state of the week, 4x" % (var, vcap), rows, os.path.join(out, "%s_week_sweep.png" % var))
        A["sweep"] = sweeps
        audits[var] = dict(A, meta=L.meta)
        n_bad = sum(1 for s in sweeps.values() for c in s if (c["badge"] and c["collides"]) or c["outside_band"]
                    or (c["badge"] is None and c["face_fit"]["overflow"] > 0))
        contact_rows.append(("(%s) %s  |  states with a hit / overflow: %d of %d" % (
            var, vcap, n_bad, sum(len(s) for s in sweeps.values())),
            [("idle 3x", z3), ("ring 6x", z6)]))
        contact_rows.append(("(%s) the week of 12, 4x" % var, [("", week)]))
    h.contact(contact_rows, os.path.join(out, "contact.png"))
    meas = dict(every=ev, ours_34=ours, legibility=legible, specs=specs,
                summary={v: dict(idle=audits[v]["idle"],
                                 hits=[(n, c["played"], c["rest"], c.get("digits_gap"), c.get("hits"))
                                       for n, s in audits[v]["sweep"].items() for c in s
                                       if c["badge"] and c["collides"]],
                                 face_overflow=[(n, c["played"], c["rest"], c["face_fit"]["overflow"])
                                                for n, s in audits[v]["sweep"].items() for c in s
                                                if c["badge"] is None and c["face_fit"]["overflow"] > 0],
                                 outside=[(n, c["played"]) for n, s in audits[v]["sweep"].items() for c in s if c["outside_band"]])
                         for v, _ in VARIANTS},
                palette={kk: h.hexc(v) for kk, v in pal.items() if kk.startswith("rank_")})
    dump = dict(ensure_ascii=False, indent=1, default=lambda o: o.item() if isinstance(o, np.generic) else str(o))
    json.dump(audits, open(os.path.join(out, "audit.json"), "w", encoding="utf-8"), **dump)
    json.dump(meas, open(os.path.join(out, "measurements.json"), "w", encoding="utf-8"), **dump)
    print("EVERY", json.dumps(ev, ensure_ascii=False))
    print("ours", json.dumps(ours, ensure_ascii=False))
    print("legibility", json.dumps(legible, ensure_ascii=False))
    for v, _ in VARIANTS:
        s = meas["summary"][v]
        print(v, "idle", json.dumps(s["idle"], ensure_ascii=False))
        print("   hits", s["hits"])
        print("   face overflow", s["face_overflow"], "outside", s["outside"])
        A = audits[v]
        print("   overlaps", [(e["text"], e["overlaps"]) for e in A["elements"] if e["overlaps"]], "outside", A["outside_band"],
              "rules ring", A["rules"]["ring_rows"], A["rules"]["ring_centre_dy"], "bars", A["rules"]["bars"])
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
