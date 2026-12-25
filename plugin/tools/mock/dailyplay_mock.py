# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws the 成長チャレンジ's play screens."""
import os
import re
import sys

import numpy as np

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
import every_school as es
import school_mock as sm
import daily2_mock as d2
import command_face

S, BW, BH, TW, TH = gm.S, gm.BW, gm.BH, gm.TW, gm.TH
loc = csm.loc
SCENE = sm.SCENE
F_NOT_ACHIEVED = "4f1fe8ca2582106448728b8063aadf18"
F_CUTIN = "1cf22a27fcf1fa645b5e40c6026fa0fb"
NOT_ACHIEVED_H = 226.0

AP = (3, 4, 5)
TURNS = (5, 6, 7)
MOCK_GIRL = 0
PLAY = dict(level=0, colour=1, bonus_kind=5, played=1, value=270, fatigue=2, ap=22, ap_max=30, day=21)
OFFER = (5, 6, 10, 3, 14)
SELECTED = 0
RESULT_ICON = {1: "icon_command_result_01", 2: "icon_command_result_02", 3: "icon_command_result_03",
               4: "icon_command_result_04", 5: "icon_command_result_05"}


def kind_name(k):
    return es.KINDS[k]


def face(k):
    return command_face.sprite(k)


def title(colour, level):
    return sm.daily_title(colour, level)


def goal_of(colour, level, girl=MOCK_GIRL):
    return es.daily_goal(colour, level, girl)


def node(colour, level, locked=False, capped=False):
    """EVERY's MissionNode with its NeedStamina (AP n) shown."""
    act = {"Progress": False, "NeedStamina": True, "CampaignBadges": False, "Summary": False, "ClearRank": False,
           "Lock_open": False, "New_effects": False, "LockRoot": locked or capped,
           "LockRoot/LockedImage": locked, "LockRoot/CountLimitedImage": capped}
    n, r = gm.prefab("sharedassets65.assets", path="MissionNode", pad=0, exact=True,
                     texts={"TypeText": csm.growth_badge(), "TitleText": title(colour, level),
                            "NeedStaminaValueText": str(AP[level])},
                     active=act, rects=["MissionNode/Image", "MissionNode/TypeBg"])
    pic = csm.growth_picture(colour)
    if locked or capped:
        pic = gm.dim(pic, 0.5)
    lay.place(n, pic, csm.picture_slot(r), box=lay.opaque(pic))
    return n


def daily_bottom(P, colour, marked=None, capped=False, day=PLAY["day"]):
    """the デイリー page with the AP column and the cap state."""
    bot = gg.screen(BH, loc("LABEL_SchoolMissionSelect_Title", "スクールチャレンジ選択"))
    gg.panel(bot, *gg.DECK_BOARD)
    d2.sx.place_tab(bot, d2.sx.tab(0))
    open_ = csm.growth_level_open(day)
    for k in range(3):
        n = node(colour, k, locked=not open_[k], capped=capped and open_[k])
        x, y = (BW - n.shape[1]) // 2, gg.DECK_PANEL.y + 4 + k * (n.shape[0] + 6)
        gc.over(bot, n, x, y)
        if k == marked:
            gc.over(bot, d2.sx.selected_marker(n.shape[1], n.shape[0]), x - d2.PAD, y - d2.PAD)
    csm.pager(bot, lay.Rect(gg.DECK_PANEL.x + 40, gg.DECK_BOARD.y1 - gc.ARROW_H - 4, gg.DECK_PANEL.w - 80, gc.ARROW_H),
              d2.PAGES.index(colour) + 1, len(d2.PAGES))
    csm.footer(P, bot, tabs=False)
    return bot


K_GOAL_HEAD = "LABEL_SchoolMission_QuestDetailDialog_Norma"
K_NORMA = {1: "LABEL_SchoolMission_Norma_Physical", 2: "LABEL_SchoolMission_Norma_Knowledge",
           3: "LABEL_SchoolMission_Norma_Sensibility", 4: "LABEL_SchoolMission_Norma_Appeal"}
K_TURNS = "LABEL_SchoolMission_Achieved_ClearConditionFormat"
K_AP = "LABEL_SchoolMissionSelect_NeedStamina"
K_REWARD_HEAD = "LABEL_SchoolMission_QuestDetailDialog_ClearReward"
K_PT = "LABEL_SchoolMissionSelect_GetPoint"
TOP_ROW_CY = (133, 161, 193, 225, 251, 279, 311, 343)
DROP_ROW_CY = (279, 311, 343)


def flat(text):
    """EVERY's rich text as plain text: tags and line breaks dropped."""
    return re.sub(r"<[^>]+>", "", text).replace("\r\n", "").replace("\n", "")


def goal_label(colour):
    """EVERY's 運動目標 / 知識目標 / 感性目標 / 魅力目標."""
    return flat(loc(K_NORMA[colour], "")) if colour < 5 else "4つの属性の目標（各）"


def turns_label(level):
    """EVERY's 「Nターン以内にクリア」 (the turns the challenge has)."""
    return flat(loc(K_TURNS, "{0}ターン以内にクリア").replace("{0}", str(TURNS[level])))


def ap_label(ap, ap_max):
    """the AP the challenge costs (the row's value) and NLPP's 行動ポイント now / its maximum."""
    return "必要%s（所持 %d/%d）" % (loc(K_AP, "AP"), ap, ap_max)


def head_row(text):
    """a section heading on the detail's row grid: bold teal text at the rows' left edge."""
    img = np.zeros((18, int(round(S * 690)), 4))
    gc.over(img, gc.text_img(text, 8, gm.TEAL, bold=True), 4, 2)
    return img


def challenge_top(colour, level, rest=3, ap=PLAY["ap"], ap_max=PLAY["ap_max"]):
    top = gg.screen(TH)
    hide = ["DecksPane", "ButtonsPane", "TabPane", "StartButtonPane", "DetailButtonPosition", "SpecialPane"]
    ui = gm.prefab("level67", path=csm.DETAIL, size=(750, TH / S), pad=0, active={k: False for k in hide}, exact=True,
                   texts={"QuestTitlePane/TitleText": title(colour, level), "TypeBg/TypeText": csm.growth_badge()},
                   positions={"QuestTitlePane": (0, 520)})
    gc.over(top, ui, (TW - ui.shape[1]) // 2, 0)
    info = gm.prefab("sharedassets65.assets", path="LevelNodeGrow/Background/Info", size=(690, 61), pad=0, exact=True,
                     texts={"Rest/CountText": loc("LABEL_LevelNodeGrow_Info_RestCountFormat", "{0}回").replace("{0}", str(rest)),
                            "Reset/TimeText": loc("LABEL_LevelNodeGrow_Info_LimitTimeFormatHour", "あと{0}時間").replace("{0}", "5")})
    gg.centered(top, info, TW / 2.0, 92)
    icon = gc.scaled("icon_school_zokusei_%02d" % colour, 20, 20) if colour < 5 else None
    rows = [("head", loc(K_GOAL_HEAD, "クリア目標")),
            ("row", csm.info_row(icon, goal_label(colour), "%d %s" % (goal_of(colour, level), loc(K_PT, "pt")))),
            ("row", csm.info_row(None, turns_label(level))),
            ("row", csm.info_row(None, ap_label(ap, ap_max), "%d" % AP[level],
                                 gm.TEAL if ap >= AP[level] else (0.9, 0.25, 0.3, 1))),
            ("head", loc(K_REWARD_HEAD, "ランダム報酬"))]
    drop = eg.GROWTH_DROP[level]
    c = colour
    drops = [(eg.item_id(1, c), "×%d" % eg.growth_candy(c, level)), (eg.item_id(2, c), "×%d" % drop["t2"])]
    drops += [(eg.item_id(3, c), "%d%%" % round(drop["t3"] * 100))] if drop["t3"] else []
    for it, v in drops:
        if v not in ("×0",):
            rows.append(("row", csm.info_row(gc.scaled("icon_shojisozai_%d" % (200000000 + it), 22, 22),
                                             eg.item_name(it), v)))
    for (kind, img), cy in zip(rows, TOP_ROW_CY):
        gg.centered(top, head_row(img) if kind == "head" else img, TW / 2.0, cy)
    return top


def view(colour, level, played, value, pred, fatigue, cost, deck, command, bonus, name=None):
    cur = es.spirit_pct(fatigue)
    nxt = es.spirit_pct(min(16, max(0, fatigue + cost)))
    face_, balloon = sm.spirit_face(cur)
    params = {k: None for k in range(1, 5)}
    params[colour] = (value, goal_of(colour, level), pred, value >= goal_of(colour, level))
    return dict(name=name or title(colour, level), weekday="水曜日",
                zone=gm.ed.loc("TEXT_SchoolHeader_TimeZone_Afternoon", "AFTERNOON"), T=TURNS[level], played=played,
                label=None, rate_text="<cspace=2>%d<cspace=-3> %%" % cur, cur=cur / 100.0, nxt=nxt / 100.0,
                delta=sm.spirit_delta(nxt - cur), face=face_, balloon=balloon, params=params,
                command=kind_name(command), bonus=bonus, deck=deck)


def top_play(v):
    top = sm.hud_backdrop(TW, TH)
    h = sm.hud(v, cards=False)
    gm.over(top, h, (TW - h.shape[1]) / 2.0, 0)
    return top


def deck_bonus(m, deck, kind):
    return int(sum(es.card_bonus_pct(m[i], None, kind, True) for i in deck))


def command_button(kind, bonus_pct=None):
    """EVERY's CommandButton (sharedassets4, 130 units): the face sprite."""
    b, r = gm.prefab("sharedassets4.assets", path="CommandButton", pad=40, exact=True, sprites={"CommandButton": face(kind)},
                     active={"Forenotice": False, "CommandBonusPosition": bonus_pct is not None},
                     rects=["CommandButton/CommandBonusPosition"] if bonus_pct is not None else [])
    if bonus_pct is not None:
        p = gm.prefab("sharedassets4.assets", path="CommandBonusOnCommandButton", pad=0, exact=True,
                      texts={"BonusValueText": loc("LABEL_School_CommandInfo_BonusFormat", "＋ {0}%").replace("{0}", str(bonus_pct))})
        rc = r["CommandButton/CommandBonusPosition"]
        gm.centered(b, p, rc.x + rc.w / 2.0, rc.y + rc.h / 2.0)
    return b


ARROW = "CommandInformations/CommandCursor"


def arrow_x(n, j):
    """the arrow's x (units) at button j of n: CommandCursorLinear._definitions[n - 1]._xPositions[j] (level4: the buttons' own SelectCommandLinear.CalcPositionX, (j - (n - 1) / 2) x 140; gen_cmdsel_ui.py checks the two)."""
    return (j - (n - 1) / 2.0) * 140.0


bonus_text = sm.bonus_text


BOTTOM_HIDE = ("SchoolHeader", "BoyFriendParameters", "StartCover", "CommandResult", "TreasureBoxes", "DebugButtonPosiiton",
               "DebugClearButtonPosiiton", "DebugMarathonClearButtonPosiiton", "CommandResult_BackImage",
               "AutoButtonPosition", "CommonFooterMask", "SpecialStartEffectRoot", "PlayArea(tutorial)",
               "CommandSelectArea(tutorial)", "SchoolCommandSelectArrowEffect01")


def bottom_scene(texts=None, active=None, rects=(), positions=None):
    """level4's Canvas/UIBase on the bottom screen (750 x BH/S units, the bottom-anchored parts) over the classroom."""
    act = {k: False for k in BOTTOM_HIDE}
    act.update(active or {})
    bot = sm.hud_backdrop(BW, BH)
    ui, rc = gm.prefab("level4", path=SCENE, size=(750, BH / S), pad=0, exact=True, texts=texts or {}, active=act,
                       rects=list(rects), positions=positions)
    ox = (BW - ui.shape[1]) / 2.0
    gm.over(bot, ui, ox, 0)
    return bot, rc, ox


def bottom_command(m, deck, offer, selected, bonus_kind, selector=True):
    """selector False: without what the run time draws itself: the buttons, the selected one's pillar and the cursor and the deck row (EVERY shows only the cards that back the selected command: gen_cardpop_ui.py)."""
    k = offer[selected]
    bonus = 0 if k == es.DAILY_REST else deck_bonus(m, deck, k) + (es.MISSION["bonus_pct"] if k == bonus_kind else 0)
    texts = {"CommandBonus/CommandNameText": kind_name(k), "CommandBonus/BonusValueText": bonus_text(bonus)}
    bot, rc, ox = bottom_scene(texts=texts, active={"SelectedCommandBgRoot": False, ARROW: selector},
                               rects=["SelectCommand/CommandSelector", "CardInformations/CardInfoPos_5"],
                               positions={ARROW: (arrow_x(len(offer), selected), 0.0)})
    if not selector:
        return bot
    cr = rc["CardInformations/CardInfoPos_5"]
    for (dx, dy), i in zip(((-257, -154), (-127, -108), (0, -154), (127, -108), (257, -154)), deck):
        d = int(round(100 * S))
        gm.centered(bot, gm.gc.resample_arr(gm.card_thumb(i), d, d), ox + cr.x + cr.w / 2.0 + dx * S,
                    cr.y + cr.h / 2.0 - dy * S - 154 * S + 100 * S)
    sel = rc["SelectCommand/CommandSelector"]
    cx, cy = ox + sel.x + sel.w / 2.0, sel.y + sel.h / 2.0
    n = len(offer)
    for j, kind in enumerate(offer):
        x = cx + (j - (n - 1) / 2.0) * 140 * S
        if j == selected:
            bg = gm.spr("school_command_select_bg", int(round(140 * S)), int(round(325 * S)))
            gm.centered(bot, bg, x, cy - 64 * S)
        b = command_button(kind, es.MISSION["bonus_pct"] if kind == bonus_kind else None)
        if j == selected:
            b = gm.gc.resample_arr(b, int(round(b.shape[1] * 1.1)), int(round(b.shape[0] * 1.1)))
        gm.centered(bot, b, x, cy)
    act = {"SchoolCommandSelectArrowEffect01": True}
    if selected == 0:
        act.update({"select_arrow_l_img": False, "Arrow_L_SRT": False})
    if selected == n - 1:
        act.update({"select_arrow_r_img": False, "Arrow_R_SRT": False})
    cur = gm.prefab("level4", path=SCENE + "/SelectCommand/CommandSelector/CommandCursorPosition", pad=4, exact=True,
                    active=act)
    sx = cx + (selected - (n - 1) / 2.0) * 140 * S
    gm.centered(bot, cur, sx, cy + 62 * S)
    return bot


ROUND_SD_U = 118


def round_result(kind, success):
    root = gm.load("level4", SCENE + "/CommandResult")
    root.active = True
    gm.edit(root, active={"ExecutedCommandBg": True, "SameAsCommandSelector": False},
            sprites={"CommanIconImage": face(kind), "ResultIcon": RESULT_ICON[success]},
            texts={"ExecutedCommandBg/CommandName": kind_name(kind),
                   "ExecutedCommandBg/TimeZoneText": gm.ed.loc("TEXT_SchoolHeader_TimeZone_Afternoon", "AFTERNOON")})
    cr, rc = gm.render(root, (750.0, TH / S + footer_units()), rects=["ExecutedCommandBg"])
    out = gm.blank(TW, TH)
    gm.over(out, cr, (TW - cr.shape[1]) / 2.0, 0)
    r = rc["ExecutedCommandBg"]
    return out, (TW - cr.shape[1]) / 2.0 + r.x, r.y


def footer_units():
    """level4's SchoolFooter height (units): the bar under EVERY's page."""
    return float(gm.load("level4", SCENE + "/SchoolFooter").rt["size"][1])


def round_feet_v():
    """her feet on the top screen: the plate's top."""
    return round_result(5, 5)[2]


def top_round(v, kind, success):
    """the round's top screen without her: the HUD over the classroom, CommandResult."""
    top = top_play(v)
    gm.over(top, round_result(kind, success)[0], 0, 0)
    return top


def bottom_round(kind, success):
    """the round's bottom screen: the classroom and the footer's メニュー (SelectCommand and CardAndCommandInformations hidden, as ChangeUI_ExecuteCommand does)."""
    bot, _rc, _ox = bottom_scene(active={"SelectCommand": False, "CardAndCommandInformations": False})
    return bot


def play_round(m, deck, kind, success, bonus_kind):
    pts = 100 + deck_bonus(m, deck, kind) + (es.MISSION["bonus_pct"] if kind == bonus_kind else 0)
    return (pts * es.SUCCESS_MULT_PM[success - 1] + 500) // 1000


def cutin_top(v):
    """MissionClearCutInDialog (Type Physical: TextPhysical 運動達成！ over text_clear) over the HUD."""
    top = top_play(v)
    gm.dimmer(top, 0.35)
    c = gm.prefab(F_CUTIN, size=(750, TH / S), pad=0, exact=True,
                  active={"TextPhysical": True, "HaloWithMask": False})
    gm.over(top, c, (TW - c.shape[1]) / 2.0, 0)
    return top


def rewards_bottom(colour, level, counts=None):
    """クリア報酬: level68 ResultP04Frame02 with SchoolResultItemIcon cells, the clear's GROWTH_DROP items (expected counts; the chance drops shown as drawn in this example)."""
    frames = ["ResultP01Frame01", "ResultP01Frame02", "ResultP01Frame02Connect", "ResultP01Frame02Marathon",
              "ResultP02Frame01", "ResultP03Frame01", "ResultP03Frame02", "ResultP04Frame01", "ResultP05Frame01"]
    bot = gm.background(BW, BH)
    cells = ["Rewards/Reward%d" % k for k in range(10)]
    ui2, cpos = gm.prefab("level68", texts={"ResultP04Frame02/Frame_SRT/Rewards/Title": "クリア報酬"},
                          active={k: False for k in frames}, size=(750, BH / S), path=sm.RESULT,
                          positions={"ResultP04Frame02": (0, 0)}, pad=0, exact=True, rects=cells)
    bx0 = (BW - ui2.shape[1]) / 2.0
    gm.over(bot, ui2, bx0, 0)
    d = eg.GROWTH_DROP[level]
    items = [(eg.item_id(1, colour), eg.growth_candy(colour, level)), (eg.item_id(2, colour), d["t2"])]
    if counts:
        items = [(it, n) for (it, _), n in zip(items, counts)]
    for k, (it, n) in enumerate([x for x in items if x[1]]):
        cell = gm.prefab("sharedassets68.assets", path=sm.ITEM_ICON, pad=sm.OUTSIDE, exact=True,
                         sprites={"Icon_SRT/Icon_img": "icon_shojisozai_%d" % (200000000 + it)},
                         texts={"AddBg/CountText": gm.ed.loc("LABEL_ItemIcon_Large_Count", "×{0}").replace("{0}", str(n))},
                         active={"RewardMask": False, "CountMask": False, "FailureLabel": False})
        p = cpos[cells[k]]
        gm.centered(bot, cell, bx0 + p.cx, p.cy)
    return bot


def not_achieved_dialog():
    d = gm.load(F_NOT_ACHIEVED)
    gm.edit(d, active={"NoticeBg": False, "NoticeBg_LostItem": True},
            texts={"NoticeBg_LostItem/NoticeText": loc("LABEL_SchoolChallengeNotAchievedDialog_CountNotices",
                                                       "・ 回数は消費されませんでした。"),
                   "NoticeBg_LostItem/NoticeText2": loc("LABEL_SchoolChallengeNotAchievedDialog_Notices",
                                                        "・ APは消費されませんでした。")})
    gm.graft(d.find("Footer/CloseButtonPosition"), gm.ebutton("default", loc("BUTTON_Close", "閉じる")))
    return d


def ap_short_dialog():
    """ＡＰ不足 (EVERY's LABEL_SchoolMissionSelect_APShortageAndAPMaxDialog_*: NLPP has no recovery items) in SchoolChallengeNotAchievedDialog's frame (OURS reuse), the notice = NLPP's 行動ポイント against the cost."""
    d = gm.load(F_NOT_ACHIEVED)
    gm.edit(d, active={"NoticeBg": True, "NoticeBg_LostItem": False},
            texts={"Header/TitleText": loc("LABEL_SchoolMissionSelect_APShortageAndAPMaxDialog_Title", "ＡＰ不足"),
                   "Content/MessageText": loc("LABEL_SchoolMissionSelect_APShortageAndAPMaxDialog_Message",
                                              "ＡＰが不足しているため、このチャレンジを行うことができませんでした。"),
                   "NoticeBg/NoticeText": "行動ポイント %d ／ 必要 %d" % (2, AP[0])})
    gm.graft(d.find("Footer/CloseButtonPosition"), gm.ebutton("default", loc("BUTTON_Close", "閉じる")))
    return d

def main(out):
    os.makedirs(out, exist_ok=True)
    c = im.Ctx()
    P, m, deck = c.P, c.m, c.deck
    lv, col = PLAY["level"], PLAY["colour"]
    shots = []

    def emit(name, img, cap):
        gm.save(img, os.path.join(out, name + ".png"))
        shots.append((cap, img))

    emit("1_entry", gm.pair(challenge_top(col, lv), daily_bottom(P, col, lv)), "1 デイリー: 運動 初級 (AP 3)")
    emit("1b_cap_reached", gm.pair(challenge_top(col, lv, rest=0), daily_bottom(P, col, lv, capped=True)),
         "1b 3回クリア済み")
    cv, _ = gm.popup(daily_bottom(P, col, lv), ap_short_dialog(), 206.0)
    emit("1c_ap_short", gm.pair(challenge_top(col, lv, ap=2), cv), "1c ＡＰ不足")
    ds = csm.screen_deck_select(P, m, deck)
    emit("2_deck_select", gm.pair(challenge_top(col, lv), ds[TH + 6:]), "2 スクールデッキ選択")
    k = OFFER[SELECTED]
    bonus = deck_bonus(m, deck, k) + (es.MISSION["bonus_pct"] if k == PLAY["bonus_kind"] else 0)
    pred = 100 + bonus
    v = view(col, lv, PLAY["played"], PLAY["value"], pred, PLAY["fatigue"], 2, deck, k, bonus)
    emit("3_command", gm.pair(top_play(v), bottom_command(m, deck, OFFER, SELECTED, PLAY["bonus_kind"])),
         "3 コマンド選択 (2/5ターン)")
    got = play_round(m, deck, k, 5, PLAY["bonus_kind"])
    v2 = view(col, lv, PLAY["played"] + 1, PLAY["value"] + got, 0, PLAY["fatigue"] + 2, 0, deck, k, bonus)
    v2["delta"] = ""
    emit("4_round", gm.pair(top_round(v2, k, 5), bottom_round(k, 5)), "4 ターン結果: 大成功 +%d" % got)
    v3 = view(col, lv, 4, goal_of(col, lv) + 35, 0, 8, 0, deck, k, bonus)
    v3["delta"] = ""
    emit("5_clear", gm.pair(cutin_top(v3), rewards_bottom(col, lv)), "5 クリア (4/5ターン) と報酬")
    v4 = view(col, lv, TURNS[lv], goal_of(col, lv) - 120, 0, 10, 0, deck, k, bonus)
    v4["delta"] = ""
    base, _ = bottom_scene(active={"SelectCommand": False})[:2]
    cv, _ = gm.popup(base, not_achieved_dialog(), NOT_ACHIEVED_H)
    emit("6_not_achieved", gm.pair(top_play(v4), cv), "6 チャレンジ未達成")
    gm.contact(shots, os.path.join(out, "contact.png"))
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1])
