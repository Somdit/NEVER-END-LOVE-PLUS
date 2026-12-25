# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws the school's daily lists."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs

import growth_mock as gm
import cards_sub_mock as csm
import interrupt_mock as im
import gen_cards_ui as gc
import gen_gacha_ui as gg
import layout as lay
import every_growth as eg
import school_mock as sm
import schoolux_mock as sx

S, BW, BH, TW, TH = gm.S, gm.BW, gm.BH, gm.TW, gm.TH
F_UNLOCK = "54e886b311533534aa7402dc61acd693"
UNLOCK_H = 240.0
PAD = sx.PAD
loc = csm.loc

BEFORE_TABS = ("毎日", "いつでも", "期間限定")
TABS = {
    "spot": (loc("LABEL_SchoolMissionSelect_Tab_Normal", "スポット"), loc("LABEL_SchoolMissionSelect_Tab_Daily", "デイリー"),
             loc("LABEL_SchoolMissionSelect_Tab_Event", "限定")),
    "weekly": ("毎週", loc("LABEL_SchoolMissionSelect_Tab_Daily", "デイリー"), loc("LABEL_SchoolMissionSelect_Tab_Event", "限定")),
    "weekly_old": ("毎週", "毎日", "期間限定"),
}
PAGES = [1, 2, 3, 4, 5]
DAILY, WEEKLY, LIMITED = 1, 0, 2


def tab_bar(labels, active, balloon=False, balloon_x=-226.0):
    """level65's ThreeKindTab with `labels` on Toggle1..3, toggle `active` on."""
    act = {"Badges": balloon, "Badges/Badge": False, "Badges/DailyInfo": balloon}
    txt = {}
    for k in range(3):
        act["Toggle%d/Background/ActiveImage" % (k + 1)] = k == active
        act["Toggle%d/Background/ActiveImage/Label" % (k + 1)] = k == active
        txt["Toggle%d/Background/Label" % (k + 1)] = labels[k]
        txt["Toggle%d/Background/ActiveImage/Label" % (k + 1)] = labels[k]
    return gm.prefab("level65", path=csm.LEVEL65 + "/ThreeKindTabPosition/ThreeKindTab", pad=PAD * 3, exact=True,
                     active=act, texts=txt, positions={"Badges/DailyInfo": (balloon_x, 18.0)})


def highest_open(day):
    return max(k for k, o in enumerate(csm.growth_level_open(day)) if o)


def daily_after(P, day, colour, labels, marked):
    """the デイリー page after: the colour's page (1..5 of 5), no balloon, `marked` row with 挑戦中."""
    top = csm.screen_growth(P, day, colour, highest_open(day))[:TH]
    bot = gg.screen(BH, loc("LABEL_SchoolMissionSelect_Title", "スクールチャレンジ選択"))
    gg.panel(bot, *gg.DECK_BOARD)
    sx.place_tab(bot, tab_bar(labels, DAILY))
    open_ = csm.growth_level_open(day)
    for k in range(3):
        node = csm.mission_node(csm.growth_badge(), csm.growth_title(colour, k), csm.growth_picture(colour),
                                locked=not open_[k])
        x, y = (BW - node.shape[1]) // 2, gg.DECK_PANEL.y + 4 + k * (node.shape[0] + 6)
        gc.over(bot, node, x, y)
        if k == marked:
            gc.over(bot, sx.entry_marker(node.shape[1], node.shape[0]), x - PAD, y - PAD)
    csm.pager(bot, lay.Rect(gg.DECK_PANEL.x + 40, gg.DECK_BOARD.y1 - gc.ARROW_H - 4, gg.DECK_PANEL.w - 80,
                            gc.ARROW_H), PAGES.index(colour) + 1, len(PAGES))
    csm.footer(P, bot, tabs=False)
    return top, bot


def unlock_dialog(level, day):
    rest = eg.GROWTH_UNLOCK_DAYS[level] - day
    text = ("スクールチャレンジを%d日プレイすることで、\nこのチャレンジは解放されます。\n%s"
            % (eg.GROWTH_UNLOCK_DAYS[level], loc("LABEL_Mission_LimitTitle_Day", "あと{0}日").replace("{0}", str(rest))))
    d = gm.load(F_UNLOCK)
    gm.edit(d, active={"Content/Message": False}, texts={"UnlockConditionTextBg/UnlockConditionText": text})
    gm.graft(d.find("Footer/CloseButtonPosition"), gm.ebutton("default", loc("BUTTON_Close", "閉じる")))
    return d


def weekly_list(P, labels, active, balloon=False, balloon_x=-226.0):
    """the weekly list (sx.chal_bottom) with this tab bar, the running level marked."""
    a1, a2 = sm.MOCK["targets"]
    title = "%sと%sを伸ばそう" % (eg.ATTR_JP[a1 - 1], eg.ATTR_JP[a2 - 1])
    bot = gg.screen(BH, loc("LABEL_SchoolMissionSelect_Title", "スクールチャレンジ選択"))
    gg.panel(bot, *csm.CHAL_PANEL)
    sx.place_tab(bot, tab_bar(labels, active, balloon, balloon_x))
    icons = gg.hcat([gc.scaled("icon_school_zokusei_%02d" % a, 20, 20) for a in sm.MOCK["targets"]], gap=2)
    panel = csm.CHAL_PANEL
    for k, lvl in enumerate(csm.LEVEL_JP):
        node = csm.mission_node(lvl, title, icons)
        x, y = (BW - node.shape[1]) // 2, panel.y + 8 + k * (node.shape[0] + gg.u(30))
        gc.over(bot, node, x, y)
        if k == sm.MOCK["level"]:
            gc.over(bot, sx.entry_marker(node.shape[1], node.shape[0]), x - PAD, y - PAD)
    csm.footer(P, bot, tabs=False)
    return bot


def growth_gains(colour, level, plays):
    """expected-value 獲得物一覧 of `plays` 成長チャレンジ plays (rounded; a drop below 0.5 shown once when its chance over the plays reaches 1/2)."""
    d = eg.GROWTH_DROP[level]
    out = [(eg.item_id(1, colour), eg.growth_candy(colour, level) * plays), (eg.item_id(2, colour), d["t2"] * plays)]
    for item, p in ((eg.item_id(3, colour), d["t3"]), (eg.item_id(4, colour), d["t4"]), (eg.ITEM_ENCYCLOPEDIA, d["enc"])):
        n = int(round(p * plays))
        if n:
            out.append((item, n))
    return [(i, n) for i, n in out if n]


def strip(img, h=None):
    """one tab bar on a plain bottom-screen-wide card."""
    cv = gg.screen(gg.u(150) if h is None else h)
    gg.centered(cv, img, BW / 2.0, cv.shape[0] / 2.0)
    return cv


def table_image(md_path, width=760):
    """the numbers markdown as an image (gen_cards_ui text), one line per row."""
    lines = [ln.rstrip("\n") for ln in open(md_path, encoding="utf-8")]
    rows = []
    for ln in lines:
        if ln.startswith("|---"):
            continue
        if ln.startswith("## "):
            rows.append(gc.text_img(ln[3:], 11, gg.INK, bold=True))
        elif ln.startswith("|"):
            cells = [c.strip() for c in ln.strip("|").split("|")]
            rows.append(gc.text_img("   |   ".join(cells), 9, gg.INK))
        else:
            rows.append(gm.blank(10, 6, (1, 1, 1)))
    h = sum(r.shape[0] + 3 for r in rows) + 16
    cv = gm.blank(width, h, (1, 1, 1))
    y = 8
    for r in rows:
        gc.over(cv, r, 8, y)
        y += r.shape[0] + 3
    return cv


def grid(items, cols, path, gap=14):
    """contact sheet: labelled images in rows of `cols`."""
    rows = [items[i:i + cols] for i in range(0, len(items), cols)]
    cw = max(it.shape[1] for it in items)
    hs = [max(it.shape[0] for it in r) for r in rows]
    out = gm.blank(cols * (cw + gap) + gap, sum(hs) + gap * (len(rows) + 1), (0.85, 0.85, 0.85))
    y = gap
    for r, h in zip(rows, hs):
        for k, it in enumerate(r):
            gc.over(out, it, gap + k * (cw + gap), y)
        y += h + gap
    gm.save(out, path)
    return out


def main(out, numbers=None):
    os.makedirs(out, exist_ok=True)
    c = im.Ctx()
    P = c.P
    sheet = []

    def emit(name, img, caption):
        gm.save(img, os.path.join(out, name + ".png"))
        sheet.append(sx.label(img, caption))

    spot = TABS["spot"]
    tb, bb = sx.grow_screen(P, 21, 0, 1, marked=None, daily_info=True)
    emit("1_daily_before", gm.pair(tb, bb), "1 before: おまかせ page 1/6, balloon")
    ta, ba = daily_after(P, 21, 1, spot, marked=highest_open(21))
    emit("1_daily_after", gm.pair(ta, ba), "1 after: 運動 1/5, default 中級 挑戦中")
    tc, bc = daily_after(P, 21, 2, spot, marked=None)
    emit("1_daily_after_other", gm.pair(tc, bc), "1 after: 知識 2/5 (choice on 運動)")
    tb, bb = sx.grow_screen(P, 1, 0, 0, marked=None, daily_info=True)
    emit("2_locked_before", gm.pair(tb, bb), "2 before: tap 中級 -> sound only")
    ta, ba = daily_after(P, 1, 1, spot, marked=0)
    cv, _ = gm.popup(ba, unlock_dialog(1, 1), UNLOCK_H)
    emit("2_locked_after", gm.pair(ta, cv), "2 after: チャレンジ未解放 あと20日")
    hud = c.hud_top()
    emit("3_rewards_before", gm.pair(hud, sx.chal_bottom(P, c.m, marked=c.level, daily_info=True)),
         "3 before: drops added silently")
    d, h = gm.rewards_dialog(growth_gains(1, 1, 3))
    cv, _ = gm.popup(weekly_list(P, spot, WEEKLY), d, h)
    emit("3_rewards_after", gm.pair(hud, cv), "3 after: 獲得物一覧 once (3 plays 中級 運動)")
    bars = [("4_tabs_before", tab_bar(BEFORE_TABS, 0, balloon=True), "4 before: 毎日|いつでも|期間限定"),
            ("4_tabs_spot", tab_bar(spot, DAILY), "4 option A: スポット|デイリー|限定 (EVERY)"),
            ("4_tabs_weekly", tab_bar(TABS["weekly"], DAILY), "4 option B: 毎週|デイリー|限定"),
            ("4_tabs_weekly_old", tab_bar(TABS["weekly_old"], DAILY), "4 option C: 毎週|毎日|期間限定")]
    tabs_col = []
    for name, img, cap in bars:
        s = strip(img)
        gm.save(s, os.path.join(out, name + ".png"))
        tabs_col.append(sx.label(s, cap))
    stack = gg.vcat(tabs_col, gap=6)
    sheet.append(stack)
    emit("4_list_weekly", gm.pair(hud, weekly_list(P, TABS["weekly"], WEEKLY)), "4 option B on the weekly list")
    grid(sheet, 5, os.path.join(out, "contact_mocks.png"))
    if numbers:
        t = table_image(numbers)
        gm.save(t, os.path.join(out, "numbers.png"))
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
