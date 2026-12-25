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

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hud_strip_m2h as h
import hud_strip_m2j as j
import hud_strip_m2k as k8
import hud_strip_m2l as l9

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
TW, TH = h.TW, h.TH
OUT = os.path.join(local_paths.WORK, "plugin", "host_m2m")
RING = l9.RING
G_RING, MARGIN = k8.G_RING, k8.MARGIN
AP_LABEL = k8.AP_LABEL
ATTR_T12 = l9.ATTR_T12
ATTR_ICON = {1: "stat_icon_undo_1", 2: "stat_icon_chishiki_1", 3: "stat_icon_kansei_1", 4: "stat_icon_miryoku_1"}
MIN_BAR = 60

LAYOUTS = [("m", dict(g_bar=k8.G_BAR, g_group=k8.G_GROUP), "as proposed (gaps 6 / 12)"),
           ("m60", dict(g_bar=3, g_group=8), "gaps 3 / 8: bars reach 60")]
STATES = l9.STATES


def thin_gauge(w, k, frac, rise, bar, light):
    """NLPP's 彼氏力 gauge (stat_obj_wakuubase rows 13-24: white rim, 2 dark rows, 6 bar rows, 2 dark rows, white rim; caps 77-80 | 140 | 204-206) with k of its 6 bar rows: k + 6 rows."""
    waku = h.ntex("stat_obj_wakuubase", h.STAT_ARC)
    cols = list(range(77, 81)) + [140] + list(range(204, 207))
    assert np.allclose(waku[16:22][:, cols], waku[16:17][:, cols]), "the bar rows are alike"
    assert 1 <= k <= 6
    rows = np.concatenate([waku[13:16], waku[16:16 + k], waku[22:25]], axis=0)
    left, mid, right = rows[:, 77:81], rows[:, 140:141], rows[:, 204:207]
    body = np.concatenate([left, np.repeat(mid, w - left.shape[1] - right.shape[1], axis=1), right], axis=1)
    out = h.premul(body)
    full = w - left.shape[1] - right.shape[1]
    gage = h.ntex("stat_obj_gage", h.STAT_ARC)[:k]

    def bar_img(n, rgb):
        c = np.concatenate([gage[:, :1], np.repeat(gage[:, 1:2], max(0, n - 1), axis=1)], axis=1)[:, :n]
        return h.tint(c, rgb)
    n_rise = int(round(full * min(1.0, frac + rise)))
    n_cur = int(round(full * min(1.0, frac)))
    if rise > 0 and n_rise > n_cur:
        h.put(out, bar_img(n_rise, light), left.shape[1], 3)
    if n_cur > 0:
        h.put(out, bar_img(n_cur, bar), left.shape[1], 3)
    return out, dict(bar_x=left.shape[1], bar_w=full, cur_px=n_cur, rise_px=n_rise - n_cur if rise > 0 else 0,
                     rows=k + 6, bar_rows=k)


def line_union(pal):
    """every pixel NLPP's line can ink at NLPP's own place: each pane with each of its sprites (sign, after 0-9 x2, ◀, current 0-9 x2, slash, max 0-9 x2)."""
    pos, scale = l9.panes()
    m = np.zeros((TH, TW), bool)

    def add(pane, tex, rgb=None):
        img, x, y = l9.part(pos, scale, pane, tex, rgb)
        a = np.zeros((TH, TW, 4))
        h.put(a, img, x, y)
        m[:] |= a[..., 3] > 0.3
    add("manl_pos_btn20_0", "main_left_tex_mainasu", pal["ap"])
    for d in range(10):
        for pane in ("manl_pos_btn21_0", "manl_pos_btn12_0", "manl_pos_btn13_0", "manl_pos_btn14_0"):
            add(pane, "main_left_tex_%d" % d, pal["ap"])
        for pane in ("manl_pos_btn15_0", "manl_pos_btn16_0"):
            add(pane, "main_left_tex_%d" % d)
    add("manl_pos_app13_0", "main_left_sannkaku")
    add("manl_pos_app07_0", "main_left_surasyu")
    return m


def free_rows(pal, bx):
    """the rows above NLPP's line that are free, per column run of the line's room (NLPP's own place): the first inked row of each column over every sprite the line can show."""
    m = line_union(pal)
    cols = np.where(m.any(axis=0))[0]
    top = {int(c): int(np.where(m[:, c])[0][0]) for c in cols}
    runs = []
    for c in cols:
        if runs and runs[-1][2] == top[c] and runs[-1][1] == c - 1:
            runs[-1][1] = int(c)
        else:
            runs.append([int(c), int(c), top[c]])
    first = min(top.values())
    return dict(banner_rows=[int(bx.y), int(bx.y1) - 1], line_x=[int(cols[0]), int(cols[-1])],
                line_rows=[first, int(np.where(m.any(axis=1))[0][-1])],
                free_above_everywhere=[int(bx.y), first - 1], free_count=first - int(bx.y),
                top_ink_by_column=[dict(x=[a, b], first_ink_row=t, free_rows=[int(bx.y), t - 1]) for a, b, t in runs])


def lettering_box(pal):
    """NLPP's own 行動ポイント lettering (app05) and the current digits' ink in NLPP's coordinates."""
    pos, scale = l9.panes()
    img, x, y = l9.part(pos, scale, "manl_pos_app05_0", "main_left_tex_koudoupoint")
    b = h.ink_box(img)
    return [x + b[0], y + b[1], x + b[2], y + b[3]]


def rows_plan(pal, room):
    """the vertical plan: the top row is the T12 words' glyph rows."""
    bx = k8.banner()
    c2, plates, glyph_top, glyph_bottom, nm = l9.vertical(bx)
    w, _ = h.F12.run("運動", (0, 0, 0))
    wb = h.ink_box(w)
    gh = wb[3] - wb[1]
    for a in ATTR_T12.values():
        b = h.ink_box(h.F12.run(a, (0, 0, 0))[0])
        assert b[3] - b[1] == gh and b[1] == wb[1], "every word has the same glyph rows"
    k = gh - 6
    assert (glyph_top + glyph_bottom + 1) == c2, "the group centres on the banner"
    dy = glyph_bottom - room["digit_base"]
    return dict(top=glyph_top, top_rows=[glyph_top, glyph_top + gh - 1], gauge_bar_rows=k, digit_base=glyph_bottom,
                line_dy=dy, c2=c2)


def strip(lay, pal, D, room, ap, after=None, played=None, preds=True, ring_fn=None, badge_fn=None):
    """ring_fn(pal, played) -> (ring image, meta, badge) and badge_fn(L, ring element, badge) replace the ring and the badge placement."""
    cfg = {n: c for n, c, _ in LAYOUTS}[lay]
    g_bar, g_group = cfg["g_bar"], cfg["g_group"]
    L = h.Layer("strip round 10 (%s)" % lay)
    bx = k8.banner()
    R = rows_plan(pal, room)
    if ring_fn is None:
        rg, rmeta, badge = h.ring(RING, 2, 1, pal, k8.ring_digits(pal), h.BADGE, played)
    else:
        rg, rmeta, badge = ring_fn(pal, played)
    x0 = bx.x + MARGIN
    ry = (R["c2"] - RING) // 2
    assert (R["c2"] - RING) % 2 == 0
    ringe = h.place_ring(L, rg, rmeta, x0, ry, RING)
    tx = x0 + RING + G_RING
    right = bx.x1 - MARGIN
    dx, dy = 0, R["line_dy"]
    assert room["left"] + dx >= tx, "NLPP's line fits right of the ring at NLPP's own x"
    groups = {}
    for n, img, x, y in l9.nlpp_line(pal, ap[0], ap[1], after):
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
    let = lettering_box(pal)
    lab, _ = h.F12.run(AP_LABEL, pal["ink"])
    lb = h.ink_box(lab)
    lx = let[2] + dx - lb[2]
    zb = h.ink_box(h.premul(h.ntex("main_left_tex_2", h.CLOCK_ARC)))
    base = room["digit_base"] + dy
    cur = [None, base + 1 - (zb[3] - zb[1]), None, base + 1]
    assert (cur[1] + cur[3] - (lb[3] - lb[1])) % 2 == 0
    top = (cur[1] + cur[3] - (lb[3] - lb[1])) // 2
    e = L.add(lab, lx, top - lb[1], AP_LABEL, "text", [lx + lb[0], cur[1], lb[2] - lb[0], cur[3] - cur[1]],
              [2, 1], top - lb[1] + h.F12.baseline, "FNTB 12x13", "OURS compact label of NLPP's 行動ポイント at its place")
    e["glyph_h"] = lb[3] - lb[1]
    assert e["ink"][0] >= tx, "the label clears the ring"
    words = {a: h.F12.run(ATTR_T12[a], pal["ink"])[0] for a, _, _, _ in D["targets"]}
    w_word = max(h.width(i) for i in words.values())
    n = len(D["targets"])
    room_w = right - tx
    gw = (room_w - n * (w_word + g_bar) - (n - 1) * g_group) // n
    spare = room_w - n * (w_word + g_bar + gw) - (n - 1) * g_group
    x = tx
    gauges = []
    for a, val, goal, pred in D["targets"]:
        t = words[a]
        tb = h.ink_box(t)
        ty = R["top"] - tb[1]
        e = L.add(t, x - tb[0], ty, ATTR_T12[a], "text", [x, R["top"], w_word, tb[3] - tb[1]], [0, 0],
                  ty + h.F12.baseline, "FNTB 12x13", "NLPP's word of %s" % h.ATTR_TEX[a])
        e["glyph_h"] = tb[3] - tb[1]
        gx = x + w_word + g_bar
        gimg, gmeta = thin_gauge(gw, R["gauge_bar_rows"], min(1.0, val / float(goal)), (pred if preds else 0) / float(goal),
                                 pal["bar%d" % a], pal["rise%d" % a])
        e = L.add(gimg, gx, R["top"], "gauge %s" % h.ATTR_NAME[a], "gauge", [gx, R["top"], gw, gimg.shape[0]], [0, 1],
                  src="stat_obj_wakuubase + stat_obj_gage, %d of 6 bar rows" % R["gauge_bar_rows"])
        e["gauge"] = dict(gmeta, value=val, goal=goal)
        gauges.append(e)
        x = gx + gw + g_group
    (badge_fn or h.place_badge)(L, ringe, badge)
    L.meta = dict(layout=lay, ring=[x0, ry, RING], top_x=tx, right=right,
                  rows=R, line_shift=[dx, dy], line_room_x=[room["left"] + dx, room["right"] + dx],
                  widths=dict(ring=RING, word=w_word, bar=gw, top_row=room_w, spare_right=spare,
                              line_room=room["right"] - room["left"]),
                  gaps=dict(ring=G_RING, word_bar=g_bar, pair=g_group, margin=MARGIN),
                  ap=dict(current=ap[0], max=ap[1], after=after), band=list(map(float, bx)))
    return L


def checks(L):
    bx = k8.banner()
    centre = bx.y + bx.h / 2.0
    ring = next(e for e in L.els if e["kind"] == "ring")
    rx, ry, RD = L.meta["ring"]
    gauges = [e for e in L.els if e["kind"] == "gauge"]
    words = [e for e in L.els if e["kind"] == "text" and e["text"] in ATTR_T12.values()]
    lab = next(e for e in L.els if e["text"] == AP_LABEL)
    cur = next(e for e in L.els if e["text"].startswith("AP "))
    nl = [e for e in L.els if e["kind"] == "nlpp"]
    top = [min(e["ink"][1] for e in words + gauges), max(e["ink"][3] for e in words + gauges)]
    group = [top[0], cur["ink"][3]]
    c = lambda s: (s[0] + s[1]) / 2.0 - centre
    xs = [e["ink"] for e in L.els if e["ink"] and e["kind"] != "badge"]

    def row_gaps(es):
        s = sorted(es, key=lambda e: e["ink"][0])
        return [(a["text"], b["text"], b["ink"][0] - a["ink"][2]) for a, b in zip(s, s[1:])]
    line_ink = [min(e["ink"][0] for e in nl), min(e["ink"][1] for e in nl), max(e["ink"][2] for e in nl),
                max(e["ink"][3] for e in nl)]
    return dict(
        banner_rows=[bx.y, bx.y1 - 1], banner_centre=centre,
        ring_rows=[ry, ry + RD - 1], ring_centre_dy=(ry + RD / 2.0) - centre,
        top_row_rows=[top[0], top[1] - 1], words_rows=[[e["ink"][1], e["ink"][3] - 1] for e in words],
        gauge_rows=[[e["ink"][1], e["ink"][3] - 1] for e in gauges],
        gauge_centre_vs_word=[c(g["ink"][1::2]) - c(w["ink"][1::2]) for g, w in zip(gauges, words)],
        line_rows=[line_ink[1], line_ink[3] - 1], digits_rows=[cur["ink"][1], cur["ink"][3] - 1],
        label_rows=[lab["ink"][1], lab["ink"][3] - 1], label_x=[lab["ink"][0], lab["ink"][2] - 1],
        rows_gap_top_to_digits=cur["ink"][1] - top[1],
        group_rows=[group[0], group[1] - 1], group_centre_dy=c(group),
        bars=[e["gauge"]["bar_w"] + 7 for e in gauges], bars_equal=len({e["ink"][2] - e["ink"][0] for e in gauges}) == 1,
        margins_ink=[min(b[0] for b in xs) - bx.x, bx.x1 - max(b[2] for b in xs)],
        ring_to_top_row=min(e["ink"][0] for e in words) - ring["ink"][2],
        ring_to_label=lab["ink"][0] - ring["ink"][2],
        top_row_gaps=row_gaps(words + gauges),
        bottom_row_gaps=row_gaps([lab] + nl),
        label_to_line_room=L.meta["line_room_x"][0] - lab["ink"][2],
        badge=ring.get("badge_px"))


def sequence(lay, pal, D, room, base, turns, played0, times, notes):
    plan = l9.turn_plan(turns, played0, D)
    vals0 = [v for _, v, _, _ in D["targets"]]
    frames = []
    for t in times:
        vals, played = l9.state_at(t, plan, played0, vals0)
        D2 = dict(D, targets=[(a, v, g, 0) for (a, _, g, _), v in zip(D["targets"], vals)])
        L = strip(lay, pal, D2, room, (42, 50), None, played=played, preds=False)
        ring = next(e for e in L.els if e["kind"] == "ring")
        img = h.compose(base, L.img)
        gs = [e["gauge"] for e in L.els if e["kind"] == "gauge"]
        cap = "t = %.3f s  (frame %d)   ring %d left, rank %s   %s" % (
            t, int(round(t * l9.FPS)), ring["ring"]["rest"], ring["ring"]["rank"] or "-",
            "   ".join("%s %d/%d = %d px" % (h.ATTR_NAME[a], g["value"], g["goal"], g["cur_px"])
                       for (a, _, _, _), g in zip(D["targets"], gs)))
        frames.append(dict(t=t, played=played, values=vals, rest=ring["ring"]["rest"], rank=ring["ring"]["rank"],
                           bar_px=[g["cur_px"] for g in gs], bar_w=gs[0]["bar_w"], note=notes.get(t, ""),
                           caption=cap, img=img))
    return frames


def markers_sheet(pal, base, R, y0, k, path):
    gh = R["top_rows"][1] - R["top_rows"][0] + 1
    L = np.zeros((TH, TW, 4))
    x = 52
    out = []
    for a in (1, 2):
        w = h.F12.run(ATTR_T12[a], pal["ink"])[0]
        b = h.ink_box(w)
        h.put(L, w, x - b[0], R["top"] - b[1])
        out.append(dict(marker="T12 %s" % ATTR_T12[a], w=b[2] - b[0], rows=b[3] - b[1], scale=1.0))
        x += b[2] - b[0] + 8
    for a in (1, 2):
        p = h.premul(h.ntex(h.ATTR_TEX[a], h.STAT_ARC))
        b = h.ink_box(p)
        h.put(L, p, x - b[0], R["top"] - (p.shape[0] - gh) // 2)
        out.append(dict(marker=h.ATTR_TEX[a], w=b[2] - b[0], rows=p.shape[0], scale=1.0))
        x += b[2] - b[0] + 8
    for a in (1, 2):
        t = h.premul(h.ntex(ATTR_ICON[a], h.STAT_ARC))
        b = h.ink_box(t)
        t = t[b[1]:b[3], b[0]:b[2]]
        s = cv2.resize(t, (gh, gh), interpolation=cv2.INTER_AREA)
        h.put(L, s, x, R["top"])
        out.append(dict(marker=ATTR_ICON[a], w=gh, rows=gh, scale=round(gh / float(t.shape[0]), 3)))
        x += gh + 8
    z = h.zoom(h.compose(base, L), y0, TH, k)
    h.save_rgb(z, path)
    return out, z


def free_rows_sheet(base, fr, pal, y0, k, path):
    """NLPP's line's union of sprites (red) at NLPP's own place, the free rows above it (green)."""
    m = line_union(pal)
    img = base.copy()
    img[m, :3] = img[m, :3] * 0.3 + np.array([0.9, 0.1, 0.1]) * 0.7
    a, b = fr["free_above_everywhere"]
    x0, x1 = fr["line_x"]
    img[a:b + 1, x0:x1 + 1, :3] = img[a:b + 1, x0:x1 + 1, :3] * 0.6 + np.array([0.1, 0.8, 0.2]) * 0.4
    z = h.zoom(img, y0, TH, k)
    h.save_rgb(z, path)
    return z


def seq_sheet(frames, title, path, y0=352, k=3):
    l9.seq_sheet(frames, title, path, y0, k)


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    pal, _src = h.palette()
    D = h.data()
    room = l9.line_room(pal)
    cap, base, mask, bfit = l9.base_frame(pal)
    bx = k8.banner()
    y0, k = int(bx.y) - 8, 3
    R = rows_plan(pal, room)
    fr = free_rows(pal, bx)
    fz = free_rows_sheet(base, fr, pal, y0, k, os.path.join(out, "free_rows_3x.png"))
    mk, mz = markers_sheet(pal, base, R, y0, k, os.path.join(out, "markers_3x.png"))
    let = lettering_box(pal)
    tx = bx.x + MARGIN + RING + G_RING
    room_w = (bx.x1 - MARGIN) - tx
    budget = {}
    for m in mk:
        if m["marker"].endswith(("運動", "_undo_1", "stat_tex_undo")) or m["marker"] == h.ATTR_TEX[1]:
            budget[m["marker"]] = dict(marker_w=m["w"], rows=m["rows"],
                                       bar=(room_w - 2 * (m["w"] + k8.G_BAR) - k8.G_GROUP) // 2)
    budget["no marker (colour only)"] = dict(marker_w=0, bar=(room_w - k8.G_GROUP) // 2)
    shots, audits = {}, {}
    for lay, _cfg, _lcap in LAYOUTS:
        for key, kw, _cap in STATES:
            kw = dict(kw)
            with k8.Budget(kw.pop("budget", None)):
                pl = kw.pop("played", None)
                L = strip(lay, pal, D, room, played=pl, **kw)
                A = h.audit(L, ())
                A["outside_band"] = j.in_band(L)
                A["badge_sweep"] = h.badge_sweep(lambda p, kw=kw: strip(lay, pal, D, room, played=p, **kw))
            A["rules"] = checks(L)
            audits["%s_%s" % (lay, key)] = dict(A, meta=L.meta)
            img = h.compose(base, L.img)
            h.save_rgb(img, os.path.join(out, "%s_%s_1x.png" % (lay, key)))
            z = h.zoom(img, y0, TH, k)
            h.save_rgb(z, os.path.join(out, "%s_%s_3x.png" % (lay, key)))
            shots[(lay, key)] = (img, z)
    (a1, v1, g1, p1), (a2, v2, g2, _p2) = D["targets"]
    LEAD, COUNT, PAUSE, FPS = l9.LEAD, l9.COUNT, l9.PAUSE, l9.FPS
    two = [(p1, 0), (0, 300)]
    st = LEAD
    e1 = st + COUNT + 1.0 / FPS
    s2 = e1 + PAUSE
    e2 = s2 + COUNT + 1.0 / FPS
    times_two = [0.0, st + COUNT * 0.25, st + COUNT * 0.5, e1 - 1.0 / FPS, e1, s2 + COUNT * 0.5, e2 - 1.0 / FPS, e2]
    notes_two = {0.0: "予定入力 opens: the strip as last shown (before the slots ran)",
                 st + COUNT * 0.25: "turn 1 count (linear, EVERY changeParamValueDuration 0.35 s; OURS lead-in 0.35 s)",
                 e1 - 1.0 / FPS: "last frame before the step",
                 e1: "count ends; the ring steps one turn at once (EVERY: SetGauge / SetRankIcon, no tween)",
                 s2 + COUNT * 0.5: "turn 2 count, after the 0.25 s pause (OURS reuse of showParamValueWait)",
                 e2: "final: the strip's current state; 予想 segment back on the selected slot"}
    times_drop = [0.0, st + COUNT * 0.5, e1 - 1.0 / FPS, e1, e1 + 0.5]
    notes_drop = {0.0: "before: 6 left, badge S at the ring's end",
                  st + COUNT * 0.5: "count (bars only; the ring waits for the count's end)",
                  e1 - 1.0 / FPS: "last frame with S",
                  e1: "step: 5 left, the badge jumps to the new end and reads A (EVERY: one frame, no tween)",
                  e1 + 0.5: "hold (MovingRank's Animator RestLuckyTurn is disabled in level4: no pulse)"}
    seqs = {}
    for lay, _cfg, lcap in LAYOUTS:
        f2 = sequence(lay, pal, D, room, base, two, 3, times_two, notes_two)
        seq_sheet(f2, "(%s) two turns played (ring 9 -> 7 left, rank S kept): %s" % (lay, lcap),
                  os.path.join(out, "seq_%s_two_turns.png" % lay))
        seqs["%s_two_turns" % lay] = [dict((kk, v) for kk, v in f.items() if kk != "img") for f in f2]
        fd = sequence(lay, pal, D, room, base, [(p1, 0)], 6, times_drop, notes_drop)
        seq_sheet(fd, "(%s) rank drop S -> A (one turn, ring 6 -> 5 left): %s" % (lay, lcap),
                  os.path.join(out, "seq_%s_rank_drop.png" % lay))
        seqs["%s_rank_drop" % lay] = [dict((kk, v) for kk, v in f.items() if kk != "img") for f in fd]
    rows = [("the base (capture 10, NLPP's footer AP removed: SIMULATED) | NLPP's line's sprites (red) and the rows free above it (green)",
             [("base 3x", h.zoom(base, y0, TH, k)), ("free rows 3x", fz)]),
            ("marker candidates in the top row (rows %d-%d): T12 words | NLPP lettering 32x14 (1:1, 14 rows) | NLPP icon 36->11 px"
             % tuple(R["top_rows"]),
             [("markers 3x", mz)])]
    for lay, _cfg, lcap in LAYOUTS:
        for key, _kw, scap in STATES:
            rows.append(("(%s) %s - %s: bars %d px" % (lay, lcap, scap, audits["%s_%s" % (lay, key)]["meta"]["widths"]["bar"]),
                         [("3x", shots[(lay, key)][1])]))
    h.contact(rows, os.path.join(out, "contact.png"))
    meas = dict(ring=RING, banner=list(map(float, bx)), line_room=room, free_rows=fr, rows=R,
                nlpp_lettering_ink=let, markers=mk, top_row_budget=dict(room=room_w, x=[tx, tx + room_w - 1],
                                                                        per_marker=budget),
                rules={kk: A["rules"] for kk, A in audits.items()},
                widths={kk: A["meta"]["widths"] for kk, A in audits.items()},
                every_timing=l9.EVERY_TIMING, sequences=seqs, base_fit=bfit,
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
    print("free rows", json.dumps(fr))
    print("rows", R, "lettering", let)
    print("markers", mk)
    print("budget", room_w, budget)
    for kk, f in seqs.items():
        print(kk, [(round(x["t"], 3), x["values"], x["bar_px"], x["rest"], x["rank"]) for x in f])
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
