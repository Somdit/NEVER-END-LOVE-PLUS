# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Bakes the two windows of スクールデッキ選択."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(HERE, "..", "mock"))
sys.path.append(os.path.join(HERE, "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import school_info_mock as si
from gen_comm_ui import Pak

gm, gc, csm, es, im = si.gm, si.gc, si.csm, si.es, si.im
S, BW, BH = gm.S, gm.BW, gm.BH
ROW = 41
ROWS = 7
KINDS = range(1, 15)
COLS = 5
WEEKDAY, ZONE = si.WEEKDAY, si.ZONE
BLANK = u"\u3000"
DIM_A = im.DIM_A


def window(detail, content, keep):
    """the popup's layer on the bottom screen without its dim, only the parts whose node path keep(path) accepts."""
    total = gm.ep.window_height(content)
    holder = gm.popup_holder(detail, total)
    root = holder.name
    tall = max(gm.CANVAS[1], total + 80.0)
    orig = gm.CANVAS
    gm.CANVAS = (orig[0], tall)
    try:
        full = im.render_only(holder, lambda p: p != root and keep(p))
    finally:
        gm.CANVAS = orig
    if total <= gm.POP_MAX_TOTAL:
        return full[:BH]
    H = full.shape[0]
    y0 = int(round((H - total * S) / 2.0))
    y1 = int(round((H + total * S) / 2.0))
    shown, foot = int(round(gm.POP_MAX_TOTAL * S)), int(round(gm.POP_FOOTER * S))
    out = np.zeros((BH, BW, 4))
    wy = (BH - shown) // 2
    top = min(wy, y0)
    out[wy - top:wy + shown - foot] = full[y0 - top:y0 + shown - foot]
    out[wy + shown - foot:wy + shown] = full[y1 - foot:y1]
    return out


def crop(p):
    a = p[..., 3] > 0.0
    if not a.any():
        return None, 0, 0
    ys, xs = np.where(a)
    return p[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy(), int(xs.min()), int(ys.min())


def table(rows, badge="", title="", head=""):
    return si.timetable(rows, badge, title, head)


def row(label="", kinds=(), index=1, small=False, dash=False):
    r = si.turn_row(label, kinds, index, small=small, rest=False)
    for k in range(COLS):
        n = r.find("CommandPane/Command%d" % (k + 1))
        if not dash:
            gm.edit(n, active={"NothingText": False})
    return r


def in_rows(p):
    return "/Viewport/Content/" in p + "/"


def second(r, node=""):
    """(image, x, y in the row) of row r laid second of the table, or of one of its nodes alone."""
    img, x, y = crop(one_row([r if k == 1 else row(index=k) for k in range(ROWS)], 1, node))
    return img, x, y - ROW


def one_row(rows, at, node=""):
    """the layer of row `at` of the table (of its part whose path holds node)."""
    for k, r in enumerate(rows):
        r.name = "Row%d" % k
    d, h = table(rows)
    return window(d, h, lambda p: "/Viewport/Content/Row%d/" % at in p + "/" and node in p + "/")


class Bake(object):
    def __init__(self):
        self.pak = Pak()
        self.L = []

    def add(self, name, img, x, y, fmt=Pak.FMT_RGBA):
        return self.pak.add(name, img, x, y, fmt)

    def still(self, name, layer, hole=None):
        """a window as an opaque inside (RGB565) and the rest round it (RGBA8): the ids in drawing order."""
        img, x, y = crop(layer)
        a = img[..., 3] >= 0.9
        h, w = a.shape
        y0, y1, x0, x1 = 0, h, 0, w
        while not a[y0:y1, x0:x1].all():
            edges = {"t": a[y0, x0:x1].mean(), "b": a[y1 - 1, x0:x1].mean(), "l": a[y0:y1, x0].mean(), "r": a[y0:y1, x1 - 1].mean()}
            e = min(edges, key=lambda k: edges[k])
            y0, y1, x0, x1 = y0 + (e == "t"), y1 - (e == "b"), x0 + (e == "l"), x1 - (e == "r")
        assert (y1 - y0) * (x1 - x0) > 0.85 * h * w, (y0, y1, x0, x1, h, w)
        inside = img[y0:y1, x0:x1].copy()
        inside[..., :3] /= inside[..., 3:]
        inside[..., 3] = 1.0
        boxes = [(0, y1 - y0, 0, x1 - x0)]
        if hole:
            hx0, hy0, hx1, hy1 = hole[0] - x - x0, hole[1] - y - y0, hole[2] - x - x0, hole[3] - y - y0
            assert 0 < hx0 < hx1 < x1 - x0 and 0 < hy0 < hy1 < y1 - y0
            boxes = [(0, hy0, 0, x1 - x0), (hy0, hy1, 0, hx0), (hy0, hy1, hx1, x1 - x0), (hy1, y1 - y0, 0, x1 - x0)]
        ids = [self.add("%s%d" % (name, k), inside[a0:a1, b0:b1], x + x0 + b0, y + y0 + a0, Pak.FMT_565)
               for k, (a0, a1, b0, b1) in enumerate(boxes)]
        for k, (a0, a1, b0, b1) in enumerate(((0, y0, 0, w), (y1, h, 0, w), (y0, y1, 0, x0), (y0, y1, x1, w))):
            if a1 > a0 and b1 > b0 and (img[a0:a1, b0:b1, 3] > 0).any():
                ids.append(self.add("%s_%d" % (name, k), img[a0:a1, b0:b1], x + b0, y + a0))
        return ids

    def button(self, name, layer):
        img, x, y = crop(layer)
        i = self.add(name, img, x, y)
        self.add(name + "_M", img, x, y, Pak.FMT_A8)
        return i


def compose(pak, items):
    """what the plugin draws: [(sprite id, dx, dy, clip rows or None)] over nothing."""
    cv = np.zeros((BH, BW, 4))
    for i, dx, dy, clip in items:
        _n, fmt, w, h, ox, oy, _d, img = pak.sprites[i]
        img = img.copy()
        if fmt == Pak.FMT_565:
            img[..., 3] = 1.0
        layer = np.zeros((BH, BW, 4))
        x, y = ox + dx, oy + dy
        ya, yb, xa, xb = max(0, y), min(BH, y + h), max(0, x), min(BW, x + w)
        if ya < yb and xa < xb:
            layer[ya:yb, xa:xb] = img[ya - y:yb - y, xa - x:xb - x]
        if clip:
            layer[:clip[0]] = 0
            layer[clip[1]:] = 0
        cv = layer + cv * (1.0 - layer[..., 3:])
    return cv


def bake_table(out, png):
    b = Bake()
    close = "/CloseButtonPosition/"
    blank = [row(index=k) for k in range(ROWS)]
    d, h = table(blank)
    value = ("TypeBg/TypeText", "ChallengeTitlePane/TitleText", "/Turn/Text")
    is_value = lambda p: any(p.endswith(v) for v in value)
    base_layer = window(d, h, lambda p: not in_rows(p) and close not in p + "/" and not is_value(p))
    back = [crop(one_row([row(index=k) for k in range(ROWS)], k)) for k in range(3)]
    y0 = back[1][2] - ROW
    assert back[2][2] - back[1][2] == ROW, (back[1][2], back[2][2])
    shown, foot = int(round(gm.POP_MAX_TOTAL * S)), int(round(gm.POP_FOOTER * S))
    view = (y0, (BH - shown) // 2 + shown - foot)
    x0, x1 = min(b_[1] for b_ in back), max(b_[1] + b_[0].shape[1] for b_ in back)
    still = b.still("STILL", base_layer, (x0, view[0], x1, view[1]))
    btn = b.button("CLOSE", window(table(blank)[0], h, lambda p: close in p + "/"))
    bg = []
    for k, (img, x, y) in enumerate(back):
        cell = np.ones((ROW, x1 - x0, 4))
        assert y == y0 + k * ROW and img.shape[0] <= ROW, (k, y, y0, img.shape)
        gm.over(cell, img, x - x0, 0)
        bg.append(b.add("BG%d" % k, cell, x0, y0, Pak.FMT_565))
    dash = [second(row(dash=True), "/Command%d/NothingText/" % (c + 1)) for c in range(COLS)]
    cx = [x + img.shape[1] / 2.0 for img, x, y in dash]
    step = [int(round(c - cx[0])) for c in cx]
    dash_id = b.add("DASH", *dash[0])
    cmd = [b.add("CMD%d" % k, *second(row(kinds=(k,)), "/CommandPane/Command1/")) for k in KINDS]
    turn = [b.add("TURN%d" % t, *second(row(str(t)), "/TurnText/")) for t in range(1, ROWS + 1)]
    wday = [b.add("WDAY%d" % k, *second(row("%s\n%s" % (c, BLANK), small=True), "/TurnText/")) for k, c in enumerate(WEEKDAY)]
    zone = [b.add("ZONE%d" % k, *second(row("%s\n%s" % (BLANK, c), small=True), "/TurnText/")) for k, c in enumerate(ZONE)]

    def head(which, **kw):
        dd, hh = table([row(index=k) for k in range(ROWS)], **kw)
        return crop(window(dd, hh, lambda p: p.endswith(which)))
    badge = [b.add("BADGE%d" % lv, *head(value[0], badge=es.LEVELS[lv][0])) for lv in range(3)]
    names = ["今週のミッション"] + [si.daily_name(c, 0) for c in range(1, 6)]
    title = [b.add("TITLE%d" % k, *head(value[1], title=n)) for k, n in enumerate(names)]
    heads = [b.add("HEAD%d" % k, *head(value[2], head=t)) for k, t in enumerate(("時間", "残り\nターン"))]
    n = b.pak.write(os.path.join(out, "ui", "school_table.pak"))
    L = ["constexpr const char *SCH_TABLE_PAK = \"sdmc:/lpdlc/ui/school_table.pak\";",
         "constexpr u32 SCH_TABLE_SPRITES = %d;" % len(b.pak.sprites),
         "enum : u8 {TABLE_H_CLOSE, TABLE_HITS};",
         "constexpr SchOp kTableOps[%d] = {%s, {OP_BTN, TABLE_H_CLOSE, %d, 0, 0}};" % (
             len(still) + 1, ", ".join("{OP_SPR, 0, %d, 0, 0}" % i for i in still), btn),
         "constexpr int kTableOpsN = %d;" % (len(still) + 1),
         "constexpr int STB_ROW = %d, STB_COLS = %d;                 // px from row to row; the commands of a row" % (ROW, COLS),
         "constexpr int STB_VIEW_X0 = %d, STB_VIEW_X1 = %d, STB_VIEW_Y0 = %d, STB_VIEW_Y1 = %d;   // the rows' viewport; row 0 at its top"
         % ((x0, x1) + view),
         "constexpr s16 STB_COL_DX[STB_COLS] = {%s};    // a command's place from the first" % ", ".join(map(str, step)),
         "// the sprites, placed for row 0: the backgrounds (the first row's, the two greys by turns), the dash of an empty",
         "// place, command 1.. (休む last), the labels (the turns left 1..; weekday 0 Sunday, over time zone 0..3)",
         "constexpr u16 STB_BG = %d, STB_DASH = %d, STB_CMD = %d, STB_TURN = %d, STB_WDAY = %d, STB_ZONE = %d;" % (
             bg[0], dash_id, cmd[0], turn[0], wday[0], zone[0]),
         "// the heading: 初級.., 今週のミッション and the 成長チャレンジ of colour 1..5, 時間 / 残りターン",
         "constexpr u16 STB_BADGE = %d, STB_TITLE = %d, STB_HEAD = %d;" % (badge[0], title[0], heads[0]),
         "constexpr int STB_TURNS = %d;" % ROWS]
    day = next(k for k in range(9700, 9900) if es.civil(k)[:3] == (2026, 11, 10))

    def rows_of(entries):
        items = []
        for k, (lab, kinds) in enumerate(entries):
            items.append((bg[0] if k == 0 else bg[2 - k % 2], 0, k * ROW, view))
            items += [(i, 0, k * ROW, view) for i in lab]
            for c in range(COLS):
                items.append((cmd[kinds[c] - 1] if c < len(kinds) else dash_id, step[c], k * ROW, view))
        return items
    slots = [(day + z // 4, z % 4) for z in range(1, 8)]
    daily = [([turn[6 - t]], es.slot_kinds(*s) + [14]) for t, s in enumerate(slots)]
    week = [([wday[es.civil(dd)[3]], zone[z]], es.slot_kinds(dd, z)) for dd, z in slots]
    base = [(i, 0, 0, None) for i in still + [btn]]
    worst = 0
    for name, entries, vals, mock in (
            ("daily", daily, (badge[2], title[1], heads[1]), table(si.daily_rows(day, 1, 7), "上級", names[1], "残り\nターン")),
            ("weekly", week, (badge[1], title[0], heads[0]), table(si.weekly_rows(day, 1, 7), "中級", names[0], "時間"))):
        got = compose(b.pak, base + [(i, 0, 0, None) for i in vals] + rows_of(entries))
        want = window(mock[0], mock[1], lambda p: True)
        err = np.min([np.abs(got - np.roll(want, (dy, dx), (0, 1))).max(axis=2) for dy in (-1, 0, 1) for dx in (-1, 0, 1)], axis=0)
        far = int((err > 40.0 / 255).sum())
        worst = max(worst, far)
        print("  時間割 %s against the mock, a pixel aside allowed: %d px over 40 / 255, max %.0f" % (name, far, err.max() * 255))
        if png:
            gm.save(np.vstack([shot(got), shot(want)]), os.path.join(png, "table_%s.png" % name))
    if worst > 600:
        raise SystemExit("the rows do not compose the mock")
    print("school_table.pak %d bytes, %d sprites" % (n, len(b.pak.sprites)))
    return L


def shot(layer):
    cv = np.zeros((BH, BW, 4))
    cv[..., :3], cv[..., 3] = 0.45, 1.0
    gm.over(cv, layer, 0, 0)
    return cv


def bake_info(out, png):
    b = Bake()
    black, white = np.zeros((BH, BW, 4)), np.ones((BH, BW, 4))
    black[..., 3] = 1.0
    pb, pw = si.command_info(black)[..., :3], si.command_info(white)[..., :3]
    keep = 1.0 - DIM_A / 255.0
    a = 1.0 - np.clip((pw - pb).mean(axis=2) / keep, 0.0, 1.0)
    a[a < 1.5 / 255] = 0.0
    layer = np.dstack([pb, a])
    layer[a == 0.0] = 0.0
    btn_only = window(*[si.timetable([], "", "", "")[0], si.INFO_CONTENT], lambda p: "/CloseButtonPosition/" in p + "/")
    img, x, y = crop(btn_only)
    under = window(si.timetable([], "", "", "")[0], si.INFO_CONTENT, lambda p: "/CloseButtonPosition/" not in p + "/")
    hh, ww = img.shape[:2]
    layer[y:y + hh, x:x + ww] = under[y:y + hh, x:x + ww]
    still = b.still("STILL", layer)
    btn = b.button("CLOSE", btn_only)
    n = b.pak.write(os.path.join(out, "ui", "school_cmdinfo.pak"))
    got = compose(b.pak, [(i, 0, 0, None) for i in still + [btn]])
    err = np.abs(got[..., :3] - pb).max(axis=2)
    print("  コマンド情報 against the mock: max %.0f / 255" % (err.max() * 255))
    if err.max() > 17.0 / 255:
        raise SystemExit("the window does not compose the mock")
    if png:
        gm.save(shot(got), os.path.join(png, "cmdinfo.png"))
    print("school_cmdinfo.pak %d bytes, %d sprites" % (n, len(b.pak.sprites)))
    return ["constexpr const char *SCH_CMDINFO_PAK = \"sdmc:/lpdlc/ui/school_cmdinfo.pak\";",
            "constexpr u32 SCH_CMDINFO_SPRITES = %d;" % len(b.pak.sprites),
            "enum : u8 {CMDINFO_H_CLOSE, CMDINFO_HITS};",
            "constexpr SchOp kCmdinfoOps[%d] = {%s, {OP_BTN, CMDINFO_H_CLOSE, %d, 0, 0}};" % (
                len(still) + 1, ", ".join("{OP_SPR, 0, %d, 0, 0}" % i for i in still), btn),
            "constexpr int kCmdinfoOpsN = %d;" % (len(still) + 1)]


def main(argv):
    out = local_paths.WP
    png = argv[argv.index("--png") + 1] if "--png" in argv else None
    for d in ("ui", "gen"):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    if png:
        os.makedirs(png, exist_ok=True)
    L = ["// Generated by plugin/tools/gen/gen_school_info.py - do not edit. 時間割 and コマンド情報 of スクールデッキ選択.",
         "constexpr u8 SCH_INFO_DIM_A = %d;   // ContentSizeSetPopUp's root image" % DIM_A]
    L += bake_table(out, png) + bake_info(out, png)
    open(os.path.join(out, "gen", "school_info.inc"), "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
