# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Shared parts of the school display during NLPP's 予定入力."""
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import growth_mock as gm
import layout as lay
import every_growth as eg
import every_school as es
import school_mock as sm

S, BW, BH, TW, TH = gm.S, gm.BW, gm.BH, gm.TW, gm.TH
CAP = os.path.join(local_paths.WORK, "azt_skip", "shots")
OUT = os.path.join(local_paths.WORK, "plugin", "host_m2d", "hud_options")
DARK = 30
INDICATOR = sm.SCENE + "/SchoolHeader/RestTurnIndicator"


def screens(path):
    rgb = np.asarray(Image.open(path).convert("RGB")).astype(int)
    lit = rgb.sum(axis=2) >= DARK
    body = lit.mean(axis=0) > 0.5
    xs = np.where(body)[0]
    x0, x1 = xs[0], xs[-1] + 1
    half = (x1 - x0) / 2.0
    out = []
    for k, (w, h) in enumerate(((TW, TH), (BW, BH))):
        a, b = int(round(x0 + k * half)), int(round(x0 + (k + 1) * half))
        rows = np.where(lit[:, a + 4:b - 4].mean(axis=1) > 0.98)[0]
        runs = np.split(rows, np.where(np.diff(rows) > 1)[0] + 1)
        run = max(runs, key=len)
        im = Image.open(path).convert("RGB").crop((a, run[0], b, run[-1] + 1)).resize((w, h), Image.LANCZOS)
        arr = np.ones((h, w, 4))
        arr[..., :3] = np.asarray(im, dtype=np.float64) / 255.0
        out.append(arr)
    return out


def bands(top):
    rgb = top[..., :3] * 255.0
    mid = rgb[:, 40:200]
    dark = (mid.max(axis=2) < 90).mean(axis=1)
    white = (mid.min(axis=2) > 225).mean(axis=1)
    panel_rows = np.where(dark > 0.3)[0]
    p0, p1 = panel_rows[0], panel_rows[-1] + 1
    while p0 > 0 and (white[p0 - 1] > 0.15 or dark[p0 - 1] > 0.02):
        p0 -= 1
    while p1 < TH and (white[p1] > 0.15 or dark[p1] > 0.02):
        p1 += 1
    head = np.where(white[:p0] > 0.5)[0]
    h1 = head[-1] + 1
    dark_full = (rgb.max(axis=2) < 90).mean(axis=1)
    f0 = TH
    while f0 > p1 and dark_full[f0 - 1] < 0.01:
        f0 -= 1
    return {"header": lay.Rect(0, 0, TW, h1), "gap": lay.Rect(0, h1, TW, p0 - h1),
            "panels": lay.Rect(0, p0, TW, p1 - p0), "below": lay.Rect(0, p1, TW, f0 - p1),
            "footer": lay.Rect(0, f0, TW, TH - f0)}


def strip(rect):
    out = np.zeros((rect.h, rect.w, 4))
    plate = gm.gc.nine_px("school_name&day_bg", rect.w, rect.h)
    gm.over(out, plate, 0, 0)
    _, (bl, bb, br, bt) = gm.gc.sprite("school_name&day_bg")
    inner = lay.Rect(bl * S / 2.0, 0, rect.w - (bl + br) * S / 2.0, rect.h)
    s = rect.h / 161.0
    ring = sm.ring_small(s)
    cell = lay.Rect(inner.x, 0, ring.shape[1], rect.h)
    gm.over(out, ring, cell.x, (rect.h - ring.shape[0]) / 2.0)
    x = cell.x1 + 2
    turn = gm.text(gm.ed.loc("LABEL_SchoolMissionResult_Turn", "ターン"), 8, gm.WHITE, True)
    level = gm.gc.nine_px("school_mission_caption_bg", 30, 13)
    level = lay.badge_label(level, gm.text(es.LEVELS[sm.MOCK["level"]][0], 8, gm.WHITE, True))
    col = lay.Rect(x, 0, max(turn.shape[1], level.shape[1]), rect.h)
    lay.place(out, level, lay.Rect(col.x, 0, col.w, rect.h / 2.0), box=lay.opaque(level))
    lay.place(out, turn, lay.Rect(col.x, rect.h / 2.0, col.w, rect.h / 2.0))
    goals = sm.goals()
    rows = lay.Rect(col.x1 + 6, 0, inner.x1 - col.x1 - 6, rect.h)
    for k, a in enumerate(sm.MOCK["targets"]):
        r = lay.Rect(rows.x, k * rect.h / 2.0, rows.w, rect.h / 2.0)
        ic = gm.spr("icon_school_zokusei_%02d" % a, 14, 14)
        lab, _ = lay.icon_label(ic, gm.text(eg.ATTR_JP[a - 1], 8, gm.WHITE, True), gap=2)
        lay.place(out, lab, r, halign=0)
        lay.place(out, gm.text("%d / %d" % (sm.MOCK["progress"][k], goals[k]), 8, gm.WHITE, True), r, halign=2)
    return out


def hint(text):
    """the toggle's hint chip (OURS): caption_help_bg_common darkened, the text ink-centred."""
    t = gm.text(text, 8, gm.WHITE, True)
    chip = gm.gc.nine_px("caption_help_bg_common", t.shape[1] + 12, 13)
    chip[..., :3] *= 0.3
    return lay.badge_label(chip, t)


def main(argv):
    cap = argv[argv.index("--cap") + 1] if "--cap" in argv else CAP
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    top, bot = screens(os.path.join(cap, "sat1_win.png"))
    _, home_bot = screens(os.path.join(cap, "sat0_win.png"))
    b = bands(top)
    for k, r in b.items():
        print("%-7s y %3d..%3d (%d px)" % (k, r.y, r.y1, r.h))
    meas = top.copy()
    colours = {"header": (1, 0.3, 0.3), "gap": (0.3, 1, 0.3), "panels": (1, 0.6, 0.1), "below": (0.3, 1, 0.3),
               "footer": (0.3, 0.6, 1)}
    for k, r in b.items():
        tint = np.zeros((int(r.h), TW, 4))
        tint[..., :3] = colours[k]
        tint[..., 3] = 0.35
        tint[..., :3] *= 0.35
        gm.over(meas, tint, 0, r.y)
    shots = [("A0 測定: header / gap / panels / below / footer", gm.pair(meas, bot))]
    a = top.copy()
    f = b["footer"]
    gm.over(a, strip(lay.Rect(0, 0, TW - 4, f.h - 2)), 2, f.y + 1)
    shots.append(("A 予定入力 + 下端ストリップ", gm.pair(a, bot)))
    m = eg.cards()
    mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 0]
    deck = sorted(mine, key=lambda i: -es.card_attr_pct(m[i], 1))[:5]
    hud = sm.screen_turn(m, deck)[:TH]
    shots.append(("B1 予定入力中（NLPP のまま）", gm.pair(top, bot)))
    shots.append(("B2 決定の後: HUD（タップ / A で閉じる）", gm.pair(hud, home_bot)))
    c1 = top.copy()
    chip = hint("L/R スクール")
    lay.place(c1, chip, f.inset(4, 0), halign=2, box=lay.opaque(chip))
    c2 = hud.copy()
    chip2 = hint("L/R 予定入力")
    lay.place(c2, chip2, f.inset(4, 0), halign=2, box=lay.opaque(chip2))
    shots.append(("C1 NLPP の表示（L/R で切替）", gm.pair(c1, bot)))
    shots.append(("C2 スクール HUD（L/R で戻る）", gm.pair(c2, bot)))
    names = ("A0_measured.png", "A_strip.png", "B1_input.png", "B2_after_decide.png", "C1_nlpp.png", "C2_school.png")
    for (capt, p), name in zip(shots, names):
        gm.save(p, os.path.join(out, name))
    gm.contact(shots, os.path.join(out, "contact.png"))
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
