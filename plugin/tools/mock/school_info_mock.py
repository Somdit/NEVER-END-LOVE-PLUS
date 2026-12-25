# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws the 時間割 and コマンド情報 windows."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(HERE, "..", "..", "..", "tools"))
import tool_dirs
import growth_mock as gm
import gen_cards_ui as gc
import layout as lay
import cards_sub_mock as csm
import interrupt_mock as im
import school_mock as sm
import command_face
import every_growth as eg
import every_school as es

S, BW, BH, TH = gm.S, gm.BW, gm.BH, gm.TH
F_TIMETABLE = "c1267c935aab2f3478c6d9d14acb464b"
F_TURN = "b313475570c812d4bba077a5c90dd29d"
ROW_W, ROW_H = 646.0, 123.0
LIST_TOP, HEAD_H = 195.0, 70.0
WEEKDAY, ZONE = "日月火水木金土", ("朝", "昼", "夕", "夜")
KIND_REST = 14
INFO_TOP, INFO_H = 85.0, 704.0
INFO_CONTENT = INFO_TOP + INFO_H + 10.0 - gm.POP_HEADER
GREYS, PINK = ((217, 224, 226), (231, 236, 238)), (255, 229, 244)
TURN_PLATE = "school_timetable_turn_bg_c"
TURN_OUTLINE = (0.5059, 0.1137, 0.7098, 1.0)


def turn_row(label, kinds, index, small=False, rest=True):
    """TurnCommandPanel: the turn's label, a command per offered kind and 休む, a dash in the empty places."""
    r = gm.load(F_TURN)
    rgb = PINK if index == 0 else GREYS[index % 2]
    gm.edit(r, texts={"TurnPane/TurnText": label}, sprites={"TurnPane": TURN_PLATE}, active={"FocusFrame": index == 0},
            colors={"CommandPane": tuple(v / 255.0 for v in rgb) + (1.0,)})
    num = r.find("TurnPane/TurnText")
    num.tmp["material"] = dict(num.tmp["material"], _OutlineColor=TURN_OUTLINE)
    if small:
        num.tmp["size"] = 34.0
    ks = list(kinds) + ([KIND_REST] if rest else [])
    for k in range(5):
        n = r.find("CommandPane/Command%d" % (k + 1))
        on = k < len(ks)
        gm.edit(n, active={"CommandImage": on, "CommandName": on, "NothingText": not on})
        if on:
            gm.edit(n, sprites={"CommandImage": command_face.sprite(ks[k])}, texts={"CommandName": es.KINDS[ks[k]]})
    return r


def timetable(rows, badge, title, head):
    """SchoolTimetableDialog with its rows in the scroll view."""
    d = gm.load(F_TIMETABLE)
    gm.edit(d, texts={"TypeBg/TypeText": badge, "ChallengeTitlePane/TitleText": title, "Turn/Text": head,
                      "Header/Title": csm.loc("LABEL_SchoolMission_TimetableDialog_Title", "時間割"),
                      "Command/Text": csm.loc("LABEL_SchoolMission_TimetableDialog_Command", "実行可能コマンド")},
            active={"Scrollbar Vertical": False})
    pane = d.find("Content/CommandListPane")
    h = HEAD_H + 30.0 + len(rows) * ROW_H
    pane.rt = dict(pane.rt, size=(688.0, h), pos=(0.0, -LIST_TOP - h / 2.0))
    for name in ("Turn", "Command"):
        n = pane.find(name)
        n.rt = dict(n.rt, pos=(n.rt["pos"][0], h / 2.0 - 52.0))
    content = pane.find("Scroll View/Viewport/Content")
    for k, r in enumerate(rows):
        r.rt = dict(r.rt, amin=(0.0, 1.0), amax=(0.0, 1.0), pivot=(0.0, 1.0), pos=(0.0, -k * ROW_H))
        r.active = True
        content.children.append(r)
    gm.graft(d.find("Footer/CloseButtonPosition"), gm.ebutton("default", csm.loc("BUTTON_Close", "閉じる")))
    return d, LIST_TOP + h + 10.0 - gm.POP_HEADER


def daily_name(colour, level):
    """the challenge's name without its level (the badge says it)."""
    return sm.daily_title(colour, level).replace(es.LEVELS[level][0], "").strip(" \u3000")


def daily_rows(day, start_zone, turns):
    out = []
    for t in range(turns):
        z = start_zone + t
        out.append(turn_row(str(turns - t), es.slot_kinds(day + z // 4, z % 4), t))
    return out


def weekly_rows(day, zone, count):
    out = []
    for k in range(count):
        z = zone + k
        wd = es.civil(day + z // 4)[3]
        out.append(turn_row("%s\n%s" % (WEEKDAY[wd], ZONE[z % 4]), es.slot_kinds(day + z // 4, z % 4), k, small=True, rest=False))
    return out


def kind_attrs(kind, weights):
    """the attributes a command raises, the one it raises most first."""
    return sorted(es.KIND_ATTRS[kind], key=lambda a: -weights[kind][a - 1])


def command_info(base):
    """コマンド情報 over the deck select: the timetable's window and heading, the 13 kinds and 休む in two columns."""
    d = gm.load(F_TIMETABLE)
    gm.edit(d, texts={"Header/Title": "コマンド情報", "Turn/Text": "", "Command/Text": "コマンドと上がる彼氏力"},
            active={"ChallengeTitlePane": False, "Scroll View": False, "Turn": False})
    pane = d.find("Content/CommandListPane")
    top, h = INFO_TOP, INFO_H
    pane.rt = dict(pane.rt, size=(688.0, h), pos=(0.0, -top - h / 2.0))
    head = pane.find("Command")
    head.rt = dict(head.rt, size=(646.0, 50.0), pos=(0.0, h / 2.0 - 45.0))
    gm.graft(d.find("Footer/CloseButtonPosition"), gm.ebutton("default", csm.loc("BUTTON_Close", "閉じる")))
    content = INFO_CONTENT
    cv, shown = gm.popup(base, d, content)
    assert shown == content, "the window is scrolled"
    y0 = (BH - (content + gm.POP_EXTRA) * S) / 2.0 + (top + 78.0) * S
    x0, cw, ch = BW / 2.0 - 323.0 * S, 323.0 * S, 27.0
    w = es.kind_weights(es.command_rows())
    for k in range(14):
        kind = k + 1
        x, y = int(round(x0 + (k // 7) * cw)), int(round(y0 + (k % 7) * ch))
        if k % 7 % 2 == 0:
            gm.over(cv, gm.blank(int(round(cw)) - 1, int(ch), [v / 255.0 for v in GREYS[1]]), x, y)
        command_face.place(cv, kind, lay.Rect(x + 3, y + 3, 21, 21))
        body = lay.Rect(x + 27, y, int(cw) - 27 - 3, int(ch))
        name = gc.text_img(es.KINDS[kind], 8, gm.INK)
        lay.place(cv, name, body, halign=0)
        if kind == KIND_REST:
            lay.place(cv, gc.text_img("気力回復", 8, gm.TEAL, bold=True), body, halign=2)
            continue
        icons = [gc.scaled("icon_school_zokusei_%02d" % a, 13, 13) for a in kind_attrs(kind, w)]
        n = len(icons)
        for j, ic in enumerate(icons):
            step = 14 if n < 3 else 10
            gm.over(cv, ic, body.x1 - 13 - (n - 1 - j) * step, y + 7)
    return cv


def main(out):
    os.makedirs(out, exist_ok=True)
    c = im.Ctx()
    ds = csm.screen_deck_select(c.P, c.m, c.deck)
    base = ds[TH + 6:]
    day = next(k for k in range(9700, 9900) if es.civil(k)[:3] == (2026, 11, 10))
    d, h = timetable(daily_rows(day, 1, 5), "初級", daily_name(1, 0), "残り\nターン")
    cv, shown = gm.popup(base, d, h)
    gm.save(gm.pair(ds[:TH], cv), os.path.join(out, "timetable_daily.png"))
    d, h = timetable(daily_rows(day, 1, 7), "上級", daily_name(1, 2), "残り\nターン")
    cv, shown = gm.popup(base, d, h)
    gm.save(gm.pair(ds[:TH], cv), os.path.join(out, "timetable_daily7.png"))
    gm.save(gm.pair(ds[:TH], command_info(base)), os.path.join(out, "command_info.png"))
    d, h = timetable(weekly_rows(day, 1, 8), "中級", "今週のミッション", "時間")
    cv, shown = gm.popup(base, d, h)
    gm.save(gm.pair(ds[:TH], cv), os.path.join(out, "timetable_weekly.png"))


if __name__ == "__main__":
    main(sys.argv[1])
