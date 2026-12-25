# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws the school list's marks and the 期間限定 page."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import growth_mock as gm
import cards_sub_mock as csm
import interrupt_mock as im
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import gen_cards_ui as gc
import gen_gacha_ui as gg
import layout as lay
import every_growth as eg
import school_mock as sm

S, BW, BH, TW, TH = gm.S, gm.BW, gm.BH, gm.TW, gm.TH
F_RAID = "d4459b6935a28b64999899b909418442"
PAD = 8


def selected_marker(w_px, h_px):
    """the デイリー list's selected row: EntryBorder's frame (list_sankachu_frame) without its EntryCaption (挑戦中): a daily only starts when its row is tapped again, so nothing on the list is 'in progress'."""
    hide = {k: False for k in ("RaidBossDataView", "Result", "DecideButtonPosition", "ButtonMask", "DebugView",
                               "EntryBorder/EntryCaption")}
    return gm.prefab(F_RAID, path="RaidBossListItem", size=(w_px / S, h_px / S), pad=PAD, exact=True, active=hide)


def entry_marker(w_px, h_px):
    """EVERY's EntryBorder over a w x h px row: list_sankachu_frame (stretched over the row) and the EntryCaption tab (120 x 30 units at the row's top left, x 10, y -2, pivot (0, 0.5)), its text localized from LABEL_RaidList_EntryCaption (挑戦中)."""
    hide = {k: False for k in ("RaidBossDataView", "Result", "DecideButtonPosition", "ButtonMask", "DebugView")}
    return gm.prefab(F_RAID, path="RaidBossListItem", size=(w_px / S, h_px / S), pad=PAD, exact=True,
                     active=hide)


TAB_LABELS = (csm.loc("LABEL_SchoolMissionSelect_Tab_Daily", "デイリー"), "毎週",
              csm.loc("LABEL_SchoolMissionSelect_Tab_Event", "限定"))


def tab(active, daily_info=False, labels=TAB_LABELS):
    """level65's ThreeKindTab, toggle `active` on, with `labels` (None: the prefab's own, as the images made before the labels were decided)."""
    act = {"Badges": daily_info, "Badges/Badge": False, "Badges/DailyInfo": daily_info}
    texts = {}
    for k in range(3):
        act["Toggle%d/Background/ActiveImage" % (k + 1)] = k == active
        act["Toggle%d/Background/ActiveImage/Label" % (k + 1)] = k == active
        if labels:
            texts["Toggle%d/Background/Label" % (k + 1)] = labels[k]
            texts["Toggle%d/Background/ActiveImage/Label" % (k + 1)] = labels[k]
    return gm.prefab("level65", path=csm.LEVEL65 + "/ThreeKindTabPosition/ThreeKindTab", pad=PAD * 3, exact=True,
                     active=act, texts=texts, positions={"Badges/DailyInfo": (-226.0, 18.0)})


def tab_old(active, daily_info=False):
    """the tab bar as the images made before the labels were decided drew it."""
    return tab(active, daily_info, labels=None)


def place_tab(bot, img):
    gg.centered(bot, img, gg.DECK_COUNT.cx, gg.DECK_COUNT.cy)


def chal_bottom(P, m, marked=None, daily_info=False, selected=None):
    """the weekly list (いつでも) as the run time draws it: no focus frame."""
    a1, a2 = sm.MOCK["targets"]
    title = "%sと%sを伸ばそう" % (eg.ATTR_JP[a1 - 1], eg.ATTR_JP[a2 - 1])
    bot = gg.screen(BH, csm.loc("LABEL_SchoolMissionSelect_Title", "スクールチャレンジ選択"))
    gg.panel(bot, *csm.CHAL_PANEL)
    place_tab(bot, tab(1, daily_info))
    icons = gg.hcat([gc.scaled("icon_school_zokusei_%02d" % a, 20, 20) for a in sm.MOCK["targets"]], gap=2)
    panel = csm.CHAL_PANEL
    for k, lvl in enumerate(csm.LEVEL_JP):
        node = csm.mission_node(lvl, title, icons)
        x, y = (BW - node.shape[1]) // 2, panel.y + 8 + k * (node.shape[0] + gg.u(30))
        gc.over(bot, node, x, y)
        if k == marked:
            gc.over(bot, entry_marker(node.shape[1], node.shape[0]), x - PAD, y - PAD)
        elif k == selected:
            gc.over(bot, selected_marker(node.shape[1], node.shape[0]), x - PAD, y - PAD)
    csm.footer(P, bot, tabs=False)
    return bot


def grow_screen(P, day, colour, level, marked=None, daily_info=False):
    """the 毎日 page (csm.screen_growth) without its focus frame (the run time draws none)."""
    pair = csm.screen_growth(P, day, colour, level)
    top = pair[:TH]
    bot = gg.screen(BH, csm.loc("LABEL_SchoolMissionSelect_Title", "スクールチャレンジ選択"))
    gg.panel(bot, *gg.DECK_BOARD)
    place_tab(bot, tab(0, daily_info))
    open_ = csm.growth_level_open(day)
    for k in range(3):
        node = csm.mission_node(csm.growth_badge(), csm.growth_title(colour, k), csm.growth_picture(colour),
                                locked=not open_[k])
        x, y = (BW - node.shape[1]) // 2, gg.DECK_PANEL.y + 4 + k * (node.shape[0] + 6)
        gc.over(bot, node, x, y)
        if k == marked:
            gc.over(bot, entry_marker(node.shape[1], node.shape[0]), x - PAD, y - PAD)
    csm.pager(bot, lay.Rect(gg.DECK_PANEL.x + 40, gg.DECK_BOARD.y1 - gc.ARROW_H - 4, gg.DECK_PANEL.w - 80,
                            gc.ARROW_H), csm.GROWTH_PAGES.index(colour) + 1, len(csm.GROWTH_PAGES))
    csm.footer(P, bot, tabs=False)
    return top, bot


def limited_bottom(P, message):
    """the 期間限定 page: the tab on Toggle3."""
    bot = limited_page(message)
    csm.footer(P, bot, tabs=False)
    return bot


def limited_page(message):
    """limited_bottom without the footer's back button (gen_school_ui bakes the button on its own)."""
    bot = gg.screen(BH, csm.loc("LABEL_SchoolMissionSelect_Title", "スクールチャレンジ選択"))
    gg.panel(bot, *csm.CHAL_PANEL)
    place_tab(bot, tab(2))
    if message:
        p = csm.CHAL_PANEL
        msg = gm.prefab("sharedassets65.assets", path="MissionListNode", size=(p.w / S, p.h / S), pad=0, exact=True,
                        active={"background": False, "Scroll View": False, "NoMissionMessage": True})
        gg.centered(bot, msg, p.x + p.w / 2.0, p.y + p.h / 2.0)
    return bot


def label(img, text):
    lab = gc.text_img(text, 9, gg.INK, bold=True)
    out = gm.blank(img.shape[1], img.shape[0] + lab.shape[0] + 8, (1, 1, 1))
    gc.over(out, lab, 4, 2)
    gc.over(out, img, 0, lab.shape[0] + 8)
    return out


def side(before, after, path):
    gap = 16
    h = max(before.shape[0], after.shape[0])
    out = gm.blank(before.shape[1] + after.shape[1] + gap, h, (0.85, 0.85, 0.85))
    gc.over(out, before, 0, 0)
    gc.over(out, after, before.shape[1] + gap, 0)
    gm.save(out, path)


def main(out):
    os.makedirs(out, exist_ok=True)
    c = im.Ctx()
    P, m = c.P, c.m
    hud = c.hud_top()
    lvl = c.level
    b = gm.pair(hud, chal_bottom(P, m))
    a = gm.pair(hud, chal_bottom(P, m, marked=lvl, daily_info=True))
    gm.save(b, os.path.join(out, "1a_running_list_before.png"))
    gm.save(a, os.path.join(out, "1a_running_list_after.png"))
    side(label(b, "before (run time)"), label(a, "after (proposal)"), os.path.join(out, "1a_running_list_compare.png"))
    tb, bb = grow_screen(P, 21, 1, 1)
    ta, ba = grow_screen(P, 21, 1, 1, marked=1, daily_info=True)
    b, a = gm.pair(tb, bb), gm.pair(ta, ba)
    gm.save(b, os.path.join(out, "1b_daily_before.png"))
    gm.save(a, os.path.join(out, "1b_daily_after.png"))
    side(label(b, "before (run time)"), label(a, "after (proposal)"), os.path.join(out, "1b_daily_compare.png"))
    tc, bc = grow_screen(P, 21, 2, 1, marked=None, daily_info=True)
    gm.save(gm.pair(tc, bc), os.path.join(out, "1c_daily_other_page_after.png"))
    top_plain = gg.screen(TH)
    b = gm.pair(hud, chal_bottom(P, m))
    a = gm.pair(top_plain, limited_bottom(P, True))
    gm.save(a, os.path.join(out, "3_limited_after.png"))
    side(label(b, "before: tap 期間限定 -> no change"), label(a, "after: 期間限定 page"),
         os.path.join(out, "3_limited_compare.png"))
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(local_paths.WORK, "plugin", "host_schoolux"))
