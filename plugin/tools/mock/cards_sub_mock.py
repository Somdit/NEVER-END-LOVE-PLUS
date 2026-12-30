# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws the card mode's secondary screens."""
import os
import re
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
import gen_cards_ui as gc
import gen_gacha_ui as gg
import layout as lay
import every_growth as eg
import every_school as es
import school_mock as sm

S, BW, BH, TW, TH = gc.S, gc.BW, gc.BH, gc.TW, gc.TH
OUT = os.path.join(local_paths.WORK, "cards", "sub_mock")
REF = os.path.join(local_paths.WORK, "every_ref", "user_school")
u = gg.u
INK, WHITE = gg.INK, gg.WHITE
KIND_ICON = {1: "icon_school_kagaku_command", 2: "icon_school_benkyou_command", 3: "icon_school_bijyutu_command",
             4: "icon_school_ongaku_command", 5: "icon_school_undou_command", 6: "icon_school_bukatu_command",
             7: "icon_school_iinkai_command", 8: "icon_school_baito_command", 9: "icon_school_ie_benkyou_command",
             10: "icon_school_ie_undou_command", 11: "icon_school_ie_miryoku_command",
             12: "icon_school_ie_hobby_command", 13: "icon_school_ie_gaisyutu_command"}
DETAIL = "SceneSchoolMissionDetail_SceneObject/SceneSchoolMissionDetail/Canvas/Panel/Content/FadeInObjects"
DECKEDIT = "OverlaySceneSchoolDeckEdit_SceneObject/OverlaySceneSchoolDeckEdit/Canvas/Panel/SelectDeck/FadeInObjects"
LEVEL_JP = [n for n, _, _, _ in es.LEVELS]
TYPE_CMD_ICON = ("icon_date_kiku_command", "icon_date_hanasu_command", "icon_date_miru_command",
                 "icon_date_hureau_command", "icon_date_kimeru_command")


class Parts:
    """the card mode's baked sprites and rects (gen_gacha_ui.Build.common: footer tabs, back, buttons, the deck row's rects), read from the build in memory."""

    def __init__(self):
        b = gg.Build()
        b.common()
        self.img = {s[0]: s[7] for s in b.pak.sprites}
        self.rects = {}
        for name, line in b.decls.items.items():
            m = re.search(r"UiRect \w+\{(-?\d+), (-?\d+), (-?\d+), (-?\d+)\}", line)
            if m:
                self.rects[name] = lay.Rect(*[int(v) for v in m.groups()])
        self.cards = b.cards


def footer(P, cv, active=None, tabs=True):
    """the card mode's footer (cards_gdraw.cpp CmDrawFooterAt): the tabs (gen_gacha_ui.FOOT_TABS) at FOOT_TAB_X + k x FOOT_TAB_W, the active one (a CmTab id) at full alpha with the pink bar, the others at 120 / 255."""
    if tabs:
        for k, tab in enumerate(gg.FOOT_TABS):
            x = gg.FOOT_TAB_X + k * gg.FOOT_TAB_W
            gc.over(cv, P.img["FOOT_PLATE"], x, gg.FOOT_Y)
            gc.over(cv, P.img["FOOT_%d" % k] * (1.0 if tab == active else 120 / 255.0), x, gg.FOOT_Y)
            if tab == active:
                bar = np.zeros((2, gg.FOOT_TAB_W - 9, 4))
                bar[...] = (0xD8 / 255.0, 0x2F / 255.0, 0x88 / 255.0, 1.0)
                gc.over(cv, bar, x + 4, gg.FOOT_Y + 21)
    gc.over(cv, P.img["BACK"], 6, gg.FOOT_Y + 1)


def default_button(label, w=130, h=64):
    """EVERY's btn_default (gen_gacha_ui.shadow_button) with a one- or two-line label, its ink centred on the face (the shadow below excluded)."""
    b = gg.shadow_button("btn_default", u(w), u(h))
    lines = [gc.text_img(ln, 8, INK, bold=True) for ln in label.split("\n")]
    lay.place(b, gg.vcat(lines, gap=1) if len(lines) > 1 else lines[0], lay.Rect(0, 0, u(w), u(h)))
    return b


def primary_button(label, w, h):
    """EVERY's btn_primary (shadow_button) with its label's ink centred on the face."""
    b = gg.shadow_button("btn_primary", u(w), u(h))
    lay.place(b, gc.text_img(label, 9, WHITE, bold=True), lay.Rect(0, 0, u(w), u(h)))
    return b


def loc(key, fallback, lines=False):
    t = gm.ed.loc(key, fallback).replace("\r\n", "\n")
    return t if lines else t.replace("\n", "")


def deck_tabs(fn, path):
    """the five deck tabs (FiveKindTab_s with デッキ１..５, the first one active)."""
    act = {"Toggle%d/Background/ActiveImage" % k: False for k in range(2, 6)}
    act["Toggle1/Background/ActiveImage/Label"] = True
    txt = {"Toggle%d/Background/Label" % k: "デッキ" + "１２３４５"[k - 1] for k in range(1, 6)}
    txt["Toggle1/Background/ActiveImage/Label"] = "デッキ１"
    return gm.prefab(fn, path=path, pad=0, active=act, texts=txt, exact=True)


def pager(cv, rect, page, pages):
    """the list's pager row: btn_left / btn_right at the rect's ends, n/m ink-centred between."""
    gc.over(cv, gc.scaled("btn_left", gc.ARROW_W, gc.ARROW_H), rect.x, rect.y)
    gc.over(cv, gc.scaled("btn_right", gc.ARROW_W, gc.ARROW_H), rect.x1 - gc.ARROW_W, rect.y)
    lay.place(cv, gc.text_img("%d/%d" % (page, pages), 8, INK), rect)


def card_grid(P, cv, ids, marked=(), focus=0, rows=4, panel=None, pages=1, exact=False):
    """the card mode's list (cards_gdraw.cpp DeckList): cells of gen_cards_ui.cell_image on layout.list_layout, 編成中 bands on the marked cards (the run time's pink band), the selection frame, the pager."""
    panel = panel or gg.DECK_PANEL
    grid, prow = lay.list_layout(panel, 5, rows, gc.CELL, 4, gc.ARROW_H)
    band = np.zeros((11, gc.CELL, 4))
    band[...] = (0xB0 / 255.0, 0x26 / 255.0, 0x6F / 255.0, 0xD0 / 255.0)
    for k, i in enumerate(ids[:5 * rows]):
        x, y = grid.x + (k % 5) * (gc.CELL + 4), grid.y + (k // 5) * (gc.CELL + 4)
        gc.over(cv, gc.cell_image(P.cards[i]), x, y)
        if k == focus:
            gc.over(cv, gc.nine_px("datecommand_select_frame", gc.CELL + 6, gc.CELL + 6, scale=0.25), x - 3, y - 3)
        if i in marked:
            gc.over(cv, band, x, y + gc.CELL - 11)
            gg.centered(cv, P.img["T_INDECK"], x + gc.CELL / 2.0, y + gc.CELL - 6)
    if exact:
        pager(cv, prow, 1, pages)
        return
    gc.over(cv, gc.scaled("btn_left", gc.ARROW_W, gc.ARROW_H), prow.x, prow.y)
    gc.over(cv, gc.scaled("btn_right", gc.ARROW_W, gc.ARROW_H), prow.x1 - gc.ARROW_W, prow.y)
    gg.centered(cv, gc.text_img("1/%d" % pages, 8, INK), prow.cx, prow.cy)


def mission_node(level, title, picture=None, locked=False):
    n, r = gm.prefab("sharedassets65.assets", path="MissionNode", pad=0, exact=True,
                     texts={"TypeText": level, "TitleText": title},
                     active={"Progress": False, "NeedStamina": False, "CampaignBadges": False, "Summary": False,
                             "ClearRank": False, "Lock_open": False, "New_effects": False, "LockRoot": locked},
                     rects=["MissionNode/Image", "MissionNode/TypeBg"])
    if picture is not None:
        if locked:
            picture = gm.dim(picture, 0.5)
        lay.place(n, picture, picture_slot(r), box=lay.opaque(picture))
    return n


def picture_slot(r):
    """the visible square of MissionNode's picture: its Image rect (6..182 units) up to TypeBg's left edge (140 units)."""
    img, badge = r["MissionNode/Image"], r["MissionNode/TypeBg"]
    return lay.Rect(img.x, img.y, min(img.x1, badge.x) - img.x, img.h)


def info_row(icon, label, value=None, value_color=None):
    """an OURS detail row on list_contents_bg (690 units x 30 px): inside the sprite's border, the icon in a square at the left, the label left-aligned after it, the value right-aligned."""
    row = gc.nine_px("list_contents_bg", u(690), 30)
    _, (bl, bb, br, bt) = gc.sprite("list_contents_bg")
    inner = lay.Rect(bl * S, bt * S, row.shape[1] - (bl + br) * S, row.shape[0] - (bt + bb) * S)
    cell = lay.Rect(inner.x, 0, inner.h + 2 * bt * S, row.shape[0])
    if icon is not None:
        lay.place(row, icon, cell, box=lay.opaque(icon))
    lay.place(row, gc.text_img(label, 8, INK, bold=True), lay.Rect(cell.x1, inner.y, inner.x1 - cell.x1, inner.h),
              halign=0)
    if value is not None:
        lay.place(row, gc.text_img(value, 8, value_color or gm.TEAL, bold=True), inner, halign=2)
    return row


def mission_top(level, title, focus_targets):
    top = gg.screen(TH)
    hide = ["DecksPane", "ButtonsPane", "TabPane", "StartButtonPane", "DetailButtonPosition"]
    b1, b2 = sm.MOCK["bonus"]
    icon = "InformationBg/CommandBg/CommandIcon"
    ui = gm.prefab("level67", path=DETAIL, size=(750, TH / S), pad=0, active={k: False for k in hide}, exact=True,
                   sprites={"SpecialBonusInfo01/" + icon: KIND_ICON[b1], "SpecialBonusInfo02/" + icon: KIND_ICON[b2]},
                   sizes={"SpecialBonusInfo01/" + icon: (51, 51), "SpecialBonusInfo02/" + icon: (51, 51)},
                   texts={"QuestTitlePane/TitleText": title, "TypeBg/TypeText": level,
                          "SpecialBonusInfo01/InformationBg/CommandNameBg/CommandNameText": es.KINDS[b1],
                          "SpecialBonusInfo02/InformationBg/CommandNameBg/CommandNameText": es.KINDS[b2],
                          "BonusValueText": loc("LABEL_SchoolMissionSelect_BonusValueFormat", "+{0}%").replace(
                              "{0}", str(es.MISSION["bonus_pct"]))},
                   positions={"QuestTitlePane": (0, 520), "SpecialPane": (0, 330)})
    gc.over(top, ui, (TW - ui.shape[1]) // 2, 0)
    for k, (a, goal) in enumerate(zip(focus_targets, sm.goals())):
        row = info_row(gc.scaled("icon_school_zokusei_%02d" % a, 20, 20), "%sの目標" % eg.ATTR_JP[a - 1],
                       "%d pt" % goal)
        gg.centered(top, row, TW / 2.0, 170 + 38 * k)
    return top


def deck_row(m, i):
    """EVERY's CardSchoolDeck row (sharedassets70, 620 x 143): the card cell, the name band in its girl's colour, メイン / サブ kinds with their values."""
    if i is None:
        return gm.prefab("sharedassets70.assets", path="CardSchoolDeck", pad=0, exact=True,
                         active={"Setting": False, "NoSetting": True, "DisableBG": False, "ButtonMask": False})
    c = m[i]
    girl = ("manaka", "rinko", "nene")[eg.girl_of(c)]
    texts = {"Setting/CardName/Name": c["card_name"],
             "MainCommand/Value": "%d%%" % (c["mc_school_main_val"] // 100),
             "SubCommand/Value": "%d%%" % (c["mc_school_sub_val"] // 100) if c["mc_school_sub_kind"] else "-"}
    n = gm.prefab("sharedassets70.assets", path="CardSchoolDeck", pad=0, texts=texts, exact=True,
                  sprites=dict({"CardNameBG": "deck_hensei_cardname_bg_" + girl,
                                "MainCommand/KindBG/KindIcon": KIND_ICON[c["mc_school_main_kind"]]},
                               **({"SubCommand/KindBG/KindIcon": KIND_ICON[c["mc_school_sub_kind"]]}
                                  if c["mc_school_sub_kind"] else {})),
                  active={"DisableBG": False, "NoSetting": False, "ButtonMask": False,
                          "EventSpecialCommand01": False, "EventSpecialCommand02": False})
    gm.centered(n, gc.cell_image(Parts.cards_cache[i]), (310 - 240) * S, n.shape[0] / 2.0)
    return n


def screen_challenge(P, m, focus=1):
    """スクールチャレンジ選択 (level65) from home page 2: the week's mission at its three levels as MissionNode rows on the card mode's list panel."""
    a1, a2 = sm.MOCK["targets"]
    title = "%sと%sを伸ばそう" % (eg.ATTR_JP[a1 - 1], eg.ATTR_JP[a2 - 1])
    top = mission_top(LEVEL_JP[focus], title, sm.MOCK["targets"])
    bot = gg.screen(BH, loc("LABEL_SchoolMissionSelect_Title", "スクールチャレンジ選択"))
    tab, _r = challenge_tab(1)
    gg.centered(bot, tab, gg.DECK_COUNT.cx, gg.DECK_COUNT.cy)
    panel = CHAL_PANEL
    gg.panel(bot, *panel)
    icons = gg.hcat([gc.scaled("icon_school_zokusei_%02d" % a, 20, 20) for a in sm.MOCK["targets"]], gap=2)
    for k, lvl in enumerate(LEVEL_JP):
        node = mission_node(lvl, title, icons)
        y = panel.y + 8 + k * (node.shape[0] + u(30))
        gc.over(bot, node, (BW - node.shape[1]) // 2, y)
        if k == focus:
            gc.over(bot, gc.nine_px("datecommand_select_frame", node.shape[1] + 6, node.shape[0] + 6, scale=0.25),
                    (BW - node.shape[1]) // 2 - 3, y - 3)
    footer(P, bot, tabs=False)
    return gm.pair(top, bot)


LEVEL65 = "SceneSchoolMissionSelect_SceneObject/SceneSchoolMissionSelect/Canvas/Panel/CanvasGroup/Content/FadeInObjects"
CHAL_PANEL = gg.DECK_BOARD


def challenge_tab(active):
    """level65's ThreeKindTab (毎日 / いつでも / 期間限定) with toggle `active` (0-based) on: (image, its toggles' px rects in the image, [Toggle1, Toggle2, Toggle3])."""
    act = {"Badges": False}
    for k in range(3):
        act["Toggle%d/Background/ActiveImage" % (k + 1)] = k == active
        act["Toggle%d/Background/ActiveImage/Label" % (k + 1)] = k == active
    img, r = gm.prefab("level65", path=LEVEL65 + "/ThreeKindTabPosition/ThreeKindTab", pad=0, exact=True, active=act,
                       rects=["Toggle1", "Toggle2", "Toggle3"])
    return img, [r["Toggle%d" % (k + 1)] for k in range(3)]


def tab_hits(img, rs):
    """a tab row's toggles (px rects in its image) on the bottom screen, centred on DECK_COUNT as the screens place it."""
    x0 = int(round(gg.DECK_COUNT.cx - img.shape[1] / 2.0))
    y0 = int(round(gg.DECK_COUNT.cy - img.shape[0] / 2.0))
    return [(int(round(x0 + r.x)), int(round(y0 + r.y)), int(round(r.w)), int(round(r.h))) for r in rs]


def challenge_tab_hits(active):
    return tab_hits(*challenge_tab(active))


GROWTH_PAGES = [0, 1, 2, 3, 4, 5]


def growth_level_open(day):
    """the 成長チャレンジ levels open on school play day `day` (every_growth.GROWTH_UNLOCK_DAYS, OURS)."""
    return [day >= d for d in eg.GROWTH_UNLOCK_DAYS]


def growth_badge():
    """the badge text of every 成長チャレンジ row: EVERY's category label, not a level."""
    return loc("LABEL_SchoolMissionSelect_MissionType_Daily", "デイリー")


def growth_title(colour, level):
    """a row's title: the level, then the mission's name (OURS format: EVERY keeps the difficulty in the server data, LevelInfo.levelName / MissionInfo.missionName, with no client-side format to copy), e.g."""
    name = "おまかせ" if not colour else "%sの成長チャレンジ" % eg.ATTR_JP[colour - 1]
    return "%s %s" % (LEVEL_JP[level], name)


def growth_picture(colour):
    """the picture slot of a 成長チャレンジ row: the colour's candy."""
    if colour:
        return gc.scaled("icon_shojisozai_%d" % (200000000 + eg.item_id(1, colour)), 24, 24)
    ic = [gc.scaled("icon_school_zokusei_%02d" % (j + 1), 14, 14) for j in range(4)]
    return gg.vcat([gg.hcat(ic[:2], gap=2), gg.hcat(ic[2:], gap=2)], gap=2)


def screen_growth(P, day, colour, level):
    page = GROWTH_PAGES.index(colour)
    open_ = growth_level_open(day)
    top = gg.screen(TH)
    hide = ["DecksPane", "ButtonsPane", "TabPane", "StartButtonPane", "DetailButtonPosition", "SpecialPane"]
    ui = gm.prefab("level67", path=DETAIL, size=(750, TH / S), pad=0, active={k: False for k in hide}, exact=True,
                   texts={"QuestTitlePane/TitleText": growth_title(colour, level), "TypeBg/TypeText": growth_badge()},
                   positions={"QuestTitlePane": (0, 520)})
    gc.over(top, ui, (TW - ui.shape[1]) // 2, 0)
    info = gm.prefab("sharedassets65.assets", path="LevelNodeGrow/Background/Info", size=(690, 61), pad=0, exact=True,
                     texts={"Rest/CountText": loc("LABEL_LevelNodeGrow_Info_RestCountFormat", "{0}回").replace(
                         "{0}", str(eg.GROWTH_PLAYS_PER_DAY)),
                         "Reset/TimeText": loc("LABEL_LevelNodeGrow_Info_LimitTimeFormatHour", "あと{0}時間").replace("{0}", "5")})
    gg.centered(top, info, TW / 2.0, 100)
    drop = eg.GROWTH_DROP[level]
    if colour:
        lines = [(eg.item_id(1, colour), eg.growth_candy(colour, level)), (eg.item_id(2, colour), drop["t2"])]
        rows = [info_row(gc.scaled("icon_shojisozai_%d" % (200000000 + it), 22, 22), eg.item_name(it), "×%d" % n)
                for it, n in lines if n]
        chances = [(eg.item_id(3, colour), drop["t3"]), (eg.item_id(4, colour), drop["t4"]),
                   (eg.ITEM_ENCYCLOPEDIA, drop["enc"])]
        rows += [info_row(gc.scaled("icon_shojisozai_%d" % (200000000 + it), 22, 22), eg.item_name(it),
                          "%d%%" % round(p * 100)) for it, p in chances if p]
    else:
        rows = [info_row(None, "ターンの属性の色")]
    for k, row in enumerate(rows):
        gg.centered(top, row, TW / 2.0, 150 + 34 * k)
    bot = gg.screen(BH, loc("LABEL_SchoolMissionSelect_Title", "スクールチャレンジ選択"))
    tab = gm.prefab("level65", path=LEVEL65 + "/ThreeKindTabPosition/ThreeKindTab", pad=0, exact=True,
                    active={"Toggle2/Background/ActiveImage": False, "Toggle3/Background/ActiveImage": False,
                            "Badges": False})
    gg.centered(bot, tab, gg.DECK_COUNT.cx, gg.DECK_COUNT.cy)
    gg.panel(bot, *gg.DECK_BOARD)
    for k in range(3):
        node = mission_node(growth_badge(), growth_title(colour, k), growth_picture(colour), locked=not open_[k])
        y = gg.DECK_PANEL.y + 4 + k * (node.shape[0] + 6)
        gc.over(bot, node, (BW - node.shape[1]) // 2, y)
        if k == level:
            gc.over(bot, gc.nine_px("datecommand_select_frame", node.shape[1] + 6, node.shape[0] + 6, scale=0.25),
                    (BW - node.shape[1]) // 2 - 3, y - 3)
    pager(bot, lay.Rect(gg.DECK_PANEL.x + 40, gg.DECK_BOARD.y1 - gc.ARROW_H - 4, gg.DECK_PANEL.w - 80, gc.ARROW_H),
          page + 1, len(GROWTH_PAGES))
    footer(P, bot, tabs=False)
    return gm.pair(top, bot)


def empty_cell():
    """an empty slot of the deck select's card row: EVERY's DeckSelectCardInfo/NoCardInfoRoot (sharedassets67), its Image deck_card_misettei_bg stretched over the 130-unit cell (a simple image: scaled whole)."""
    return gc.scaled("deck_card_misettei_bg", gc.CELL, gc.CELL)


def empty_plate():
    """a bonus plate with no kind: EVERY's BonusInfo/NoInformationBg (deck_command_misettei_bg, sliced, stretched over the BonusInfo) at our plate's size."""
    return gc.nine_px("deck_command_misettei_bg", u(330), 14)


SCHOOL_PICTURE = "school_deck_hensei_bg"
LINE_UP, LINE_UNDER = "horizontal_line_deck_up", "horizontal_line_deck_under"
LINE_H = 2


def _picture(w_units=1000.0, h_units=810.0):
    return gc.scaled(SCHOOL_PICTURE, int(round(w_units * S)), int(round(h_units * S)))


def select_backdrop(cv, board, panel_bottom):
    """スクールデッキ選択's deck band (level67 DeckBgPane) on the bottom screen, in place of the list panel: PopupBG (OURS: the card mode's list panel, as before) from the band's top to panel_bottom, behind the button row."""
    gg.panel(cv, board.x, board.y, board.w, panel_bottom - board.y)
    pic = _picture()
    x = int(round(BW / 2.0 - pic.shape[1] / 2.0 - 1 * S))
    y = int(round(board.y - 6 * S))
    band = np.zeros((board.h, BW, 4))
    gc.over(band, pic, x, y - board.y)
    gc.over(cv, band, 0, board.y)
    gc.over(cv, gc.scaled(LINE_UP, BW, LINE_H), 0, board.y - LINE_H)
    gc.over(cv, gc.scaled(LINE_UNDER, BW, LINE_H), 0, board.y1)


EDIT_PILL_TO_LINE = 1.8


def edit_backdrop(cv, pill_cy):
    """スクールデッキ編集's top screen (level70 SelectDeck/MoveObjects): BG school_deck_hensei_bg (centre y 77) between Over (478) and Under (-324), full width, placed from the deck name pill's centre pill_cy (px)."""
    over_cy = pill_cy + EDIT_PILL_TO_LINE * S
    pic = _picture()
    gc.over(cv, pic, int(round(TW / 2.0 - pic.shape[1] / 2.0)), int(round(over_cy + (478 - 77) * S - pic.shape[0] / 2.0)))
    gc.over(cv, gc.scaled(LINE_UP, TW, LINE_H), 0, int(round(over_cy - LINE_H / 2.0)))
    gc.over(cv, gc.scaled(LINE_UNDER, TW, LINE_H), 0, int(round(over_cy + 802 * S - LINE_H / 2.0)))


def school_deck(k=0, disabled=False):
    """level70's SchoolDeck (the name pill; the rows are drawn apart) and its pill's rect."""
    return gm.prefab("sharedassets70.assets", path="SchoolDeck", pad=0, texts={"DeckNamePane/Name": "デッキ" + "１２３４５"[k]},
                     active={"DisableBG": disabled, "SchoolRestrictDialogRoot": False}, exact=True, rects=["DeckNamePane/BG"])


def edit_pill_cy(cy):
    """the pill's centre on the top screen with SchoolDeck centred at cy (gg.centered's rounding)."""
    sd, found = school_deck()
    r = found["DeckNamePane/BG"]
    return int(round(cy - sd.shape[0] / 2.0)) + r.y + r.h / 2.0


def select_panel_bottom(row_y):
    """PopupBG's bottom under the button row: EVERY's 38 units below the buttons (PopupBG bottom -311.6, ButtonsPane -241 - 32.5)."""
    return row_y + gg.u(64) + gg.u(38)


def screen_deck_select(P, m, deck, pad=False):
    """スクールデッキ選択: top = the mission."""
    a1, a2 = sm.MOCK["targets"]
    top = mission_top(LEVEL_JP[sm.MOCK["level"]], "%sと%sを伸ばそう" % (eg.ATTR_JP[a1 - 1], eg.ATTR_JP[a2 - 1]),
                      sm.MOCK["targets"])
    bot = gg.screen(BH, loc("LABEL_SchoolMissionDetail_Title", "スクールデッキ選択"))
    gg.centered(bot, deck_tabs("level67", DETAIL + "/TabPane/FiveKindTab_s"), gg.DECK_COUNT.cx, gg.DECK_COUNT.cy)
    board = lay.Rect(3, 60, 234, 140)
    select_backdrop(bot, board, select_panel_bottom(board.y1 + 5))
    band = gc.nine_px("caption_deck_bg", u(414), u(42))
    bx = (BW - band.shape[1]) // 2
    gc.over(bot, band, bx, board.y + 5)
    lay.place(bot, gc.text_img("デッキ１", 8, WHITE, bold=True), lay.Rect(bx, board.y + 5, band.shape[1], band.shape[0]))
    gx = (BW - (5 * gc.CELL + 4 * 4)) // 2
    slots = (list(deck) + [None] * 5)[:5]
    for k, i in enumerate(slots):
        cell = empty_cell() if i is None else gc.cell_image(P.cards[i])
        gc.over(bot, cell, gx + k * (gc.CELL + 4), board.y + 22)
    deck = [i for i in slots if i is not None]
    tot = {}
    for i in deck:
        c = m[i]
        tot[c["mc_school_main_kind"]] = tot.get(c["mc_school_main_kind"], 0) + c["mc_school_main_val"] // 100
        if c["mc_school_sub_kind"]:
            tot[c["mc_school_sub_kind"]] = tot.get(c["mc_school_sub_kind"], 0) + c["mc_school_sub_val"] // 100
    _, (pl, pb, pr, pt) = gc.sprite("deck_infomation_command_name_bg")
    for n, kind in enumerate(sorted(tot, key=lambda k: -tot[k])[:8]):
        plate = gc.nine_px("deck_infomation_command_name_bg", u(330), 14)
        cap = lay.Rect(pl * S / 2.0, 0, plate.shape[0], plate.shape[0])
        ic = gc.scaled(KIND_ICON[kind], 12, 12)
        lay.place(plate, ic, cap, box=lay.opaque(ic))
        body = lay.Rect(cap.x1, 0, plate.shape[1] - cap.x1 - pr * S / 2.0, plate.shape[0])
        lay.place(plate, gc.text_img(es.KINDS[kind], 8, INK), body, halign=0)
        lay.place(plate, gc.text_img("%d%%" % tot[kind], 8, INK, bold=True), body, halign=2)
        gc.over(bot, plate, 8 + (n // 4) * 115, board.y + 70 + (n % 4) * 16)
    for n in range(min(len(tot), 8), 8 if pad else 0):
        gc.over(bot, empty_plate(), 8 + (n // 4) * 115, board.y + 70 + (n % 4) * 16)
    row_y = board.y1 + 5
    gc.over(bot, default_button(loc("LABEL_SchoolMissionDetail_CommandInfo", "コマンド\n情報", True)), 8, row_y)
    gc.over(bot, default_button(loc("LABEL_SchoolMissionDetail_Timetable", "時間割")), 8 + u(140), row_y)
    eb = default_button(loc("LABEL_SchoolMissionDetail_EditDeck", "デッキ編集"))
    gc.over(bot, eb, BW - 8 - eb.shape[1], row_y)
    st = primary_button(loc("LABEL_SchoolMissionDetail_Start", "チャレンジ開始"), 270, 65)
    gg.centered(bot, st, BW / 2.0, lay.between(row_y + u(64) + 2, gg.FOOT_Y, st.shape[0]) + st.shape[0] / 2.0)
    footer(P, bot, tabs=False)
    return gm.pair(top, bot)


REPLACE_TOP = "OverlaySceneSchoolDeckEdit_SceneObject/OverlaySceneSchoolDeckEdit/Canvas/Panel/ReplaceCard/" \
              "FadeInObjects/BeforeOblect/TopButtons/"
SORT_KINDS = (("LABEL_SorterItem_Condition_TotalProperValue_OneLine", "総合値（スクール）"),
              ("LABEL_SorterItem_Condition_MainProperValue_OneLine", "メイン値（スクール）"),
              ("LABEL_SorterItem_Condition_SubProperValue_OneLine", "サブ値（スクール）"),
              ("LABEL_SorterItem_Condition_Rarity", "レアリティ"))
GIRL_FILTER = ("LABEL_FilterItem_Girl_Manaka", "LABEL_FilterItem_Girl_Rinko", "LABEL_FilterItem_Girl_Nene")
SORTER_W = 70


def filter_button(girl):
    """EVERY's ReplaceCard TopButtons/FilterButton (level70, 130 x 55 units: btn_function_s, フィルタ, icon_function_filter; FilterIconSetter puts icon_function_filter_on while a filter is set)."""
    label = loc("LABEL_CommonFilter_Button", "フィルタ") if not girl else loc(GIRL_FILTER[girl - 1], "")
    return gm.prefab("level70", path=REPLACE_TOP + "FilterButton", pad=0, exact=True, texts={"Label": label},
                     sprites={"Icon": "icon_function_filter_on" if girl else "icon_function_filter"})


def sorter_button(kind):
    """EVERY's TopButtons/SorterButton (BtnSorter: btn_function_s, the order's icon, '{0} （降順）') SORTER_W px wide."""
    key, fb = SORT_KINDS[kind]
    name = loc(key, fb).replace("（スクール）", "")
    label = loc("LABEL_CommonSorter_DescendingButtonFormat", "{0} （降順）").replace("{0}", name)
    w = SORTER_W / S
    return gm.prefab("level70", path=REPLACE_TOP + "SorterButton", pad=0, exact=True, texts={"Label": label},
                     sprites={"IconAscendant": "icon_function_sort_01"}, size=(w, 55),
                     sizes={"SorterButton": (w, 55), "ButtonImagePosition": (w, 50), "ShadowImagePosition": (w, 50),
                            "ButtonImagePosition/Label": (w - 64, 22)})


def tool_places(fimg, simg):
    grid, prow = lay.list_layout(gg.DECK_PANEL, 5, 4, gc.CELL, 4, gc.ARROW_H)
    return ((grid.x, int(round(prow.cy - fimg.shape[0] / 2.0))),
            (grid.x1 - simg.shape[1], int(round(prow.cy - simg.shape[0] / 2.0))))


def screen_deck_edit(P, m, deck, owned, rows=None, tools=None, pages=4):
    """スクールデッキ編集 as the card mode's デッキ tab: top = the deck (SchoolDeck: the デッキ１ band, five CardSchoolDeck slots, + plates when empty, the page arrows)."""
    rows = (list(deck[:2]) + [None] * 5)[:5] if rows is None else (list(rows) + [None] * 5)[:5]
    top = gg.screen(TH)
    sd = gm.prefab("sharedassets70.assets", path="SchoolDeck", pad=0, texts={"DeckNamePane/Name": "デッキ１"},
                   active={"DisableBG": False, "SchoolRestrictDialogRoot": False}, exact=True)
    cy = TH / 2.0 - 4
    edit_backdrop(top, edit_pill_cy(cy))
    gg.centered(top, sd, TW / 2.0, cy)
    for k, i in enumerate(rows):
        gg.centered(top, deck_row(m, i), TW / 2.0, cy + (-300 + 150 * k) * S + 12)
    bot = gg.screen(BH, loc("LABEL_SchoolDeckEdit_Title", "スクールデッキ編集"))
    gg.centered(bot, deck_tabs("level70", DECKEDIT + "/Tab/FiveKindTab_s"), gg.DECK_COUNT.cx, gg.DECK_COUNT.cy)
    gg.panel(bot, *gg.DECK_BOARD)
    card_grid(P, bot, owned, marked=set(i for i in rows if i is not None), pages=pages, exact=True)
    if tools is not None:
        f, so = filter_button(tools[0]), sorter_button(tools[1])
        for img, (x, y) in zip((f, so), tool_places(f, so)):
            gc.over(bot, img, x, y)
    ci = default_button(loc("LABEL_SchoolDeckEdit_Detail", "コマンド\n情報", True))
    rs = default_button(loc("LABEL_SchoolDeckEdit_Reset", "リセット"))
    au = default_button(loc("LABEL_SchoolDeckEdit_AutoBuild", "自動編集"))
    row_y = lay.between(gg.DECK_PANEL.y1, gg.DECK_BOARD.y1, ci.shape[0])
    for img, x in ((ci, -280), (rs, 140), (au, 280)):
        gc.over(bot, img, int(round(BW / 2.0 + x * S - img.shape[1] / 2.0)), row_y)
    footer(P, bot)
    return gm.pair(top, bot)


PAD = 8


def wrap(text, n):
    """the command name in lines of n characters (TMP wraps it in EVERY's 160-unit box)."""
    return "\n".join(text[k:k + n] for k in range(0, len(text), n))


def plan_name(cmd):
    """(the name on two lines, exact): 6 characters a line."""
    n = max(6, (len(cmd) + 1) // 2)
    return wrap(cmd, n), n > 6


def plan_card(m, i, lv_gain, special, hers, closed=False):
    if closed:
        return gm.prefab("sharedassets12.assets", path="DateDeckCard", pad=PAD,
                         active={"ClosedRoot": True, "EnableRoot": False})
    c = m[i]
    t = c["mc_attr_date"] - 1
    name, exact = plan_name(Parts.cards_cache[i]["cmd"])
    n = gm.prefab("sharedassets12.assets", path="DateDeckCard", pad=PAD, exact=exact,
                  texts={"CommandNameLabel": name, "LovepointText": str(lv_gain)},
                  sprites={"CategoryIcon": TYPE_CMD_ICON[t], "CategoryIconShadow": TYPE_CMD_ICON[t],
                           "Tension": "icon_tension_04" if special else "icon_tension_03"},
                  active={"DeselectedRoot": False, "SelectedRoot": True, "LoverMatchArrow": hers,
                          "TensionParam": False, "EnableButtonMask": False})
    w, h = n.shape[1], n.shape[0]
    cell = gc.resample_arr(gc.cell_image(Parts.cards_cache[i]), u(95), u(95))
    gm.centered(n, cell, w / 2.0 + 80 * S, h / 2.0)
    return n


def screen_plan(P, m, plan, priority=0, band=None):
    """デートプラン編集 before NLPP's date block."""
    import plan_dialog as pd
    g = pd.geom()
    top = gg.screen(TH)
    b = g["band"]
    band_img = band if band is not None else gc.scaled("date_deck_hensei_bg", b.w, b.h)
    gc.over(top, band_img, b.x, b.y)
    spot, _ = pd.spot_info(0, "電気街")
    gc.over(top, spot, g["spot"].x, g["spot"].y)
    t = gg.tree("tree_level12.txt")
    y0 = g["y0"]
    for k in range(8):
        r = t.nodes[t.find("DeckRoot/Card%d" % k)]
        x = TW / 2.0 + r[2][0] * S
        y = y0 - r[2][1] * S + u(124) / 2.0
        if k < len(plan):
            i, gn, sp, hers = plan[k]
            node = plan_card(m, i, gn, sp, hers)
        else:
            node = plan_card(m, None, 0, False, False, closed=True)
        gg.centered(top, node, x, y)
    cnt = g["count"]
    keep = gg.DECK_COUNT
    gg.DECK_COUNT = cnt
    d = gg.Build.__new__(gg.Build)
    d.decls = lay.Decls()
    gg.Build.deck_count(d, top)
    gg.DECK_COUNT = keep
    per = [0] * 5
    for i, _, _, _ in plan:
        per[m[i]["mc_attr_date"] - 1] += 1
    vals = [lay.Rect(*[int(v) for v in re.search(r"\{(.*)\}", d.decls.items[k]).group(1).split(", ")])
            for k in ["DECK_TOTAL_VAL_R"] + ["DECK_CAT_VAL_R%d" % a for a in range(5)]]
    lay.place(top, gc.text_img("%d/%d" % (len(plan), eg.PLAN_SLOTS), 8, WHITE), vals[0], halign=0)
    for a in range(5):
        lay.place(top, gc.text_img(str(per[a]), 8, WHITE), vals[a + 1])
    bot = gg.screen(BH, loc("LABEL_DatePlanEdit_SceneCaption", "デートプラン編集"))
    board = lay.Rect(3, 41, 234, 3 * gc.CELL + 2 * 4 + 2 * 8 + gc.ARROW_H + 6)
    gg.panel(bot, *board)
    owned = [p[0] for p in plan] + [i for i in range(len(m)) if eg.girl_of(m[i]) == 2][:9]
    card_grid(P, bot, owned, marked={p[0] for p in plan}, rows=3, panel=board, pages=5)
    row, _ = pd.edit_row(priority)
    dec, _ = pd.decide_button()
    bg_ = pd.bottom_geom(board.y1, row.shape[0], dec.shape[0], gg.FOOT_Y)
    gc.over(bot, row, bg_["row"].x, bg_["row"].y)
    gc.over(bot, dec, int(round(BW / 2.0 - dec.shape[1] / 2.0)), bg_["decide_y"])
    footer(P, bot, tabs=False)
    return gm.pair(top, bot)


def screen_plan_dialog(P, m, plan):
    """the おすすめ field's settings (DateDeckPriorityFilterDialog) over the page's bottom screen: the card mode's dialog dim, the dialog centred (OURS: EVERY's 750 x 1160 units at 0.27 px)."""
    import plan_dialog as pd
    pair = screen_plan(P, m, plan)
    bot = pair[TH + 6:].copy()
    dim = np.zeros_like(bot)
    dim[..., 3] = 0.5
    gc.over(bot, dim, 0, 0)
    dlg, _ = pd.dialog(priority=0)
    gc.over(bot, dlg, int(round(BW / 2.0 - dlg.shape[1] / 2.0)), int(round(BH / 2.0 - dlg.shape[0] / 2.0)))
    return gm.pair(pair[:TH], bot)


def compare(before, after, ref, path):
    ims = []
    for p in (before, after, ref):
        if p and os.path.exists(p):
            im = Image.open(p).convert("RGB")
            ims.append(im.resize((int(im.width * 726.0 / im.height), 726)))
    w = sum(i.width for i in ims) + 8 * (len(ims) - 1)
    out = Image.new("RGB", (w, 726), (40, 40, 40))
    x = 0
    for im in ims:
        out.paste(im, (x, 0))
        x += im.width + 8
    out.save(path)


M2X = os.path.join(local_paths.WORK, "plugin", "host_m2x")


def m2x_deck(m):
    mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 2]
    return sorted(mine, key=lambda i: -es.card_attr_pct(m[i], 1))[:5], mine


def m2x_states(P, m):
    deck, mine = m2x_deck(m)
    owned = deck + [i for i in mine if i not in deck][:15]
    by_rarity = sorted(mine, key=lambda i: -m[i]["mc_rarity"])
    pages = (len(by_rarity) + 19) // 20
    out = []
    for name, cap, slots, pad in (("sub_2b_deck_select_empty", "2b デッキ選択 空のデッキ", [None] * 5, True),
                                  ("sub_2c_deck_select_partial", "2c デッキ選択 2枚のデッキ", deck[:2], True),
                                  ("sub_2d_deck_select_full_pad", "2d デッキ選択 5枚（EVERYの空プレート）", deck, True)):
        st = dict(slots=(list(slots) + [None] * 5)[:5], pad=pad)
        out.append((name, cap, screen_deck_select(P, m, slots, pad=pad), st))
    for name, cap, rows, lst, girl, sort, pg in (
            ("sub_3b_deck_edit_tools", "3b デッキ編集 フィルタ・並び替え", deck[:2], owned, 0, 0, 4),
            ("sub_3c_deck_edit_empty_nene", "3c デッキ編集 空・ネネ・レアリティ順", [], by_rarity[:20], 3, 3, pages)):
        st = dict(rows=(list(rows) + [None] * 5)[:5], owned=list(lst), girl=girl, sort=sort, pages=pg)
        out.append((name, cap, screen_deck_edit(P, m, deck, lst, rows=rows, tools=(girl, sort), pages=pg), st))
    return out


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    if "--m2x" in argv:
        out = argv[argv.index("--m2x") + 1] if argv.index("--m2x") + 1 < len(argv) else M2X
        os.makedirs(out, exist_ok=True)
        P = Parts()
        Parts.cards_cache = P.cards
        shots = []
        for name, cap, img, _st in m2x_states(P, eg.cards()):
            gm.save(img, os.path.join(out, name + ".png"))
            shots.append((cap, img))
        gm.contact(shots, os.path.join(out, "contact_new.png"))
        print("wrote", out)
        return
    os.makedirs(out, exist_ok=True)
    P = Parts()
    Parts.cards_cache = P.cards
    m = eg.cards()
    mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 2]
    deck = sorted(mine, key=lambda i: -es.card_attr_pct(m[i], 1))[:5]
    owned = deck + [i for i in mine if i not in deck][:15]
    gain = lambda i, hers: eg.card_gain(m[i], 1, 0, hers)
    pick = [i for i in mine if m[i]["mc_rarity"] >= 3][:5] + [next(i for i, c in enumerate(m) if eg.girl_of(c) == 0)]
    plan = [(i, gain(i, eg.girl_of(m[i]) == 2), k in (1, 3, 4), eg.girl_of(m[i]) == 2) for k, i in enumerate(pick)]
    shots = [("1 スクールチャレンジ選択", screen_challenge(P, m)),
             ("2 スクールデッキ選択", screen_deck_select(P, m, deck)),
             ("3 スクールデッキ編集（デッキタブ）", screen_deck_edit(P, m, deck, owned)),
             ("4 デートプラン編集", screen_plan(P, m, plan)),
             ("4b おすすめの詳細設定", screen_plan_dialog(P, m, plan))]
    names = ("1_challenge.png", "2_deck_select.png", "3_deck_edit.png", "4_plan.png", "4b_plan_dialog.png")
    for (cap, p), name in zip(shots, names):
        gm.save(p, os.path.join(out, name))
    for k in (1, 2, 3):
        gm.save(screen_plan(P, m, plan, priority=k), os.path.join(out, "4c_plan_prio%d.png" % k))
    before = os.path.join(out, "before")
    for k, (b, r) in enumerate(((os.path.join(before, "5_select.png"), None),
                                (os.path.join(before, "6_detail.png"), os.path.join(REF, "6_school_deck_select.webp")),
                                (os.path.join(before, "7_deck.png"), os.path.join(REF, "5_school_deck_one_card.webp")),
                                (None, os.path.join(REF, "7_date_plan_edit.webp")))):
        compare(b, os.path.join(out, names[k]), r, os.path.join(out, "compare_%d.png" % (k + 1)))
    for cap, name, day, colour, level in (("5 成長チャレンジ 1日目（おまかせ）", "5_growth_day1.png", 0, 0, 0),
                                          ("5b 成長チャレンジ 21日目（運動）", "5b_growth_day21.png", 21, 1, 1),
                                          ("5c 成長チャレンジ 60日目（知識）", "5c_growth_day60.png", 60, 2, 2)):
        g = screen_growth(P, day, colour, level)
        gm.save(g, os.path.join(out, name))
        shots.append((cap, g))
    gm.contact(shots, os.path.join(out, "contact.png"))
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
