# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The card mode's デートプラン page."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import cards_sub_mock as sm
import gen_cards_ui as gc
import gen_gacha_ui as gg
import growth_mock as gm
import layout as lay
import every_growth as eg
from gen_comm_ui import Pak

S, TW, TH, BW, BH = gc.S, gc.TW, gc.TH, gc.BW, gc.BH
u = gg.u
INK, WHITE = gg.INK, gg.WHITE
OUTW = os.environ.get("LPDLC_WP") or gc.WORK
UI = os.path.join(OUTW, "ui")
INC = os.path.join(OUTW, "gen", "plan_ui.inc")
LP_MAX = 600
PAGE_MAX = 14
SPOTS = (610, 682)
KIND_LABEL = (("LABEL_DatePlanEdit_Short", "放課後"),
              ("LABEL_DatePlanEdit_Long", "1日"),
              ("LABEL_DatePlanEdit_Long", "1日"))
DDC = ("sharedassets12.assets", "DateDeckCard")


def prefab_layer(keep, texts=None, sprites=None, active=None, exact=False):
    ed = gm.ed
    orig = ed.DateScreen.localize

    def hook(root):
        orig(root)
        if keep is None:
            return
        for p, n in root.walk():
            if not any(p.endswith(k) for k in keep):
                n.image = None
                if n.tmp is not None:
                    n.tmp = dict(n.tmp, text="")
    ed.DateScreen.localize = staticmethod(hook)
    try:
        t = texts or {}
        if keep is not None:
            t = {k: v for k, v in t.items() if any(q.endswith(k) for q in keep)}
        return gm.prefab(DDC[0], path=DDC[1], pad=sm.PAD, texts=t, sprites=sprites or {}, active=active or {},
                         exact=exact)
    finally:
        ed.DateScreen.localize = orig


SEL = {"DeselectedRoot": False, "SelectedRoot": True, "TensionParam": False, "EnableButtonMask": False}
BASE_KEEP = ("Root/Shadow", "EnableRoot/SelectedRoot", "SelectedRoot/PlanDetailBG", "SelectedRoot/SelectableButton",
             "SelectedRoot/SelectableButton/Arrow", "SelectedRoot/CardIcon", "Lovepoint/LovepointIcon")


def crop(p):
    """(image cropped to its ink, x, y) or (None, 0, 0)."""
    a = p[..., 3] > 0.0
    if not a.any():
        return None, 0, 0
    ys, xs = np.where(a)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    return p[y0:y1, x0:x1].copy(), int(x0), int(y0)


def layer(keep, **kw):
    return crop(prefab_layer(keep, **kw))


def slot_cell_pos(w, h):
    c = u(95)
    return int(round(w / 2.0 + 80 * S - c / 2.0)), int(round(h / 2.0 - c / 2.0))


class Build:
    def __init__(self):
        self.pak = Pak()
        self.txt = Pak()
        self.dlg = Pak()
        self.lock = Pak()
        self.inc = []
        self.P = sm.Parts()
        sm.Parts.cards_cache = self.P.cards
        self.m = eg.cards()

    def const(self, line):
        self.inc.append(line)

    def add(self, pak, name, img_xy, fmt=Pak.FMT_RGBA):
        img, x, y = img_xy
        if img is None:
            img, x, y = np.zeros((1, 1, 4)), 0, 0
        return pak.add(name, img, x, y, fmt)

    def top(self):
        import re
        import plan_dialog as pd
        g = pd.geom()
        self.geom = g
        top = gg.screen(TH)
        self.pak.add("PL_TOP_BG", top, 0, 0, Pak.FMT_565)
        b = g["band"]
        hensei = gc.scaled("date_deck_hensei_bg", b.w, b.h)
        a = hensei[..., :3].mean(axis=2)
        edge = 1
        while edge < 8 and abs(a[edge].mean() - a[edge + 4].mean()) > 0.08:
            edge += 1
        self.pak.add("PL_BAND_TOP", hensei[:edge], b.x, b.y, Pak.FMT_RGBA)
        self.pak.add("PL_BAND_BOT", hensei[b.h - edge:], b.x, b.y + b.h - edge, Pak.FMT_RGBA)
        self.const(lay.rect_line("PL_BAND", lay.note("PL_BAND", b, why="the band's frame lines are baked at it"),
                                 "InformationRoot at S (the scene's band)", adjusted=True)[0])
        self.hensei = hensei
        sp = g["spot"]
        for k in range(len(pd.DURATIONS)):
            img, _ = pd.spot_info(k, "")
            self.pak.add("PL_SPOT_%d" % k, img, sp.x, sp.y, Pak.FMT_RGBA)
        self.spot_rect = sp
        t = gg.tree("tree_level12.txt")
        y0 = g["y0"]
        self.slot_xy = []
        for k in range(8):
            r = t.nodes[t.find("DeckRoot/Card%d" % k)]
            self.slot_xy.append((TW / 2.0 + r[2][0] * S, y0 - r[2][1] * S + u(124) / 2.0))
        cnt = g["count"]
        keep = gg.DECK_COUNT
        gg.DECK_COUNT = cnt
        d = gg.Build.__new__(gg.Build)
        d.decls = lay.Decls()
        cv = np.zeros_like(top)
        gg.Build.deck_count(d, cv)
        gg.DECK_COUNT = keep
        self.add(self.pak, "PL_COUNT", crop(cv))
        vals = [lay.Rect(*[int(v) for v in re.search(r"\{(.*)\}", d.decls.items[k]).group(1).split(", ")])
                for k in ["DECK_TOTAL_VAL_R"] + ["DECK_CAT_VAL_R%d" % a for a in range(5)]]
        self.top_img = top
        self.tot_ids = {}
        for n in range(0, 9):
            for s_ in range(6, 9):
                cv = np.zeros_like(top)
                lay.place(cv, gc.text_img("%d/%d" % (n, s_), 8, WHITE), vals[0], halign=0)
                self.tot_ids[(n, s_)] = self.add(self.txt, "TOT_%d_%d" % (n, s_), crop(cv))
        self.cat_ids = {}
        for a in range(5):
            for c in range(4):
                cv = np.zeros_like(top)
                lay.place(cv, gc.text_img(str(c), 8, WHITE), vals[a + 1])
                self.cat_ids[(a, c)] = self.add(self.txt, "CATV_%d_%d" % (a, c), crop(cv))

    def slots(self):
        full = prefab_layer(None, active=SEL)
        self.slot_size = (full.shape[1], full.shape[0])
        self.add(self.pak, "PL_SLOT_A", layer(BASE_KEEP, active=SEL))
        self.add(self.pak, "PL_SLOT_B", layer(("SelectedRoot/CommandName",), active=SEL))
        self.add(self.pak, "PL_SLOT_EMPTY", layer(None, active={"DeselectedRoot": True, "SelectedRoot": False,
                                                              "TensionRoot": False, "EnableButtonMask": False}))
        self.add(self.pak, "PL_SLOT_CLOSED", layer(None, active={"ClosedRoot": True, "EnableRoot": False}))
        for t in range(5):
            ic = sm.TYPE_CMD_ICON[t]
            self.add(self.pak, "PL_CAT_%d" % t, layer(("SelectedRoot/CategoryIconShadow", "SelectedRoot/CategoryIcon"),
                                                    sprites={"CategoryIcon": ic, "CategoryIconShadow": ic}, active=SEL))
        for k, spr in enumerate(("icon_tension_01", "icon_tension_02", "icon_tension_03", "icon_tension_04")):
            self.add(self.pak, "PL_FACE_%d" % k, layer(("TensionRoot/Tension",), sprites={"Tension": spr}, active=SEL))
        self.add(self.pak, "PL_ARROW", layer(("LovepointText/LoverMatchArrow",),
                                             active=dict(SEL, LoverMatchArrow=True)))
        self.const("constexpr int PL_CELL_DX = %d, PL_CELL_DY = %d, PL_CELL = %d;   // the card in a slot"
                   % (slot_cell_pos(*self.slot_size) + (u(95),)))

    def texts(self):
        names, self.name_of = [], []
        for c in self.P.cards:
            nm = sm.plan_name(c["cmd"])
            if nm not in names:
                names.append(nm)
            self.name_of.append(names.index(nm))
        self.name_base = len(self.txt.sprites)
        for k, (nm, exact) in enumerate(names):
            self.add(self.txt, "NAME_%d" % k, layer(("CommandName/CommandNameLabel",),
                                                    texts={"CommandNameLabel": nm}, active=SEL, exact=exact))
        self.lp_base = len(self.txt.sprites)
        for v in range(LP_MAX + 1):
            self.add(self.txt, "LP_%d" % v, layer(("Lovepoint/LovepointText",), texts={"LovepointText": str(v)},
                                                  active=dict(SEL, LoverMatchArrow=False)))
        self.thumb_base = len(self.txt.sprites)
        for i, c in enumerate(self.P.cards):
            cell = gc.resample_arr(gc.cell_image(c), u(95), u(95))
            self.txt.add("THUMB_%d" % i, cell, 0, 0, Pak.FMT_RGBA)
        self.spot_base = len(self.txt.sprites)
        import csv
        rows = {}
        with open(os.path.join(local_paths.WORK, "nlpp", "text", "textresource_jpn.tsv"), encoding="utf-8") as f:
            for r in csv.reader(f, delimiter="\t"):
                if r and r[0].isdigit():
                    rows[int(r[0])] = r[2] if len(r) > 2 else ""
        import plan_dialog as pd
        for j in range(*SPOTS):
            img, _ = pd.spot_name_layer(rows.get(j, ""))
            ci, cx, cy = crop(img)
            if ci is None:
                ci, cx, cy = np.zeros((1, 1, 4)), 0, 0
            self.txt.add("SPOT_%d" % j, ci, self.spot_rect.x + cx, self.spot_rect.y + cy, Pak.FMT_RGBA)
        self.band_ref = len(self.txt.sprites)
        self.txt.add("BAND_REF", self.hensei, 0, 0, Pak.FMT_565)
        self.pg_base = len(self.txt.sprites)

    def bottom(self):
        bot = gg.screen(BH, sm.loc("LABEL_DatePlanEdit_SceneCaption", "デートプラン編集"))
        board = lay.Rect(3, 41, 234, 3 * gc.CELL + 2 * 4 + 2 * 8 + gc.ARROW_H + 6)
        gg.panel(bot, *board)
        grid, pager = lay.list_layout(board, 5, 3, gc.CELL, 4, gc.ARROW_H)
        pager = lay.adjust("PL_PAGER", pager, baked=True)
        gc.over(bot, gc.scaled("btn_left", gc.ARROW_W, gc.ARROW_H), pager.x, pager.y)
        gc.over(bot, gc.scaled("btn_right", gc.ARROW_W, gc.ARROW_H), pager.x1 - gc.ARROW_W, pager.y)
        self.const("constexpr int PL_GRID_X = %d, PL_GRID_Y = %d, PL_GRID_STEP = %d;   // 5 x 3 cells"
                   % (grid.x, grid.y, gc.CELL + 4))
        self.const(lay.rect_line("PL_PAGER", pager, adjusted=True)[0])
        for n in range(1, PAGE_MAX + 1):
            for p in range(1, n + 1):
                cv = np.zeros_like(bot)
                gg.centered(cv, gc.text_img("%d/%d" % (p, n), 8, INK), pager.cx, pager.cy)
                self.add(self.txt, "PAGE_%d_%d" % (p, n), crop(cv))
        indeck = self.P.img["T_INDECK"]
        cv = np.zeros((gc.CELL + 20, gc.CELL + 20, 4))
        gg.centered(cv, indeck, 10 + gc.CELL / 2.0, 10 + gc.CELL - 6)
        img, x, y = crop(cv)
        self.pak.add("PL_INDECK", img, x - 10, y - 10, Pak.FMT_RGBA)
        sel = gc.nine_px("datecommand_select_frame", gc.CELL + 6, gc.CELL + 6, scale=0.25)
        self.pak.add("PL_SEL", sel, -3, -3, Pak.FMT_RGBA)
        import plan_dialog as pd
        tags = ("change", "auto")
        row, rr = pd.edit_row(0, exclude=tags + ("priority_text",))
        dec, _ = pd.decide_button()
        bgm = pd.bottom_geom(board.y1, row.shape[0], dec.shape[0], gg.FOOT_Y)
        rx, ry = bgm["row"].x, bgm["row"].y
        gc.over(bot, row, rx, ry)
        btns = []
        for tg, nm in zip(tags, ("CHANGE", "AUTO")):
            img, _ = pd.edit_row(0, only=tg)
            ci, cx, cy = crop(img)
            btns.append((nm, ci, rx + cx, ry + cy))
        worst = 0.0
        for k in range(4):
            img, _ = pd.edit_row(k, only="priority_text")
            ci, cx, cy = crop(img)
            self.pak.add("PL_PRIO_%d" % k, ci, rx + cx, ry + cy, Pak.FMT_RGBA)
            whole, _ = pd.edit_row(k)
            cv = row.copy()
            for tg in tags:
                gc.over(cv, pd.edit_row(0, only=tg)[0], 0, 0)
            gc.over(cv, img, 0, 0)
            worst = max(worst, float(np.abs(cv - whole).max()))
        print("edit row: frame + buttons + each priority's name vs the whole row: max error %.4f (of 1.0)" % worst)
        if worst > 2.0 / 255:
            raise SystemExit("the edit row's layers do not compose every priority's row")
        pf = rr["priority_field"]
        field = lay.note("PL_PRIO_FIELD_R", (int(rx + pf[0]), int(ry + pf[1]), int(round(pf[2] - pf[0])),
                                             int(round(pf[3] - pf[1]))), why="the tap box of the baked edit row")
        self.const(lay.rect_line("PL_PRIO_FIELD_R", field, "おすすめ (tap: the settings)", adjusted=True)[0])
        ci, cx, cy = crop(dec)
        btns.append(("DECIDE", ci, int(round(BW / 2.0 - dec.shape[1] / 2.0)) + cx, bgm["decide_y"] + cy))
        btns.append(("BACK", self.P.img["BACK"], 6, gg.FOOT_Y + 1))
        for nm, img, x, y in btns:
            self.pak.add("PL_BTN_" + nm, img, 0, 0, Pak.FMT_RGBA)
            self.pak.add("PL_BTN_%s_M" % nm, img, 0, 0, Pak.FMT_A8)
            self.const(lay.rect_line("PL_BTN_%s_R" % nm, (x, y, img.shape[1], img.shape[0]), resizable=False)[0])
        self.pak.add("PL_BOT_BG", bot, 0, 0, Pak.FMT_565)
        self.bot_img = bot
        self.btns = btns
        self.grid, self.pager = grid, pager

    def dialog(self):
        import plan_dialog as pd
        base, rects = pd.dialog(priority=-1, girls=(False,) * 3, rarities=(False,) * 4)
        x0 = int(round(BW / 2.0 - base.shape[1] / 2.0))
        y0 = int(round(BH / 2.0 - base.shape[0] / 2.0))
        op = base[..., 3] >= 0.98
        H, W = base.shape[:2]
        cols = np.where(op.mean(axis=0) >= 0.95)[0]
        ix0, ix1 = int(cols[0]), int(cols[-1]) + 1
        rowop = op[:, ix0:ix1].all(axis=1)
        segs, y = [], 0
        while y < H:
            y2 = y
            while y2 < H and rowop[y2] == rowop[y]:
                y2 += 1
            segs.append((y, y2, bool(rowop[y])))
            y = y2
        for k, (ya, yb, opaque) in enumerate(segs):
            self.dlg.add("PL_DLG_S%d" % k, base[ya:yb, ix0:ix1], x0 + ix0, y0 + ya, Pak.FMT_565 if opaque else Pak.FMT_RGBA)
        self.dlg_strips = len(segs)
        self.dlg.add("PL_DLG_L", base[:, :ix0], x0, y0, Pak.FMT_RGBA)
        self.dlg.add("PL_DLG_R", base[:, ix1:], x0 + ix1, y0, Pak.FMT_RGBA)
        self.const("constexpr int PL_DLG_X = %d, PL_DLG_Y = %d, PL_DLG_STRIPS = %d;   // the settings dialog"
                   % (x0, y0, self.dlg_strips))

        def patch(name, img, tag, grow):
            r = rects[tag]
            xa, ya = int(r[0]) - grow, int(r[1]) - grow
            xb, yb = int(r[2] + 0.999) + grow, int(r[3] + 0.999) + grow
            pt = img[ya:yb, xa:xb]
            self.dlg.add(name, pt, x0 + xa, y0 + ya, Pak.FMT_565 if (pt[..., 3] >= 0.98).all() else Pak.FMT_RGBA)
            rr = lay.note(name + "_R", (x0 + int(r[0]), y0 + int(r[1]), int(round(r[2] - r[0])), int(round(r[3] - r[1]))),
                          why="its state patch is cut from the baked dialog")
            self.const(lay.rect_line(name + "_R", rr, adjusted=True)[0])
        for k in range(4):
            img, _ = pd.dialog(priority=k, girls=(False,) * 3, rarities=(False,) * 4)
            patch("PL_DLG_PRIO_%d" % k, img, "prio%d" % k, 6)
        on = pd.dialog(priority=-1, girls=(True,) * 3, rarities=(True,) * 4)[0]
        for g in range(3):
            patch("PL_DLG_GIRL_%d" % g, on, "girl%d" % g, 0)
        for k in range(4):
            patch("PL_DLG_RAR_%d" % k, on, "rar%d" % k, 0)
        for tag, nm in (("cancel", "PL_DLG_CANCEL"), ("ok", "PL_DLG_OK")):
            r = rects[tag]
            rr = lay.note(nm + "_R", (x0 + int(r[0]), y0 + int(r[1]), int(round(r[2] - r[0])), int(round(r[3] - r[1]))),
                          why="the tap box of a button baked into the dialog")
            self.const(lay.rect_line(nm + "_R", rr, adjusted=True)[0])
        self.lock_dialog()

    def lock_dialog(self):
        import plan_dialog as pd
        base, rects = pd.open_condition(None)
        x0 = int(round(BW / 2.0 - base.shape[1] / 2.0))
        y0 = int(round(BH / 2.0 - base.shape[0] / 2.0))
        self.lock.add("PL_LOCK", base, x0, y0, Pak.FMT_RGBA)
        worst = 0.0
        for n in range(1, pd.LEFT_MAX + 1):
            whole, _ = pd.open_condition(n)
            line, _ = render_lock_line(pd, n)
            ci, cx, cy = crop(line)
            self.lock.add("PL_LOCK_N%d" % n, ci, x0 + cx, y0 + cy, Pak.FMT_RGBA)
            cv = base.copy()
            gc.over(cv, ci, cx, cy)
            worst = max(worst, float(np.abs(cv - whole).max()))
        print("lock dialog: window + line vs the whole dialog: max error %.4f (of 1.0)" % worst)
        if worst > 2.0 / 255:
            raise SystemExit("the lock dialog's layers do not compose the dialog")
        r = rects["close"]
        rr = lay.note("PL_LOCK_CLOSE_R", (x0 + int(r[0]), y0 + int(r[1]), int(round(r[2] - r[0])), int(round(r[3] - r[1]))),
                      why="the tap box of a button baked into the dialog")
        self.const(lay.rect_line("PL_LOCK_CLOSE_R", rr, adjusted=True)[0])
        self.const("constexpr int PL_LOCK_LEFT_MAX = %d;   // PL_LOCK_N1.. (destinations still to visit)" % pd.LEFT_MAX)

    def mock_case(self):
        m = self.m
        mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 2]
        gain = lambda i, hers: eg.card_gain(m[i], 1, 0, hers)
        pick = [i for i in mine if m[i]["mc_rarity"] >= 3][:5] + [next(i for i, c in enumerate(m) if eg.girl_of(c) == 0)]
        plan = [(i, gain(i, eg.girl_of(m[i]) == 2), k in (1, 3, 4), eg.girl_of(m[i]) == 2) for k, i in enumerate(pick)]
        owned = [p[0] for p in plan] + [i for i in range(len(m)) if eg.girl_of(m[i]) == 2][:9]
        L = ["// the check's case: host comparison only",
             "constexpr int PL_MOCK_N = %d, PL_MOCK_SLOTS = %d, PL_MOCK_PAGES = 5, PL_MOCK_KIND = 0;"
             % (len(plan), eg.PLAN_SLOTS),
             "constexpr int PL_MOCK_SPOT = 635;   // 電気街",
             "constexpr u8 kPlMockCard[%d] = {%s};" % (len(plan), ", ".join(str(p[0]) for p in plan)),
             "constexpr u16 kPlMockLp[%d] = {%s};" % (len(plan), ", ".join(str(p[1]) for p in plan)),
             "constexpr u8 kPlMockSpecial[%d] = {%s};" % (len(plan), ", ".join(str(int(p[2])) for p in plan)),
             "constexpr u8 kPlMockHers[%d] = {%s};" % (len(plan), ", ".join(str(int(p[3])) for p in plan)),
             "constexpr u8 kPlMockList[%d] = {%s};" % (len(owned), ", ".join(str(i) for i in owned)),
             "constexpr int PL_MOCK_LIST_N = %d;" % len(owned)]
        per = [0] * 5
        for i, _, _, _ in plan:
            per[m[i]["mc_attr_date"] - 1] += 1
        L.append("constexpr u8 kPlMockTypes[5] = {%s};" % ", ".join(map(str, per)))
        self.mock_lines = L
        self.check_slots(plan)

    def check_slots(self, plan):
        """the layers in their order against the slot rendered whole: max error."""
        worst = 0.0
        for i, g, sp, hers in plan:
            whole = sm.plan_card(self.m, i, g, sp, hers)
            cv = np.zeros_like(whole)
            ids = {s[0]: s for s in self.pak.sprites}
            tids = {s[0]: s for s in self.txt.sprites}

            def put(spr):
                name, fmt, w, h, ox, oy, data, p = spr
                gc.over(cv, p, ox, oy)
            put(ids["PL_SLOT_A"])
            put(tids["LP_%d" % g])
            if hers:
                put(ids["PL_ARROW"])
            put(ids["PL_CAT_%d" % (self.m[i]["mc_attr_date"] - 1)])
            put(ids["PL_SLOT_B"])
            put(tids["NAME_%d" % self.name_of[i]])
            put(ids["PL_FACE_%d" % (3 if sp else 2)])
            cx, cy = slot_cell_pos(*self.slot_size)
            gc.over(cv, tids["THUMB_%d" % i][7], cx, cy)
            worst = max(worst, float(np.abs(cv - whole).max()))
        print("slot layers vs the mock's plan_card: max error %.4f (of 1.0)" % worst)
        if worst > 2.0 / 255:
            raise SystemExit("the slot layers do not compose the mock's slot")

    def write(self):
        os.makedirs(UI, exist_ok=True)
        n1 = self.pak.write(os.path.join(UI, "plan.pak"))
        n2 = self.txt.write(os.path.join(UI, "plan_text.pak"))
        n3 = self.dlg.write(os.path.join(UI, "plan_dlg.pak"))
        print("plan_dlg.pak %d bytes, %d sprites" % (n3, len(self.dlg.sprites)))
        n4 = self.lock.write(os.path.join(UI, "plan_lock.pak"))
        print("plan_lock.pak %d bytes, %d sprites" % (n4, len(self.lock.sprites)))
        L = ["// Generated by plugin/tools/gen/gen_plan_ui.py - do not edit.",
             "// EVERY's デートプラン編集 (level12).",
             "enum PlanSprite : u16 {"] + ["    %s = %d," % (s[0], k) for k, s in enumerate(self.pak.sprites)] + \
            ["    PL_SPRITE_COUNT = %d};" % len(self.pak.sprites)]
        L.append("constexpr u32 PLT_COUNT = %d;          // plan_text.pak sprites" % len(self.txt.sprites))
        L += ["enum PlanDlgSprite : u16 {"] + ["    %s = %d," % (sp[0], k) for k, sp in enumerate(self.dlg.sprites)] +             ["    PLD_SPRITE_COUNT = %d};" % len(self.dlg.sprites)]
        L += ["enum PlanLockSprite : u16 {"] + ["    %s = %d," % (sp[0], k) for k, sp in enumerate(self.lock.sprites)] +              ["    PLK_SPRITE_COUNT = %d};" % len(self.lock.sprites)]
        L.append("constexpr u32 PLT_NAME = %d, PLT_LP = %d, PLT_THUMB = %d, PLT_SPOT = %d, PLT_PAGE = %d, PLT_BAND_REF = %d;"
                 % (self.name_base, self.lp_base, self.thumb_base, self.spot_base, self.pg_base, self.band_ref))
        L.append("constexpr int PL_LP_MAX = %d, PL_PAGE_MAX = %d, PL_SPOT_FIRST = %d, PL_SPOT_END = %d;"
                 % (LP_MAX, PAGE_MAX, SPOTS[0], SPOTS[1]))
        L.append("constexpr u16 kPlTot[9][3] = {%s};   // TOT n/s, s 6..8" % ", ".join(
            "{%s}" % ", ".join(str(self.tot_ids[(n, s)]) for s in range(6, 9)) for n in range(9)))
        L.append("constexpr u16 kPlCat[5][4] = {%s};   // a type's count 0..3" % ", ".join(
            "{%s}" % ", ".join(str(self.cat_ids[(a, c)]) for c in range(4)) for a in range(5)))
        L.append("constexpr u16 kPlName[%d] = {%s};   // card -> its name's sprite (PLT_NAME +)"
                 % (len(self.name_of), ", ".join(map(str, self.name_of))))
        L.append("constexpr int PL_SLOT_W = %d, PL_SLOT_H = %d;" % self.slot_size)
        L.append("constexpr s16 kPlSlotXY[8][2] = {%s};   // a slot's top-left (gg.centered of the node)" % ", ".join(
            "{%d, %d}" % (int(round(x - self.slot_size[0] / 2.0)), int(round(y - self.slot_size[1] / 2.0)))
            for x, y in self.slot_xy))
        L += self.inc + self.mock_lines
        os.makedirs(os.path.dirname(INC), exist_ok=True)
        open(INC, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
        print("plan.pak %d bytes, %d sprites; plan_text.pak %d bytes, %d sprites; %s"
              % (n1, len(self.pak.sprites), n2, len(self.txt.sprites), INC))


def render_lock_line(pd, n):
    """the lock dialog's progress line alone (the other nodes keep their layout, draw nothing)."""
    return pd.render_node(pd.open_condition_tree(n), pd.dialog_scale(), (pd.LOCK_W, pd.LOCK_H), only="rest")


def main():
    b = Build()
    b.top()
    b.slots()
    b.texts()
    b.bottom()
    b.dialog()
    b.mock_case()
    b.write()
    lay.write_elements("gen_plan_ui")


if __name__ == "__main__":
    main()
