# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The school strip during NLPP's 予定入力."""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hud_strip_m2n as n
import hud_strip_m2h as h
import hud_strip_m2j as j
import hud_strip_m2k as k8
import hud_strip_m2l as l9
import school_mock as sm

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
OUT = os.path.join(local_paths.WORK, "plugin", "host_m2o")
DOT = 5
EVERY_SPRITE = "icon_school_time_rank_bg"
VARIANTS = [("m60", "round 10 as approved: 11 px badge with the letter, moved along its radius"),
            ("c2", "OURS: no badge, the next-turn segment across the ring in the rank colour"),
            ("d1", "5 px dot, no letter, EVERY's own colour for every rank"),
            ("d2", "5 px dot, no letter, the rank's zone colour (OURS)")]


def sprite_probe():
    """EVERY's badge sprite along its middle row: colour and alpha per texel from the edge in."""
    im, _ = n.gm._sprite(EVERY_SPRITE)
    a = np.asarray(im, np.float64)
    c = a.shape[0] // 2
    row = [[int(round(v)) for v in a[c, x]] for x in range(c)]
    solid = [p for p in row if p[3] >= 250]
    whitish = [p for p in row if p[3] > 20 and min(p[:3]) > 200]
    return dict(size=a.shape[0], row_from_edge=row, colour=solid[-1][:3], solid_texels=len(solid),
                white_rim=bool(whitish))


def dot_mask():
    """the DOT x DOT hard dot: a texel is in if its centre is within DOT / 2 + 0.3 of the middle."""
    c = (DOT - 1) / 2.0
    yy, xx = np.mgrid[0:DOT, 0:DOT]
    return np.hypot(xx - c, yy - c) <= DOT / 2.0 - 0.2


def place_dot(pal, store, every_rgb):
    """badge_fn: the dot's centre on the band's centreline at the ring's end, snapped to the nearest pixel centre."""
    mask = dot_mask()

    def fn(L, ringe, spec):
        if spec is None:
            return
        m = ringe["ring"]
        x, y = ringe["container"][0], ringe["container"][1]
        R = m["radii"]["outer"]
        r = (m["radii"]["band_out"] + m["radii"]["band_in"]) / 2.0
        cx, cy = x + R - r * math.sin(m["angle"]), y + R - r * math.cos(m["angle"])
        ix, iy = int(math.floor(cx)), int(math.floor(cy))
        rgb = every_rgb if spec["colour"] == "every" else pal["rank_" + spec["rank"]]
        img = np.zeros((DOT, DOT, 4))
        img[..., :3] = np.array(rgb)[None, None] * mask[..., None]
        img[..., 3] = mask
        ox, oy = ix - DOT // 2, iy - DOT // 2
        e = L.add(img, ox, oy, "dot " + spec["rank"], "badge", src="MovingRank as a dot (round 11b)")
        e["glyph_h"] = None
        snap = (ix + 0.5 - cx, iy + 0.5 - cy)
        e["badge"] = dict(centre=[round(cx, 3), round(cy, 3)], radius=r, disc=DOT, px=int(mask.sum()),
                          snap=[round(snap[0], 3), round(snap[1], 3)], snap_len=round(math.hypot(*snap), 3))
        ringe["badge_px"] = e["ink"]
        ringe["badge_radius"] = r
        store["badge"] = (img, ox, oy)
    return fn


def render(var, pal, D, room, specs, kw, every_rgb, played=None):
    store = {}
    badge_fn = n.place_round10(store) if var == "m60" else (
        place_dot(pal, store, every_rgb) if var in specs else n.place_centre(pal, store))
    L = n.m10.strip(n.LAY, pal, D, room, played=played, ring_fn=n.make_ring(var, specs, store),
                    badge_fn=badge_fn, **kw)
    return L, store


FINAL = "d2"
SPECS = {"d1": dict(colour="every"), "d2": dict(colour="zone")}


def final_strip(pal, D, room, every_rgb, ap, after=None, played=None, preds=True, lay=n.LAY):
    """the strip with the decided ring treatment (d2): the dot in the current rank's zone colour."""
    store = {}
    return n.m10.strip(lay, pal, D, room, ap, after, played=played, preds=preds,
                       ring_fn=n.make_ring(FINAL, SPECS, store),
                       badge_fn=place_dot(pal, store, every_rgb)), store


def sequence(pal, D, room, base, every_rgb, turns, played0, times, notes):
    plan = l9.turn_plan(turns, played0, D)
    vals0 = [v for _, v, _, _ in D["targets"]]
    frames = []
    for t in times:
        vals, played = l9.state_at(t, plan, played0, vals0)
        D2 = dict(D, targets=[(a, v, g, 0) for (a, _, g, _), v in zip(D["targets"], vals)])
        L, _s = final_strip(pal, D2, room, every_rgb, (42, 50), None, played=played, preds=False)
        ring = next(e for e in L.els if e["kind"] == "ring")
        dot = next((e for e in L.els if e["kind"] == "badge"), None)
        colour = h.hexc(pal["rank_" + ring["ring"]["rank"]]) if ring["ring"]["rank"] else "-"
        gs = [e["gauge"] for e in L.els if e["kind"] == "gauge"]
        cap = "t = %.3f s  (frame %d)   ring %d left, rank %s, dot %s   %s" % (
            t, int(round(t * l9.FPS)), ring["ring"]["rest"], ring["ring"]["rank"] or "-", colour,
            "   ".join("%s %d/%d = %d px" % (h.ATTR_NAME[a], g["value"], g["goal"], g["cur_px"])
                       for (a, _, _, _), g in zip(D["targets"], gs)))
        frames.append(dict(t=t, played=played, values=vals, rest=ring["ring"]["rest"], rank=ring["ring"]["rank"],
                           dot_colour=colour, dot_centre=dot["badge"]["centre"] if dot else None,
                           bar_px=[g["cur_px"] for g in gs], note=notes.get(t, ""), caption=cap,
                           img=h.compose(base, L.img)))
    return frames


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    pal, _src = h.palette()
    D = h.data()
    room = l9.line_room(pal)
    _cap, base, _mask, _fit = l9.base_frame(pal)
    bx = k8.banner()
    _rg, meta0, _b = h.ring(n.RING, 2, 1, pal, k8.ring_digits(pal), h.BADGE, 0)
    radii = meta0["radii"]
    probe = sprite_probe()
    every_rgb = [v / 255.0 for v in probe["colour"]]
    ev = n.every_measure()
    exact = ev["at_34px"]["badge_d"]
    specs = {"d1": dict(colour="every"), "d2": dict(colour="zone")}
    idle_kw = dict(l9.STATES[0][1])
    wide_kw = dict(l9.STATES[-1][1])
    wide_T, _p0 = wide_kw.pop("budget"), wide_kw.pop("played")
    y0 = int(bx.y) - 8
    audits, contact_rows = {}, []
    for var, vcap in VARIANTS:
        L, store = render(var, pal, D, room, specs, idle_kw, every_rgb)
        A = h.audit(L, ())
        A["outside_band"] = j.in_band(L)
        A["rules"] = n.m10.checks(L)
        A["idle"] = n.check(L, store)
        img = h.compose(base, L.img)
        h.save_rgb(img, os.path.join(out, "%s_idle_1x.png" % var))
        z3 = h.zoom(img, y0, n.TH, 3)
        h.save_rgb(z3, os.path.join(out, "%s_idle_3x.png" % var))
        crop = img[int(bx.y) - 2:n.TH, 0:54]
        z6 = np.repeat(np.repeat(crop, 6, axis=0), 6, axis=1)
        h.save_rgb(z6, os.path.join(out, "%s_ring_6x.png" % var))
        sweeps, rows, week = {}, [], None
        snaps = []
        for name, T, kw in (("week 12", None, idle_kw), ("widest 28", wide_T, wide_kw)):
            tiles, res = [], []
            with k8.Budget(T):
                for p in range(sm.MOCK["budget"]):
                    Lp, sp = render(var, pal, D, room, specs, kw, every_rgb, played=p)
                    c = n.check(Lp, sp)
                    c["played"] = p
                    c["outside_band"] = j.in_band(Lp)
                    be = next((e for e in Lp.els if e["kind"] == "badge"), None)
                    if be is not None and var in specs:
                        c["snap_len"] = be["badge"]["snap_len"]
                        snaps.append(c["snap_len"])
                    res.append(c)
                    im = h.compose(base, Lp.img)[int(bx.y) - 2:n.TH, 0:54]
                    cap, bad = n.tile_caption(c)
                    tiles.append((np.repeat(np.repeat(im, 4, axis=0), 4, axis=1), cap, bad or bool(c["outside_band"])))
            sweeps[name] = res
            week = week if week is not None else np.concatenate([t for t, _, _ in tiles], axis=1)
            rows.append(("%s (%d states)" % (name, len(res)), tiles))
        n.sweep_sheet("(%s) %s: every state of the week, 4x" % (var, vcap), rows, os.path.join(out, "%s_week_sweep.png" % var))
        A["sweep"] = sweeps
        A["snap_max"] = max(snaps) if snaps else None
        audits[var] = dict(A, meta=L.meta)
        n_bad = sum(1 for s in sweeps.values() for c in s if (c["badge"] and c["collides"]) or c["outside_band"]
                    or (c["badge"] is None and c["face_fit"]["overflow"] > 0))
        contact_rows.append(("(%s) %s  |  states with a hit / overflow: %d of %d" % (
            var, vcap, n_bad, sum(len(s) for s in sweeps.values())), [("idle 3x", z3), ("ring 6x", z6)]))
        contact_rows.append(("(%s) the week of 12, 4x" % var, [("", week)]))
    finals, final_rows = {}, []
    for key, kw0, scap in l9.STATES:
        kw = dict(kw0)
        with k8.Budget(kw.pop("budget", None)):
            pl = kw.pop("played", None)
            L, st = final_strip(pal, D, room, every_rgb, played=pl, **kw)
            A = h.audit(L, ())
            A["outside_band"] = j.in_band(L)
            A["ring_check"] = n.check(L, st)
            sw = []
            for p in range(sm.MOCK["budget"]):
                Lp, sp = final_strip(pal, D, room, every_rgb, played=p, **kw)
                c = n.check(Lp, sp)
                c["played"], c["outside_band"] = p, j.in_band(Lp)
                sw.append(c)
        A["sweep"] = sw
        finals[key] = dict(A, meta=L.meta)
        img = h.compose(base, L.img)
        h.save_rgb(img, os.path.join(out, "final_%s_1x.png" % key))
        zz = h.zoom(img, y0, n.TH, 3)
        h.save_rgb(zz, os.path.join(out, "final_%s_3x.png" % key))
        final_rows.append(("(d2) %s: %s" % (key, scap), [("3x", zz)]))
    (a1, v1, g1, p1), _t2 = D["targets"]
    LEAD, COUNT, PAUSE, FPS = l9.LEAD, l9.COUNT, l9.PAUSE, l9.FPS
    st0 = LEAD
    e1 = st0 + COUNT + 1.0 / FPS
    s2 = e1 + PAUSE
    e2 = s2 + COUNT + 1.0 / FPS
    times_two = [0.0, st0 + COUNT * 0.25, st0 + COUNT * 0.5, e1 - 1.0 / FPS, e1, s2 + COUNT * 0.5, e2 - 1.0 / FPS, e2]
    notes_two = {0.0: "予定入力 opens: the strip as last shown", e1: "count ends; ring and dot step one turn at once (rank S kept: dot stays S colour)",
                 e2: "final: the strip's current state"}
    times_drop = [0.0, st0 + COUNT * 0.5, e1 - 1.0 / FPS, e1, e1 + 0.5]
    notes_drop = {0.0: "before: 6 left, S dot", e1 - 1.0 / FPS: "last frame with the S-coloured dot",
                  e1: "step: 5 left, the dot jumps to the new end and takes A's colour", e1 + 0.5: "hold"}
    seqs = {}
    for nm, turns, p0, times, notes, title in (
            ("two_turns", [(p1, 0), (0, 300)], 3, times_two, notes_two, "two turns played (ring 9 -> 7 left, rank S kept)"),
            ("rank_drop", [(p1, 0)], 6, times_drop, notes_drop, "rank drop S -> A (ring 6 -> 5 left): the dot changes colour")):
        fr = sequence(pal, D, room, base, every_rgb, turns, p0, times, notes)
        l9.seq_sheet(fr, "(d2) " + title, os.path.join(out, "seq_d2_%s.png" % nm), y0, 3)
        seqs[nm] = [dict((kk, v) for kk, v in f.items() if kk != "img") for f in fr]
        for i, f in enumerate(fr):
            h.save_rgb(h.zoom(f["img"], y0, n.TH, 3), os.path.join(out, "seq_d2_%s_%d.png" % (nm, i)))
    contact_rows.extend(final_rows)
    h.contact(contact_rows, os.path.join(out, "contact.png"))
    summ = {}
    for v, _ in VARIANTS:
        sw = audits[v]["sweep"]
        allc = [c for s in sw.values() for c in s]
        gaps = [c["digits_gap"] for c in allc if c.get("badge")]
        summ[v] = dict(idle=audits[v]["idle"], n_states=len(allc),
                       hits=[(nm, c["played"], c["rest"], c.get("digits_gap"), c.get("hits"))
                             for nm, s in sw.items() for c in s if c["badge"] and c["collides"]],
                       min_digits_gap=min(gaps) if gaps else None,
                       face_overflow=[(nm, c["played"], c["rest"], c["face_fit"]["overflow"])
                                      for nm, s in sw.items() for c in s if c["badge"] is None and c["face_fit"]["overflow"] > 0],
                       outside=[(nm, c["played"]) for nm, s in sw.items() for c in s if c["outside_band"]],
                       outside_banner=[(nm, c["played"]) for nm, s in sw.items() for c in s if c.get("outside_banner")],
                       snap_max=audits[v]["snap_max"])
    meas = dict(sprite=probe, dot=dict(px=DOT, exact_every_px=exact, every_disc_per_ring=ev["ratios"]["badge_per_d"],
                                       texels=int(dot_mask().sum()), every_rgb255=probe["colour"], white_rim=probe["white_rim"],
                                       centre_r_px=(radii["band_out"] + radii["band_in"]) / 2.0),
                summary=summ, sequences=seqs,
                final=dict(variant=FINAL, states={k: dict(idle=v["ring_check"],
                           sweep_hits=[(c["played"], c["rest"], c["digits_gap"], c["hits"]) for c in v["sweep"] if c["collides"]],
                           outside=[c["played"] for c in v["sweep"] if c["outside_band"]],
                           min_gap=min(c["digits_gap"] for c in v["sweep"]),
                           overlaps=[(e["text"], e["overlaps"]) for e in v["elements"] if e["overlaps"]])
                           for k, v in finals.items()}), palette={kk: h.hexc(v) for kk, v in pal.items() if kk.startswith("rank_")})
    dump = dict(ensure_ascii=False, indent=1, default=lambda o: o.item() if isinstance(o, np.generic) else str(o))
    json.dump(audits, open(os.path.join(out, "audit.json"), "w", encoding="utf-8"), **dump)
    json.dump(meas, open(os.path.join(out, "measurements.json"), "w", encoding="utf-8"), **dump)
    print("sprite", json.dumps({k: v for k, v in probe.items() if k != "row_from_edge"}))
    print("dot", json.dumps(meas["dot"]))
    for v, _ in VARIANTS:
        s = summ[v]
        print(v, "states", s["n_states"], "hits", s["hits"], "min gap", s["min_digits_gap"], "overflow", s["face_overflow"],
              "outside", s["outside"], s["outside_banner"], "snap_max", s["snap_max"])
        print("   idle", json.dumps({k: v2 for k, v2 in s["idle"].items() if k != "face_fit"}, ensure_ascii=False, default=str))
    print("final", json.dumps(meas["final"], ensure_ascii=False, default=str))
    for nm, fr in seqs.items():
        print(nm, [(round(x["t"], 3), x["rest"], x["rank"], x["dot_colour"], x["dot_centre"]) for x in fr])
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
