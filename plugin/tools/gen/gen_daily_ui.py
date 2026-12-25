# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The playable 成長チャレンジ's screens, baked by gen_school_ui.py the same way as the other school screens."""
import os

import numpy as np

import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import cards_sub_mock as csm
import daily2_mock as d2
import dailyplay_mock as dp
import every_growth as eg
import every_school as es
import gen_cards_ui as gc
import gen_gacha_ui as gg
import growth_mock as gm
import interrupt_mock as im
import layout as lay
import school_mock as sm
import schoolux_mock as sx

S, TW, TH, BW, BH = gc.S, gc.TW, gc.TH, gc.BW, gc.BH
loc = csm.loc
import local_paths
PLAY_MOCKS = os.path.join(local_paths.SCRATCH, "scratch_dailyplay", "mocks")
DAILY2_MOCKS = os.path.join(local_paths.SCRATCH, "scratch_daily2", "mocks")
PAGES = d2.PAGES
AP_MAX_MIN, AP_MAX_MAX = 30, 99
NODE_OPEN, NODE_LOCKED, NODE_CAPPED = 0, 1, 2
DIM_A = im.DIM_A
CUTIN_DIM = 0.35
REST = es.DAILY_REST
KINDS = list(range(1, 15))


def tab_rect():
    old = sx.tab_old(0, daily_info=True)
    new = sx.tab(0)
    h, w = max(old.shape[0], new.shape[0]), max(old.shape[1], new.shape[1])
    x = int(round(gg.DECK_COUNT.cx - w / 2.0)) - 2
    y = int(round(gg.DECK_COUNT.cy - h / 2.0)) - 2
    x0, y0 = max(0, x), max(0, y)
    return (x0, y0, min(BW, x + w + 4) - x0, min(BH, y + h + 4) - y0)


goal_label, ap_label = dp.goal_label, dp.ap_label


def drop_rows(colour, level):
    drop = eg.GROWTH_DROP[level]
    rows = [(eg.item_id(1, colour), "×%d" % eg.growth_candy(colour, level)), (eg.item_id(2, colour), "×%d" % drop["t2"])]
    rows += [(eg.item_id(3, colour), "%d%%" % round(drop["t3"] * 100))] if drop["t3"] else []
    return [r for r in rows if r[1] != "×0"]


AP_RED = (0.9, 0.25, 0.3, 1)


def build_grow(g, P):
    scr = g.Screen("GROW")
    top, bot = scr.top, scr.bot
    TXT = lambda: g.TXT
    top.still(g.drawn(TH, lambda cv: gc.over(cv, gg.screen(TH), 0, 0)))
    tg = {"title": ["QuestTitlePane/TitleText"]}
    for tag, img in g.prefab_runs(g.grow_title_call(dp.title(1, 0)), tg):
        if tag is None:
            top.still(g.at_screen(img, TH))
        else:
            top.value("title", "GR_TITLE")
    TXT().family("GR_TITLE", (len(PAGES), 3), [TXT().add(*g.at_screen(g.only_tag(g.grow_title_call(dp.title(c, lv)), tg,
                                                                                  "title"), TH))
                                              for c in PAGES for lv in range(3)])
    gi = {"rest": ["Rest/CountText"], "reset": ["Reset/TimeText"]}
    info_at = lambda img: g.drawn(TH, lambda cv: gg.centered(cv, img, TW / 2.0, 92))
    base = (eg.GROWTH_PLAYS_PER_DAY, g.RESET_TEXTS[4])
    for tag, img in g.prefab_runs(g.grow_info_call(*base), gi):
        if tag is None:
            top.still(info_at(img))
        else:
            top.value(tag, "GR_" + tag.upper())
    TXT().family("GR_REST", (eg.GROWTH_PLAYS_PER_DAY + 1,), [
        TXT().add(*info_at(g.only_tag(g.grow_info_call(r, base[1]), gi, "rest"))) for r in range(eg.GROWTH_PLAYS_PER_DAY + 1)])
    TXT().family("GR_RESET", (len(g.RESET_TEXTS),), [TXT().add(*info_at(g.only_tag(g.grow_info_call(base[0], t), gi, "reset")))
                                                      for t in g.RESET_TEXTS])
    cy = [dp.TOP_ROW_CY[k] for k in (1, 2, 3, 5, 6, 7)]
    for key, y in (("K_GOAL_HEAD", dp.TOP_ROW_CY[0]), ("K_REWARD_HEAD", dp.TOP_ROW_CY[4])):
        top.still(g.row_at(dp.head_row(loc(getattr(dp, key), "")), TW / 2.0, y, TH))
    plate, _, _, _ = g.info_row_parts(None, "")
    for k in range(5):
        top.still(g.row_at(plate, TW / 2.0, cy[k], TH))
    TXT().family("GR_PLATE5", (1,), [TXT().add(*g.row_at(plate, TW / 2.0, cy[5], TH))])
    icons, labels = [], []
    for c in PAGES:
        icon = gc.scaled("icon_school_zokusei_%02d" % c, 20, 20) if c < 5 else None
        _, ic, lb, _ = g.info_row_parts(icon, goal_label(c))
        icons.append(TXT().add(*g.row_at(ic, TW / 2.0, cy[0], TH)) if icon is not None else -1)
        labels.append(TXT().add(*g.row_at(lb, TW / 2.0, cy[0], TH)))
    TXT().family("GR_GICON", (len(PAGES),), icons)
    TXT().family("GR_GLABEL", (len(PAGES),), labels)
    TXT().family("GR_GOAL", (len(es.daily_goal_values()),),
                 [TXT().add(*g.row_at(g.info_row_parts(None, "", "%d pt" % gl)[3], TW / 2.0, cy[0], TH))
                  for gl in es.daily_goal_values()])
    top.value("goal_icon", "GR_GICON")
    top.value("goal_label", "GR_GLABEL")
    top.value("goal", "GR_GOAL")
    TXT().family("GR_TURNS", (3,), [TXT().add(*g.row_at(g.info_row_parts(None, dp.turns_label(lv))[2], TW / 2.0, cy[1], TH))
                                    for lv in range(3)])
    top.value("turns", "GR_TURNS")
    ids, offs = [], []
    for mx in range(AP_MAX_MIN, AP_MAX_MAX + 1):
        offs.append(len(ids))
        for ap in range(mx + 1):
            _, _, lb, _ = g.info_row_parts(None, ap_label(ap, mx))
            ids.append(TXT().add(*g.row_at(lb, TW / 2.0, cy[2], TH)))
    TXT().family("GR_APLABEL", (len(ids),), ids)
    top.value("ap_label", "GR_APLABEL")
    TXT().family("GR_APCOST", (3, 2), [TXT().add(*g.row_at(g.info_row_parts(None, "", "%d" % es.DAILY["ap"][lv],
                                                                            gm.TEAL if ok else AP_RED)[3], TW / 2.0, cy[2], TH))
                                       for lv in range(3) for ok in (True, False)])
    top.value("ap_cost", "GR_APCOST")
    fams = {"icon": [], "label": [], "value": []}
    for k in range(3):
        for c in PAGES:
            for lv in range(3):
                rows = drop_rows(c, lv)
                if k >= len(rows):
                    for f in fams.values():
                        f.append(-1)
                    continue
                it, val = rows[k]
                _, ic, lb, vl = g.info_row_parts(g.item_icon(it), eg.item_name(it), val)
                fams["icon"].append(TXT().add(*g.row_at(ic, TW / 2.0, cy[3 + k], TH)))
                fams["label"].append(TXT().add(*g.row_at(lb, TW / 2.0, cy[3 + k], TH)))
                fams["value"].append(TXT().add(*g.row_at(vl, TW / 2.0, cy[3 + k], TH)))
    for part, ids in fams.items():
        TXT().family("GR_D%s" % part.upper(), (3, len(PAGES), 3), ids)
    top.value("row5_plate", "GR_PLATE5")
    for k in range(3):
        for part in ("icon", "label", "value"):
            top.value("drop%d_%s" % (k, part), "GR_D%s" % part.upper())
    bot.still(g.drawn(BH, lambda cv: gc.over(cv, gg.screen(BH, loc("LABEL_SchoolMissionSelect_Title", "スクールチャレンジ選択")),
                                             0, 0), BW))
    bot.still(g.drawn(BH, lambda cv: gg.panel(cv, *gg.DECK_BOARD), BW))
    bot.still(g.drawn(BH, lambda cv: sx.place_tab(cv, sx.tab(0)), BW))
    hits = csm.challenge_tab_hits(0)
    scr.rects["tab_any"], scr.rects["tab_limited"] = hits[1], hits[2]
    nodes = []
    for k in range(3):
        for c in PAGES:
            for st in (NODE_OPEN, NODE_LOCKED, NODE_CAPPED):
                nodes.append(TXT().add(dp.node(c, k, locked=st == NODE_LOCKED, capped=st == NODE_CAPPED), 0, 0))
    TXT().family("GR_NODE", (3, len(PAGES), 3), nodes)
    n0 = TXT().pak.sprites[nodes[0]][7]
    TXT().family("GR_MARK", (1,), [TXT().add(sx.selected_marker(n0.shape[1], n0.shape[0]), 0, 0)])
    for k in range(3):
        x, y = (BW - n0.shape[1]) // 2, gg.DECK_PANEL.y + 4 + k * (n0.shape[0] + 6)
        bot.value("node%d" % k, "GR_NODE", at=(x, y))
        bot.value("mark%d" % k, "GR_MARK", at=(x - sx.PAD, y - sx.PAD))
        scr.rects["node%d" % k] = (x, y, n0.shape[1], n0.shape[0])
    pr = lay.Rect(gg.DECK_PANEL.x + 40, gg.DECK_BOARD.y1 - gc.ARROW_H - 4, gg.DECK_PANEL.w - 80, gc.ARROW_H)
    bot.still(g.drawn(BH, lambda cv: gc.over(cv, gc.scaled("btn_left", gc.ARROW_W, gc.ARROW_H), pr.x, pr.y), BW))
    bot.still(g.drawn(BH, lambda cv: gc.over(cv, gc.scaled("btn_right", gc.ARROW_W, gc.ARROW_H), pr.x1 - gc.ARROW_W, pr.y), BW))
    TXT().family("GR_PAGE", (len(PAGES),), [
        TXT().add(*g.drawn(BH, lambda cv, k=k: lay.place(cv, gc.text_img("%d/%d" % (k + 1, len(PAGES)), 8, gg.INK), pr), BW))
        for k in range(len(PAGES))])
    bot.value("page", "GR_PAGE")
    scr.rects["pager"] = tuple(pr)
    g.footer_back(bot, P)
    return scr


def grow_values(g, colour, level, rest, reset, ap, ap_max, open_, marked, capped, girl=dp.MOCK_GIRL):
    """the slots of the デイリー page (school_ui_draw.cpp SchGrowthValues) for the girlfriend girl."""
    page = PAGES.index(colour)
    fam = g.fam
    v = {"title": fam("GR_TITLE", page, level), "rest": fam("GR_REST", rest), "reset": fam("GR_RESET", reset),
         "goal_icon": fam("GR_GICON", page), "goal_label": fam("GR_GLABEL", page),
         "goal": fam("GR_GOAL", es.daily_goal_values().index(es.daily_goal(colour, level, girl))),
         "turns": fam("GR_TURNS", level),
         "ap_cost": fam("GR_APCOST", level, 0 if ap >= es.DAILY["ap"][level] else 1),
         "page": fam("GR_PAGE", page)}
    offs = sum(m + 1 for m in range(AP_MAX_MIN, ap_max))
    v["ap_label"] = g.TXT.fam["GR_APLABEL"][1][offs + ap]
    rows = drop_rows(colour, level)
    v["row5_plate"] = fam("GR_PLATE5", 0) if len(rows) > 2 else -1
    for k in range(3):
        for part in ("icon", "label", "value"):
            v["drop%d_%s" % (k, part)] = fam("GR_D%s" % part.upper(), k, page, level)
    for k in range(3):
        st = NODE_LOCKED if not open_[k] else NODE_CAPPED if capped else NODE_OPEN
        v["node%d" % k] = fam("GR_NODE", k, page, st)
        v["mark%d" % k] = fam("GR_MARK", 0) if k == marked else -1
    return v


def unlock_detail(level=1, day=1):
    return d2.unlock_dialog(level, day)


def ap_short_detail(ap=2, cost=3):
    """ＡＰ不足 with the 行動ポイント left and the level's cost."""
    d = gm.load(dp.F_NOT_ACHIEVED)
    gm.edit(d, active={"NoticeBg": True, "NoticeBg_LostItem": False},
            texts={"Header/TitleText": loc("LABEL_SchoolMissionSelect_APShortageAndAPMaxDialog_Title", "ＡＰ不足"),
                   "Content/MessageText": loc("LABEL_SchoolMissionSelect_APShortageAndAPMaxDialog_Message",
                                              "ＡＰが不足しているため、このチャレンジを行うことができませんでした。"),
                   "NoticeBg/NoticeText": "行動ポイント %d ／ 必要 %d" % (ap, cost)})
    gm.graft(d.find("Footer/CloseButtonPosition"), gm.ebutton("default", loc("BUTTON_Close", "閉じる")))
    return d


def not_achieved_detail():
    return dp.not_achieved_dialog()


def retire_detail():
    """RestartConfirmDialog with EVERY's notice for a play whose AP was taken: LABEL_SchoolQuestRestartDialog_Notice (the AP is not given back on a retire)."""
    d = gm.load(im.F_RESTART)
    gm.edit(d, active={"NoticeBg": True, "NoticeBg_LostItem": False},
            texts={"NoticeBg/NoticeText": loc("LABEL_SchoolQuestRestartDialog_Notice", "リタイアした場合消費されたＡＰは戻りません。")})
    ft = d.find("Footer")
    gm.graft(ft.find("LeftButtonPosition"), im.button("danger", loc("LABEL_SchoolQuestRestartDialog_Button_Retire", "リタイア")))
    gm.graft(ft.find("RightButtonPosition"), im.button("primary", loc("LABEL_SchoolQuestRestartDialog_Button_Restart",
                                                                      "再開する")))
    return d


DIALOGS = {"DLGU": (unlock_detail, d2.UNLOCK_H), "DLGA": (ap_short_detail, 206.0),
           "DLGN": (not_achieved_detail, dp.NOT_ACHIEVED_H), "DLGR": (retire_detail, im.RESTART_H)}


def dialog_screen(g, key, buttons, values=None):
    """a ContentSizeSetPopUp dialog as a screen whose bottom draw list is the window (still), its value texts and its buttons (school_ui_draw.cpp SchDrawDialog draws the dim)."""
    detail, h = DIALOGS[key]
    values = values or {}
    scr = g.Screen(key)
    kw0 = {}
    for _p, _f, kws in values.values():
        kw0.update(kws[0])

    def holder(**kw):
        return gm.popup_holder(detail(**dict(kw0, **kw)), h + gm.POP_EXTRA)
    root = holder().name
    parts = list(buttons.values()) + [p for p, _f, _k in values.values()]
    still = im.render_only(holder(), lambda p: p != root and not any(b in p + "/" for b in parts))
    dim = im.render_only(holder(), lambda p: p == root)
    assert abs(float(dim[2, 2, 3]) - DIM_A / 255.0) < 1.0 / 255, float(dim[2, 2, 3])
    scr.bot.still(g.crop(still))
    for slot, (path, fam_name, kws) in values.items():
        ids = [g.TXT.add(*g.crop(im.render_only(holder(**kw), lambda p, b=path: b in p + "/"))) for kw in kws]
        g.TXT.family(fam_name, (len(ids),), ids)
        scr.bot.value(slot, fam_name)
    for hit, path in buttons.items():
        scr.bot.button(hit, g.crop(im.render_only(holder(), lambda p, b=path: b in p + "/")))
    return scr


def dialog_window(key, **kw):
    """the bottom-screen rect (x, y, w, h) of a dialog's window."""
    detail, h = DIALOGS[key]
    holder = gm.popup_holder(detail(**kw), h + gm.POP_EXTRA)
    root = holder.name
    img, x, y = im.crop(im.render_only(holder, lambda p: p != root))
    return (x, y, img.shape[1], img.shape[0])


BUTTONS_CHANGED = (50, 229, 140, 50)
SELECTOR_CHANGED = (0, 160, 240, 140)
DECK_CHANGED = (0, 60, 240, 90)
ROUND_SD = (60, 180, 100, 156)
GOAL_CHANGED = (44, 76, 20, 27)
CLEAR_PNG_COUNTS = (6, 1)
PLACE_TOL = 14.0 / 255
PLACE_MONTH = 10


def over_layer(img, box, ref):
    """the layer L with L over (box over X) == img over X for every picture X (premultiplied; img is the box with a part added)."""
    ba, ia = box[..., 3:4], img[..., 3:4]
    with np.errstate(divide="ignore", invalid="ignore"):
        la = np.where(ba > 1 - 0.5 / 255, 1.0, 1 - (1 - ia) / (1 - ba))
        target = img[..., :3] + (1 - ia) * ref
        under = box[..., :3] + (1 - ba) * ref
        need = np.where(under > 0, 1 - target / under, 0).max(axis=2, keepdims=True)
    la = np.clip(np.maximum(la, need), 0, 1)
    la = np.where(np.abs(img - box).max(axis=2, keepdims=True) > 0.5 / 255, la, 0)
    lc = np.clip(target - (1 - la) * under, 0, la)
    return np.concatenate([lc, la], 2)


def pred_layers(g, play):
    """PB_PRED1..4: the 予想 (+n) of each box as a layer over the box."""
    defs = sm.param_defines()
    for a in range(1, 5):
        boxb = sm.param(a, defs[a], S, 1000, "", 0)
        under, _base, bx0, by0 = g.box_under(play.top, a)
        ref = under[..., :3] + (1 - under[..., 3:4])
        ids = [-1]
        for n in range(1, g.PRED_MAX + 1):
            img, x, y = g.crop(over_layer(sm.param(a, defs[a], S, 1000, "", n), boxb, ref))
            ids.append(-1 if img is None else g.TXT.add(img, bx0 + x, by0 + y))
        g.TXT.family("PB_PRED%d" % a, (len(ids),), ids)
    return True


def play_pred_as_layers(g, play):
    """the play's 予想 slots drawn as PB_PRED layers (value sprites) instead of the HUD's HB_PRED deltas."""
    for a in range(1, 5):
        name = "box%d_pred" % a
        k = play.slot(name)
        play.fams[name] = ["PB_PRED%d" % a]
        play.top.ops = [("T", k, (0, 0)) if op[0] == "D" and op[1] == k else op for op in play.top.ops]


def round_top_mock(kind):
    """the round's top in the pack: CommandResult rendered whole without the plate's rows (the run time draws the plate: gen_roundfx_ui.py), i.e."""
    rmock, _px, plate_y = dp.round_result(kind, 5)
    rmock[int(plate_y) - 2:] = 0
    return rmock


def place_checks(g, play, pround, kind, slot, states):
    import gen_school_place as gp
    from PIL import Image
    season = sm.season_of_month(PLACE_MONTH)
    huds = {}
    for st, v, vt, vr in states:
        h = sm.hud(vt, cards=False)
        layer = np.zeros((TH, TW, 4))
        gm.over(layer, h, (TW - h.shape[1]) / 2.0, 0)
        if vr is not None:
            gc.over(layer, round_top_mock(kind), 0, 0)
        huds[st] = layer
    host = {("3", gp.name_of(0, slot, season)): "play3_place", ("4", gp.name_of(kind, slot, season)): "play4_place"}
    worst, where = 0.0, None
    for name in gp.names():
        pic = gp.picture_f(name)
        side = g.Side(play, "top", TH)
        side.ops = [("S", pic, 0, 0)] + play.top.ops[1:]
        for st, v, vt, vr in states:
            ours = side.compose(v)
            if vr is not None:
                gc.over(ours, pround.top.compose(vr), 0, 0)
            mock = pic.copy()
            gc.over(mock, huds[st], 0, 0)
            d = float(np.abs(ours[..., :3] - mock[..., :3]).max())
            if d > worst:
                worst, where = d, (name, st)
            if (st, name) in host:
                out = os.path.join(os.path.dirname(g.INC), "place_mock_%s.png" % host[(st, name)])
                Image.fromarray(np.round(np.clip(mock[..., :3], 0, 1) * 255).astype(np.uint8)).save(out)
    print("  %-26s draw list vs mock over %d pictures: max error %.1f / 255 (%s, state %s)"
          % ("play top over the places", len(gp.names()), worst * 255, where[0], where[1]))
    if worst > PLACE_TOL:
        raise SystemExit("the play's top over %s (state %s): %.1f / 255 over PLACE_TOL" % (where + (worst * 255,)))


def dialog_check(g, name, scr, values, base, kw, png=None, folder=None, region_only=True):
    """the dialog's draw list over `base` dimmed as the plugin draws it, against gm.popup's render of the same dialog."""
    detail, h = DIALOGS[scr.key]
    ours = im.dimmed(base)
    lay_ = scr.bot.compose(values)
    gc.over(ours, lay_, 0, 0)
    mock, _ = gm.popup(base, detail(**kw), h)
    d = float(np.abs(ours[..., :3] - mock[..., :3]).max())
    print("  %-26s dialog vs mock: max error %.1f / 255" % (name, d * 255))
    if d > 2.0 / 255:
        raise SystemExit("%s: the dialog's draw list does not compose the mock" % name)
    a = g.approved(png, "bot", folder) if png else None
    if a is not None:
        m = np.round(mock[..., :3] * 255) / 255.0
        if region_only:
            img, x, y = g.crop(lay_)
            sl = (slice(y, y + img.shape[0]), slice(x, x + img.shape[1]))
            dm = float(np.abs(m[sl] - a[sl]).max())
        else:
            dm = float(np.abs(m - a).max())
        if dm > 1.0 / 255:
            raise SystemExit("%s: the mock rendered here differs from the reference %s by %.0f / 255" % (name, png, dm * 255))


def build_dialogs(g):
    variants = [dict(level=lv, day=eg.GROWTH_UNLOCK_DAYS[lv] - rest) for lv in (1, 2)
                for rest in range(1, eg.GROWTH_UNLOCK_DAYS[lv])]
    u = dialog_screen(g, "DLGU", {"close": "/CloseButtonPosition/"}, {"text": ("/UnlockConditionText", "DU_TEXT", variants)})
    av = [dict(ap=ap, cost=c) for c in es.DAILY["ap"] for ap in range(c)]
    a = dialog_screen(g, "DLGA", {"close": "/CloseButtonPosition/"}, {"notice": ("/NoticeBg/NoticeText", "DA_NOTICE", av)})
    n = dialog_screen(g, "DLGN", {"close": "/CloseButtonPosition/"})
    r = dialog_screen(g, "DLGR", {"retire": "/LeftButtonPosition/", "resume": "/RightButtonPosition/"})
    return [u, a, n, r]


PLAY_HIDE = ["CardAndCommandInformations"]


def max_layer(a, defs):
    """box a at its goal as a layer M over the base box B (the four places of 1000 the deltas start from): M over B is the box at its goal (A)."""
    A = sm.param(a, defs[a], S, 1000, "", 0, at_max=True)
    B = sm.param(a, defs[a], S, 1000, "", 0)
    ba, aa = B[..., 3:4], A[..., 3:4]
    opaque = ba >= 1.0 - 1e-9
    ma = np.where(opaque, np.where(np.abs(A - B).max(axis=2, keepdims=True) > 1e-9, 1.0, 0.0),
                  np.clip((aa - ba) / np.maximum(1.0 - ba, 1e-9), 0.0, 1.0))
    rgb = np.clip(A[..., :3] - B[..., :3] * (1.0 - ma), 0.0, 1.0)
    rgb = np.where(opaque, np.where(ma > 0, A[..., :3], 0.0), rgb)
    return np.concatenate([rgb, ma], axis=2)


def build_play(g, P, m, hscr):
    """PLAY: the top (the HUD of the play, one pack: no picture) and the command select below it (one pack per season)."""
    import time
    t0 = time.time()
    scr = g.Screen("PLAY")
    top, bot = scr.top, scr.bot
    W = int(round(750 * S))
    hx = (TW - W) / 2.0
    scr.picture = g.drawn(TH, lambda cv: gc.over(cv, sm.hud_backdrop(TW, TH, 0), 0, 0))
    top.still(scr.picture)
    at_hud = lambda img: g.drawn(TH, lambda cv: gm.over(cv, img, hx + (W - img.shape[1]) / 2.0, 0))
    base = dict(level=0, weekday=2, slot=1, command=None, bonus=0, T=5, played=1)

    def call(name=None, **kw):
        return g.hud_call(extra_hide=PLAY_HIDE, name=name or dp.title(1, 0), ring_of=sm.ring_state, **dict(base, **kw))
    own = {"name": "PL_NAME", "ring_g": "PL_RING_G", "ring_b": "PL_RING_B"}
    for tag, img in g.prefab_runs(call(), g.HUD_GROUPS):
        if tag is None:
            top.still(at_hud(img))
        else:
            top.value(tag, own.get(tag, "HU_" + tag.upper()))
    g.TXT.family("PL_NAME", (len(PAGES), 3), [g.TXT.add(*at_hud(g.only_tag(call(name=dp.title(c, lv)), g.HUD_GROUPS, "name")))
                                              for c in PAGES for lv in range(3)])
    states = [(T, p) for T in es.DAILY["turns"] for p in range(T + 1)]
    for tag in ("ring_g", "ring_b"):
        g.TXT.family("PL_" + tag.upper(), (len(states),), [g.TXT.add(*at_hud(g.only_tag(call(T=T, played=p), g.HUD_GROUPS, tag)))
                                                         for T, p in states])
    for tag, want, kw in (("weekday", g.fam("HU_WEEKDAY", 4), dict(weekday=4)), ("zone", g.fam("HU_ZONE", 2), dict(slot=2))):
        mine = g.TXT.add(*at_hud(g.only_tag(call(**kw), g.HUD_GROUPS, tag)))
        assert mine == want, (tag, mine, want)
    _, found = gm.prefab("level4", rects=["SchoolHeader/SpiritGauge"],
                         active={k: False for k in g.HUD_HIDE + PLAY_HIDE + ["IncreaseMask"]},
                         size=(750, sm.TOP_UNITS), path=sm.SCENE, scale=S, pad=0, exact=True, plate_fixed=sm.header_scales())
    gr = found["SchoolHeader/SpiritGauge"]
    gcx, gcy = gr.x + gr.w / 2.0, gr.y + gr.h / 2.0
    ui_w = call()().shape[1]
    ox = (W - ui_w) / 2.0
    img, gkw0 = g.gauge_parts(100, 100, sm.spirit_face(100)[0])
    gx, gy = hx + ox + gcx - img.shape[1] / 2.0, gcy - img.shape[0] / 2.0
    top.value("gauge", "HU_GAUGE")
    top.still(g.drawn(TH, lambda cv: gm.over(cv, g.gauge_text(gkw0, "", "", "label"), gx, gy)))
    top.value("rate", "HU_RATE")
    top.value("delta", "HU_DELTA")
    top.value("balloon", "HU_BALLOON")
    defs = sm.param_defines()
    goals = es.daily_goal_values()
    for a in range(1, 5):
        top.value("box%d_gray" % a, "HB_GRAY%d" % a)
        top.value("box%d_run0" % a, "HB_RUN%d_0" % a)
        under, scr_base, bx0, by0 = g.box_under(top, a)
        assert np.abs(under - g.box_under(hscr.top, a)[0]).max() < 1e-9, "box %d: the HUD's deltas would not fit here" % a
        ids = []
        for gl in goals:
            img = sm.param(a, defs[a], S, 1000, str(gl), 0)
            ids.append(g.TXT.add(*g.box_delta(under, scr_base, img, bx0, by0)))
        g.TXT.family("PB_GOAL%d" % a, (len(ids),), ids)
        top.delta("box%d_goal" % a, "PB_GOAL%d" % a)
        for tag in ("c3", "c2", "c1", "c0"):
            top.delta("box%d_%s" % (a, tag), "HB_%s%d" % (tag.upper(), a))
        g.TXT.family("PB_MAX%d" % a, (1,), [g.TXT.add(*g.drawn(TH, lambda cv, a=a: gc.over(cv, max_layer(a, defs), bx0, by0)))])
        top.value("box%d_max" % a, "PB_MAX%d" % a)
        top.delta("box%d_pred" % a, "HB_PRED%d" % a)
    cg = {"cpanel": ["StartCover/FullScreen", "StartCover/CoverUpper", "StartCover/CoverUpperGradation",
                     "StartCover/CoverLowerGradation", "StartCover/CoverLower"],
          "cweek": ["StartCover/DayOfTheWeekText"], "cmonth": ["StartCover/MonthText"], "cline": ["StartCover/TurnLineImage"],
          "crest": ["StartCover/RestTurnText"]}
    for tag in ("cpanel", "cweek", "cmonth", "cline", "crest"):
        top.value(tag, "PC_" + tag.upper())
    g.TXT.family("PC_CPANEL", (1,), [g.TXT.add(*at_hud(g.only_tag(cover_call(g), cg, "cpanel")))])
    g.TXT.family("PC_CLINE", (1,), [g.TXT.add(*at_hud(g.only_tag(cover_call(g), cg, "cline")))])
    g.TXT.family("PC_CWEEK", (7,), [g.TXT.add(*at_hud(g.only_tag(cover_call(g, weekday=k), cg, "cweek"))) for k in range(7)])
    g.TXT.family("PC_CMONTH", (12,), [g.TXT.add(*at_hud(g.only_tag(cover_call(g, month=k + 1), cg, "cmonth"))) for k in range(12)])
    g.TXT.family("PC_CREST", (3,), [g.TXT.add(*at_hud(g.only_tag(cover_call(g, turns=t), cg, "crest")))
                                    for t in es.DAILY["turns"]])
    cut = []
    for a in range(1, 5):
        typ = ("TextPhysical", "TextKnowledge", "TextSensibility", "TextAppeal")[a - 1]
        c = gm.prefab(dp.F_CUTIN, size=(750, TH / S), pad=0, exact=True, active={typ: True, "HaloWithMask": False})
        cut.append(g.TXT.add(*g.drawn(TH, lambda cv, c=c: gm.over(cv, c, (TW - c.shape[1]) / 2.0, 0))))
    g.TXT.family("PC_CUTIN", (4,), cut)
    print("  play: top in %.0f s" % (time.time() - t0))
    build_command(g, scr, m)
    print("  play: built in %.0f s" % (time.time() - t0))
    return scr


def g_cover_texts(weekday=2, month=10, turns=5):
    wk = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[weekday]
    z = loc("LABEL_School_StartCover_Zenkaku_%d" % turns, "%d" % turns)
    return {"StartCover/DayOfTheWeekText": loc("LABEL_School_StartCover_%s" % wk, wk),
            "StartCover/MonthText": loc("LABEL_School_StartCover_Month_%d" % month, "%d" % month),
            "StartCover/RestTurnText": loc("LABEL_School_StartCover_RestTurnFormat", "{0}{1}").replace(
                "{0}", loc("LABEL_School_StartCover_Null", "")).replace("{1}", z)}


COVER_HIDE = ["SelectCommand", "CommandResult", "SchoolFooter", "AutoButtonPosition", "MenuButtonPosition", "TreasureBoxes",
              "CommandResult_BackImage", "DebugButtonPosiiton", "DebugClearButtonPosiiton", "DebugMarathonClearButtonPosiiton",
              "CommandCursor", "YohouEffectPosition", "SchoolHeader", "BoyFriendParameters", "CardAndCommandInformations",
              "SpecialStartEffectRoot", "PlayArea(tutorial)", "CommandSelectArea(tutorial)"]


def cover_call(g, **kw):
    return lambda: gm.prefab("level4", path=sm.SCENE, size=(750, sm.TOP_UNITS), scale=S, pad=0, exact=True,
                             active={k: False for k in COVER_HIDE}, texts=g_cover_texts(**kw))


def cover_mock(top, weekday, month, turns):
    """the start cover over the play's top (OURS state of EVERY's StartCover: its texts, the cover panels have no picture in the client)."""
    out = top.copy()
    c = cover_call(None, weekday=weekday, month=month, turns=turns)()
    gm.over(out, c, (TW - c.shape[1]) / 2.0, 0)
    return out


CMD_GROUPS = {"cmdname": ["CommandBonus/CommandNameText"], "cmdbonus": ["CommandBonus/BonusValueText"],
              "menu": ["MenuButtonPosition"]}


def scene_call(texts=None, active=None):
    hide = ["SchoolHeader", "BoyFriendParameters", "StartCover", "CommandResult", "TreasureBoxes", "DebugButtonPosiiton",
            "DebugClearButtonPosiiton", "DebugMarathonClearButtonPosiiton", "CommandResult_BackImage", "AutoButtonPosition",
            "CommonFooterMask", "SpecialStartEffectRoot", "PlayArea(tutorial)", "CommandSelectArea(tutorial)",
            "SchoolCommandSelectArrowEffect01"]
    act = {k: False for k in hide}
    act.update(active or {})
    return lambda: gm.prefab("level4", path=sm.SCENE, size=(750, BH / S), pad=0, exact=True, texts=texts or {}, active=act)


def build_command(g, scr, m):
    bot = scr.bot
    scr.seasons_bot = [g.drawn(BH, lambda cv, k=k: gc.over(cv, sm.hud_backdrop(BW, BH, k), 0, 0), BW)
                       for k in range(len(sm.SEASONS))]
    bot.still(scr.seasons_bot[0])

    def texts(kind=5, bonus=0):
        return {"CommandBonus/CommandNameText": es.KINDS[kind], "CommandBonus/BonusValueText": dp.bonus_text(bonus)}
    act = {"SelectedCommandBgRoot": False, dp.ARROW: False}
    call = scene_call(texts(), act)
    ui = call()
    ox = (BW - ui.shape[1]) / 2.0
    at = lambda img: g.drawn(BH, lambda cv: gm.over(cv, img, ox, 0), BW)
    for tag, img in g.prefab_runs(call, CMD_GROUPS):
        if tag is None:
            bot.still(at(img))
        elif tag == "menu":
            bot.button("menu", at(img))
        else:
            bot.value(tag, "PC_" + tag.upper())
    g.TXT.family("PC_CMDNAME", (15,), [-1] + [g.TXT.add(*at(g.only_tag(scene_call(texts(k), act), CMD_GROUPS, "cmdname")))
                                              for k in KINDS])
    g.TXT.family("PC_CMDBONUS", (g.PCT_MAX + 1,), [g.TXT.add(*at(g.only_tag(scene_call(texts(5, b), act), CMD_GROUPS,
                                                                             "cmdbonus"))) for b in range(g.PCT_MAX + 1)])
    _, rc, ox_ = dp.bottom_scene(texts=texts(), active=act, rects=["SelectCommand/CommandSelector"])
    assert ox_ == ox
    sel = rc["SelectCommand/CommandSelector"]
    cx0, cy0 = ox + sel.x + sel.w / 2.0, sel.y + sel.h / 2.0
    xs = [cx0 + (j - 2) * 140 * S for j in range(5)]

    def placed_at(img, x, y):
        return int(round(x - img.shape[1] / 2.0)), int(round(y - img.shape[0] / 2.0))
    faces, offs = [], {}
    for bon in (0, 1):
        for k in KINDS:
            b = dp.command_button(k, es.MISSION["bonus_pct"] if bon else None)
            x, y = placed_at(b, xs[0], cy0)
            faces.append(g.TXT.add(b, x, y))
            offs[(bon, k)] = [placed_at(b, xx, cy0)[0] - x for xx in xs]
    g.TXT.family("PC_BUTTON", (2, len(KINDS)), faces)
    sh = offs[(0, 1)]
    assert all(o == sh for o in offs.values()), "the buttons' shifts differ by face"
    scr.rects.update(button_rects())


def button_rects():
    """the five buttons' tap boxes: each face's own pixels (CommandButton's prefab canvas has a margin that would overlap the neighbours)."""
    texts = {"CommandBonus/CommandNameText": es.KINDS[5], "CommandBonus/BonusValueText": ""}
    _, rc, ox = dp.bottom_scene(texts=texts, active={"SelectedCommandBgRoot": False}, rects=["SelectCommand/CommandSelector"])
    sel = rc["SelectCommand/CommandSelector"]
    cx0, cy0 = ox + sel.x + sel.w / 2.0, sel.y + sel.h / 2.0
    b0 = dp.command_button(1)
    ink, ix, iy = crop_ink(b0)
    out = {}
    for j in range(5):
        x = int(round(cx0 + (j - 2) * 140 * S - b0.shape[1] / 2.0))
        y = int(round(cy0 - b0.shape[0] / 2.0))
        out["btn%d" % j] = (x + ix, y + iy, ink.shape[1], ink.shape[0])
    return out


def crop_ink(p):
    a = p[..., 3] > 0.0
    ys, xs = np.where(a)
    return p[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy(), int(xs.min()), int(ys.min())


def round_screens(g):
    """PROUND (CommandResult over the classroom) and PFAIL (the classroom under チャレンジ未達成), season packs."""
    out = []
    f = g.Screen("PFAIL")
    f.seasons_bot = [g.drawn(BH, lambda cv, k=k: gc.over(cv, sm.hud_backdrop(BW, BH, k), 0, 0), BW) for k in range(len(sm.SEASONS))]
    f.bot.still(f.seasons_bot[0])
    ui = scene_call(active={"SelectCommand": False, "CardAndCommandInformations": False})()
    f.bot.still(g.drawn(BH, lambda cv: gm.over(cv, ui, (BW - ui.shape[1]) / 2.0, 0), BW))
    out.append(f)
    r = g.Screen("PROUND")
    r.seasons_bot = [g.drawn(BH, lambda cv, k=k: gc.over(cv, sm.hud_backdrop(BW, BH, k), 0, 0), BW) for k in range(len(sm.SEASONS))]
    r.bot.still(r.seasons_bot[0])
    ui = scene_call(active={"SelectCommand": False, "CardAndCommandInformations": False})()
    r.bot.still(g.drawn(BH, lambda cv: gm.over(cv, ui, (BW - ui.shape[1]) / 2.0, 0), BW))
    at = lambda img: g.drawn(TH, lambda cv: gm.over(cv, img, (TW - img.shape[1]) / 2.0, 0))
    r.top.value("balloon", "PR_BALLOON")
    g.TXT.family("PR_BALLOON", (6,), [-1] + [g.TXT.add(*at(render_result(lambda p: "/ResultBalloon" in p + "/",
                                                                         success=sv))) for sv in range(1, 6)])
    out.append(r)
    return out


def balloon_centre():
    """the success balloon's centre on the top screen (px): CommandResult/ResultBalloon's rect, as round_result places CommandResult."""
    root = gm.load("level4", sm.SCENE + "/CommandResult")
    root.active = True
    gm.edit(root, active={"ExecutedCommandBg": False, "SameAsCommandSelector": False})
    cr, rc = gm.render(root, (750.0, TH / S + dp.footer_units()), rects=["ResultBalloon"])
    b = rc["ResultBalloon"]
    return (TW - cr.shape[1]) / 2.0 + b.x + b.w / 2.0, b.y + b.h / 2.0


def render_result(pred, kind=5, success=5, slot=1):
    root = gm.load("level4", sm.SCENE + "/CommandResult")
    root.active = True
    gm.edit(root, active={"ExecutedCommandBg": True, "SameAsCommandSelector": False},
            sprites={"CommanIconImage": dp.face(kind), "ResultIcon": dp.RESULT_ICON[success]},
            texts={"ExecutedCommandBg/CommandName": es.KINDS[kind],
                   "ExecutedCommandBg/TimeZoneText": gm.ed.loc(sm.TIME_ZONE_KEYS[slot],
                                                              ("MORNING", "AFTERNOON", "EVENING", "NIGHT")[slot])})
    ed = gm.ed
    orig = ed.Renderer.render

    def render(rr, rt, bg=None):
        inner = getattr(rr, "keep", None)

        def keep(node, anc, kindn):
            pth = "/".join(getattr(n, "name", "") for n in tuple(anc) + (node,))
            return pred(pth) and (inner(node, anc, kindn) if inner is not None else True)
        rr.keep = keep
        try:
            return orig(rr, rt, bg)
        finally:
            rr.keep = inner
    ed.Renderer.render = render
    try:
        return gm.render(root, (750.0, TH / S + dp.footer_units()))
    finally:
        ed.Renderer.render = orig


def clear_counts():
    """{item index: the counts a 成長チャレンジ drop of it can have} (every_growth.GROWTH_DROP: candies and 本 by level, the rarer items one at a time)."""
    counts = {}
    for lv, d in enumerate(eg.GROWTH_DROP):
        for col in range(1, 6):
            counts.setdefault(eg.ALL_ITEMS.index(eg.item_id(1, col)), set()).add(eg.growth_candy(col, lv))
            counts.setdefault(eg.ALL_ITEMS.index(eg.item_id(2, col)), set()).add(d["t2"])
            for t in (3, 4):
                counts.setdefault(eg.ALL_ITEMS.index(eg.item_id(t, col)), set()).add(1)
    counts.setdefault(eg.ALL_ITEMS.index(eg.ITEM_ENCYCLOPEDIA), set()).add(1)
    for r in (2, 3, 4):
        counts.setdefault(eg.ALL_ITEMS.index(eg.ITEM_KEY[r]), set()).add(1)
    return counts


def clear_count_max():
    return max(max(v) for v in clear_counts().values())


def build_clear(g):
    """PCLEAR: クリア報酬: level68's ResultP04Frame02 and a SchoolResultItemIcon per drop (the item and its count)."""
    c = g.Screen("PCLEAR")
    frames = ["ResultP01Frame01", "ResultP01Frame02", "ResultP01Frame02Connect", "ResultP01Frame02Marathon",
              "ResultP02Frame01", "ResultP03Frame01", "ResultP03Frame02", "ResultP04Frame01", "ResultP05Frame01"]
    bg = gm.background(BW, BH)
    cells = ["Rewards/Reward%d" % k for k in range(10)]
    ui2, cpos = gm.prefab("level68", texts={"ResultP04Frame02/Frame_SRT/Rewards/Title": "クリア報酬"},
                          active={k: False for k in frames}, size=(750, BH / S), path=sm.RESULT,
                          positions={"ResultP04Frame02": (0, 0)}, pad=0, exact=True, rects=cells)
    bx0 = (BW - ui2.shape[1]) / 2.0
    c.bot.still(g.drawn(BH, lambda cv: (gc.over(cv, bg, 0, 0), gm.over(cv, ui2, bx0, 0)), BW))

    def cell(item, n):
        return gm.prefab("sharedassets68.assets", path=sm.ITEM_ICON, pad=sm.OUTSIDE, exact=True,
                         sprites={"Icon_SRT/Icon_img": "icon_shojisozai_%d" % (200000000 + eg.ALL_ITEMS[item])},
                         texts={"AddBg/CountText": gm.ed.loc("LABEL_ItemIcon_Large_Count", "×{0}").replace("{0}", str(n))},
                         active={"RewardMask": False, "CountMask": False, "FailureLabel": False})
    counts = clear_counts()
    nmax = max(max(v) for v in counts.values())
    p0 = cpos[cells[0]]
    ids = []
    for item in range(len(eg.ALL_ITEMS)):
        for n in range(1, nmax + 1):
            if n in counts.get(item, ()):
                img = cell(item, n)
                x, y = int(round(bx0 + p0.cx - img.shape[1] / 2.0)), int(round(p0.cy - img.shape[0] / 2.0))
                ink, cx, cy = g.crop(img)
                ids.append(g.TXT.add(ink, x + cx, y + cy))
            else:
                ids.append(-1)
    g.TXT.family("PK_CELL", (len(eg.ALL_ITEMS), nmax), ids)
    img0 = cell(0, 6)
    for k in range(6):
        p = cpos[cells[k]]
        dx = int(round(bx0 + p.cx - img0.shape[1] / 2.0)) - int(round(bx0 + p0.cx - img0.shape[1] / 2.0))
        dy = int(round(p.cy - img0.shape[0] / 2.0)) - int(round(p0.cy - img0.shape[0] / 2.0))
        c.bot.value("cell%d" % k, "PK_CELL", at=(dx, dy))
    return c


def hud_values_play(g, colour, level, weekday, slot, T, played, f_now, f_next, progress, preds, show_delta,
                    girl=dp.MOCK_GIRL):
    v = {"name": g.fam("PL_NAME", PAGES.index(colour), level), "weekday": g.fam("HU_WEEKDAY", weekday),
         "zone": g.fam("HU_ZONE", slot)}
    k = sum(t + 1 for t in es.DAILY["turns"] if t < T) + played
    v["ring_g"], v["ring_b"] = g.fam("PL_RING_G", k), g.fam("PL_RING_B", k)
    rest = max(0, T - played)
    v["ring_d1"], v["ring_d0"] = g.fam("HU_RING_D1", rest // 10), g.fam("HU_RING_D0", rest % 10)
    pairs = [tuple(p) for p in g.spirit_pairs()]
    v["gauge"] = g.fam("HU_GAUGE", pairs.index((f_now, f_next)))
    v["rate"] = g.fam("HU_RATE", f_now)
    deltas = sorted(set(es.spirit_pct(n) - es.spirit_pct(f) for f, n in pairs))
    v["delta"] = g.fam("HU_DELTA", deltas.index(es.spirit_pct(f_next) - es.spirit_pct(f_now))) if show_delta else -1
    v["balloon"] = g.fam("HU_BALLOON", es.spirit_band(f_now) - 1)
    goals = es.daily_goal_values()
    for a in range(1, 5):
        on = colour == 5 or a == colour
        v["box%d_gray" % a] = g.fam("HB_GRAY%d" % a, 0) if not on else -1
        v["box%d_run0" % a] = g.fam("HB_RUN%d_0" % a, 0) if on else -1
        if not on:
            continue
        val = min(g.VALUE_MAX, progress[a - 1])
        gl = es.daily_goal(colour, level, girl)
        at_max = progress[a - 1] >= gl
        v["box%d_max" % a] = g.fam("PB_MAX%d" % a, 0) if at_max else -1
        for p, tag in enumerate(("c0", "c1", "c2", "c3")):
            lead = val // 10 ** p == 0 and (p > 0 or val == 0)
            v["box%d_%s" % (a, tag)] = -1 if at_max else g.fam("HB_%s%d" % (tag.upper(), a), 10 if lead else val // 10 ** p % 10)
        v["box%d_goal" % a] = g.fam("PB_GOAL%d" % a, goals.index(gl))
        v["box%d_pred" % a] = g.fam("PB_PRED%d" % a, min(g.PRED_MAX, preds[a - 1]))
    return v


def command_values(g, offer, selected, bonus_kind, bonus):
    return {"cmdname": g.fam("PC_CMDNAME", offer[selected]), "cmdbonus": g.fam("PC_CMDBONUS", min(g.PCT_MAX, bonus))}


def prog4_value(m, deck, kind):
    return dp.PLAY["value"] + dp.play_round(m, deck, kind, 5, dp.PLAY["bonus_kind"])


def box_rect(a):
    """the top-screen rect (x, y, w, h) of HUD box a (level4's Param0a, ParamBase's size), 2 px around."""
    import round_fx_mock as rf
    cx, cy = rf.box_centre(a)
    w, h = sm.PARAM_UNITS[0] * S, sm.PARAM_UNITS[1] * S
    return int(cx - w / 2.0) - 2, int(cy - h / 2.0) - 2, int(w) + 4, int(h) + 4


def round_plate_rows():
    """the top-screen rect (x, y, w, h) of the round's plate rows: the run time draws the plate (gen_roundfx_ui.py), the composed top screen has none."""
    y = int(dp.round_result(5, 5)[2]) - 2
    return 0, y, TW, TH - y


def compose_cutin(g, scr, values, a):
    out = scr.top.compose(values)
    out[..., :3] *= 1.0 - int(CUTIN_DIM * 255) / 255.0
    _n, _f, _w, _h, x, y, _d, p = g.TXT.pak.sprites[g.fam("PC_CUTIN", a - 1)]
    gc.over(out, p, x, y)
    return out


def checks(g, P, m, grow, play, pround, pfail, pclear, dlgs):
    deck = sorted([i for i, c in enumerate(m) if eg.girl_of(c) == 0], key=lambda i: -es.card_attr_pct(m[i], 1))[:5]
    tabs = [tab_rect()]
    lv, col = dp.PLAY["level"], dp.PLAY["colour"]
    open1 = csm.growth_level_open(dp.PLAY["day"])
    v = grow_values(g, col, lv, 3, 4, dp.PLAY["ap"], dp.PLAY["ap_max"], open1, lv, False)
    g.check("daily 1 top", grow.top, v, dp.challenge_top(col, lv))
    g.check("daily 1 bottom", grow.bot, v, dp.daily_bottom(P, col, lv))
    grow.mocks = [("1", col, lv, 3, dp.PLAY["ap"], dp.PLAY["ap_max"], dp.PLAY["day"], lv, 0, v)]
    v = grow_values(g, col, lv, 0, 4, dp.PLAY["ap"], dp.PLAY["ap_max"], open1, lv, True)
    g.check("daily 1b top", grow.top, v, dp.challenge_top(col, lv, rest=0))
    g.check("daily 1b bottom", grow.bot, v, dp.daily_bottom(P, col, lv, capped=True))
    grow.mocks.append(("1b", col, lv, 0, dp.PLAY["ap"], dp.PLAY["ap_max"], dp.PLAY["day"], lv, 1, v))
    v = grow_values(g, col, lv, 3, 4, 2, dp.PLAY["ap_max"], open1, lv, False)
    g.check("daily 1c top", grow.top, v, dp.challenge_top(col, lv, ap=2))
    grow.mocks.append(("1c", col, lv, 3, 2, dp.PLAY["ap_max"], dp.PLAY["day"], lv, 0, v))
    for colour, level, day in ((5, 1, 30), (3, 2, 70)):
        o = csm.growth_level_open(day)
        v = grow_values(g, colour, level, 2, 4, 40, 58, o, level, False)
        g.check("daily c%d l%d top" % (colour, level), grow.top, v, dp.challenge_top(colour, level, rest=2, ap=40, ap_max=58))
        g.check("daily c%d l%d bottom" % (colour, level), grow.bot, v, dp.daily_bottom(P, colour, level, day=day))
    base = dp.daily_bottom(P, col, lv)
    du, da, dn, dr = dlgs
    vu = {"text": g.fam("DU_TEXT", 0 + 20 - 1)}
    dialog_check(g, "dialog 未解放 中級 あと20日", du, vu, base, dict(level=1, day=1))
    va = {"notice": g.fam("DA_NOTICE", 2)}
    dialog_check(g, "dialog ＡＰ不足 2/3", da, va, base, dict(ap=2, cost=3))
    k = dp.OFFER[dp.SELECTED]
    bonus = dp.deck_bonus(m, deck, k) + (es.MISSION["bonus_pct"] if k == dp.PLAY["bonus_kind"] else 0)
    pred = 100 + bonus
    preds = [pred if a == col else 0 for a in range(1, 5)]
    prog = [dp.PLAY["value"] if a == col else 0 for a in range(1, 5)]
    f0 = dp.PLAY["fatigue"]
    v = hud_values_play(g, col, lv, 2, 1, dp.TURNS[lv], dp.PLAY["played"], f0, f0 + 2, prog, preds, True)
    v.update(command_values(g, dp.OFFER, dp.SELECTED, dp.PLAY["bonus_kind"], bonus))
    vtop = dp.view(col, lv, dp.PLAY["played"], dp.PLAY["value"], pred, f0, 2, deck, k, bonus)
    g.check("play 3 top", play.top, v, dp.top_play(vtop), png="3_command.png", folder=PLAY_MOCKS, mask=[GOAL_CHANGED])
    g.check("play 3 bottom", play.bot, v, dp.bottom_command(m, deck, dp.OFFER, dp.SELECTED, dp.PLAY["bonus_kind"],
                                                             selector=False),
            png="3_command.png", folder=PLAY_MOCKS, mask=[BUTTONS_CHANGED, SELECTOR_CHANGED, DECK_CHANGED])
    play.mocks = [("3", v)]
    v3 = v
    play.consts.append("constexpr u8 kPlayMockOffer[5] = {%s}, SCH_PLAY_MOCK_SELECTED = %d, SCH_PLAY_MOCK_BONUS_KIND = %d;"
                       % (", ".join(map(str, dp.OFFER)), dp.SELECTED, dp.PLAY["bonus_kind"]))
    play.consts.append("constexpr int kPlayMockState[8] = {%d, %d, %d, %d, %d, %d, %d, %d};   // colour, level, played, "
                       "value, 予想, F, bonus, ap" % (col, lv, dp.PLAY["played"], dp.PLAY["value"], pred, f0, bonus, dp.PLAY["ap"]))
    play.consts.append("constexpr u8 kPlayMockDeck[5] = {%s};" % ", ".join(map(str, deck)))
    play.consts.append("constexpr int kPlayMockBonus[15] = {0, %s};   // [kind], 休む 0" % ", ".join(
        str(0 if kk == es.DAILY_REST else dp.deck_bonus(m, deck, kk) + (es.MISSION["bonus_pct"] if kk == dp.PLAY["bonus_kind"] else 0))
        for kk in range(1, 15)))
    pstates = [(dp.PLAY["played"], dp.PLAY["value"], pred, f0, f0 + 2, 1), (dp.PLAY["played"] + 1, prog4_value(m, deck, k), 0,
               f0 + 2, f0 + 2, 0), (4, dp.goal_of(col, lv) + 35, 0, 8, 8, 0), (dp.TURNS[lv], dp.goal_of(col, lv) - 120, 0, 10,
                                                                               10, 0)]
    play.consts.append("constexpr int kPlayMockStates[4][6] = {%s};   // 3, 4, 5, 6: played, points, 予想, F, F after, "
                       "delta" % ", ".join("{%d, %d, %d, %d, %d, %d}" % st for st in pstates))
    got = dp.play_round(m, deck, k, 5, dp.PLAY["bonus_kind"])
    prog4 = [dp.PLAY["value"] + got if a == col else 0 for a in range(1, 5)]
    v4 = hud_values_play(g, col, lv, 2, 1, dp.TURNS[lv], dp.PLAY["played"] + 1, f0 + 2, f0 + 2, prog4, [0] * 4, False)
    vt = dp.view(col, lv, dp.PLAY["played"] + 1, dp.PLAY["value"] + got, 0, f0 + 2, 0, deck, k, bonus)
    vt["delta"] = ""
    g.check("play 4 top", play.top, v4, dp.top_play(vt), png="4_round.png", folder=PLAY_MOCKS, mask=[GOAL_CHANGED])
    vt4 = vt
    vr = {"balloon": g.fam("PR_BALLOON", 5)}
    g.check("play 4 round top", pround.top, vr, round_top_mock(k))
    g.check("play 4 bottom", pround.bot, vr, dp.bottom_round(k, 5), png="4_round_top.png", folder=PLAY_MOCKS)
    top4 = play.top.compose(v4)
    gc.over(top4, pround.top.compose(vr), 0, 0)
    a4 = g.approved("4_round_top.png", "top", PLAY_MOCKS)
    if a4 is not None:
        dd = np.abs(top4[..., :3] - a4).max(axis=2)
        x, y, w, h = ROUND_SD
        dd[y:y + h, x:x + w] = 0
        px_, py_, pw_, ph_ = round_plate_rows()
        dd[py_:py_ + ph_, px_:px_ + pw_] = 0
        print("  %-26s draw lists vs the reference image: max error %.1f / 255" % ("play 4 round top", dd.max() * 255))
        if dd.max() > 3.0 / 255:
            ys, xs = np.where(dd > 3.0 / 255)
            raise SystemExit("play 4 round top: the draw lists differ from 4_round_top.png (x %d..%d, y %d..%d)"
                             % (xs.min(), xs.max(), ys.min(), ys.max()))
    pround.mocks = [("4", vr)]
    play.mocks.append(("4", v4))
    v5 = hud_values_play(g, col, lv, 2, 1, dp.TURNS[lv], 4, 8, 8, [dp.goal_of(col, lv) + 35 if a == col else 0 for a in range(1, 5)],
                         [0] * 4, False)
    vt = dp.view(col, lv, 4, dp.goal_of(col, lv) + 35, 0, 8, 0, deck, k, bonus)
    vt["delta"] = ""
    mock = dp.cutin_top(vt)
    ours = compose_cutin(g, play, v5, col)
    d = float(np.abs(ours[..., :3] - mock[..., :3]).max())
    print("  %-26s draw list vs mock: max error %.1f / 255" % ("play 5 top (cut-in)", d * 255))
    if d > 2.0 / 255:
        raise SystemExit("play 5 top: the cut-in does not compose the mock")
    a5 = g.approved("5_clear.png", "top", PLAY_MOCKS)
    if a5 is not None:
        d5 = np.abs(np.round(mock[..., :3] * 255) / 255.0 - a5).max(axis=2)
        gx, gy, gw, gh = GOAL_CHANGED
        d5[gy:gy + gh, gx:gx + gw] = 0
        bx, by, bw, bh = box_rect(col)
        d5[by:by + bh, bx:bx + bw] = 0
        if float(d5.max()) > 1.0 / 255:
            raise SystemExit("play 5 top: the mock rendered here differs from the reference 5_clear.png")
    play.mocks.append(("5", v5))
    drop = eg.GROWTH_DROP[lv]
    items = [(eg.ALL_ITEMS.index(eg.item_id(1, col)), eg.growth_candy(col, lv)),
             (eg.ALL_ITEMS.index(eg.item_id(2, col)), drop["t2"])]
    vc = {"cell%d" % k_: g.fam("PK_CELL", it, n - 1) for k_, (it, n) in enumerate(items)}
    g.check("play 5 bottom", pclear.bot, vc, dp.rewards_bottom(col, lv))
    a5b = g.approved("5_clear.png", "bot", PLAY_MOCKS)
    if a5b is not None:
        old = np.round(dp.rewards_bottom(col, lv, counts=CLEAR_PNG_COUNTS)[..., :3] * 255) / 255.0
        if float(np.abs(old - a5b).max()) > 1.0 / 255:
            raise SystemExit("play 5 bottom: the mock rendered here differs from the reference 5_clear.png")
    pclear.mocks = [("5", vc)]
    pclear.consts.append("constexpr u8 kClearMockCells[2][2] = {{%d, %d}, {%d, %d}};   // item, count" % (
        items[0] + items[1]))
    v6 = hud_values_play(g, col, lv, 2, 1, dp.TURNS[lv], dp.TURNS[lv], 10, 10,
                         [dp.goal_of(col, lv) - 120 if a == col else 0 for a in range(1, 5)], [0] * 4, False)
    vt = dp.view(col, lv, dp.TURNS[lv], dp.goal_of(col, lv) - 120, 0, 10, 0, deck, k, bonus)
    vt["delta"] = ""
    g.check("play 6 top", play.top, v6, dp.top_play(vt), png="6_not_achieved.png", folder=PLAY_MOCKS, mask=[GOAL_CHANGED])
    play.mocks.append(("6", v6))
    fbase = dp.bottom_scene(active={"SelectCommand": False, "CardAndCommandInformations": False})[0]
    g.check("play 6 base", pfail.bot, {}, fbase)
    dialog_check(g, "dialog 未達成", dn, {}, fbase, {}, png="6_not_achieved.png", folder=PLAY_MOCKS, region_only=False)
    dialog_check(g, "dialog リタイア", dr, {}, dp.bottom_command(m, deck, dp.OFFER, dp.SELECTED, dp.PLAY["bonus_kind"]), {})
    vc0 = hud_values_play(g, col, lv, 2, 1, dp.TURNS[lv], 0, 0, 0, [0] * 4, [0] * 4, False)
    vc0.update({"cpanel": g.fam("PC_CPANEL", 0), "cline": g.fam("PC_CLINE", 0), "cweek": g.fam("PC_CWEEK", 2), "cmonth": g.fam("PC_CMONTH", 9),
                "crest": g.fam("PC_CREST", lv)})
    vt = dp.view(col, lv, 0, 0, 0, 0, 0, deck, k, bonus)
    vt["delta"] = ""
    g.check("play cover top", play.top, vc0, cover_mock(dp.top_play(vt), 2, 10, dp.TURNS[lv]))
    gd = es.daily_goal(5, 1, dp.MOCK_GIRL)
    vd = hud_values_play(g, 5, 1, 0, 0, 6, 2, 4, 6, [120, 0, gd, 77], [130, 130, 0, 0], True)
    vtd = dp.view(1, 1, 2, 120, 130, 4, 2, deck, 6, 30)
    defs = {1: (120, gd, 130), 2: (0, gd, 130), 3: (gd, gd, 0, True), 4: (77, gd, 0)}
    vtd["params"] = defs
    vtd["name"] = dp.title(5, 1)
    vtd["weekday"], vtd["zone"] = "月曜日", gm.ed.loc("TEXT_SchoolHeader_TimeZone_Morning", "MORNING")
    g.check("play date top", play.top, vd, dp.top_play(vtd))
    place_checks(g, play, pround, k, 1, [("3", v3, vtop, None), ("4", v4, vt4, vr), ("date", vd, vtd, None)])
    vm = hud_values_play(g, col, lv, 2, 1, dp.TURNS[lv], 4, 8, 8, [dp.goal_of(col, lv) + 35 if a == col else 0
                                                                   for a in range(1, 5)], [113 if a == col else 0 for a in range(1, 5)], False)
    vt = dp.view(col, lv, 4, dp.goal_of(col, lv) + 35, 113, 8, 0, deck, k, bonus)
    vt["delta"] = ""
    g.check("play max top", play.top, vm, dp.top_play(vt), tol=PLACE_TOL)
    play.mocks.append(("Max", vm))


def add_consts(grow, dlgs, play, pclear):
    """the school_ui.inc lines of the daily screens beside their draw lists (computed here, not in the cached builds: they follow every_school / every_growth as they are now)."""
    scr = grow
    offs = [sum(m + 1 for m in range(AP_MAX_MIN, mx)) for mx in range(AP_MAX_MIN, AP_MAX_MAX + 1)]
    scr.consts.append("constexpr u16 kGrowApLabelAt[%d] = {%s};   // GR_APLABEL: max %d.. -> its first index, + cur" % (
        len(offs), ", ".join(map(str, offs)), AP_MAX_MIN))
    scr.consts.append("constexpr int SCH_GROW_AP_MAX_MIN = %d, SCH_GROW_AP_MAX_MAX = %d;" % (AP_MAX_MIN, AP_MAX_MAX))
    scr.consts.append("constexpr int SCH_GROW_PAGES = %d;" % len(PAGES))
    scr.consts.append("constexpr u16 kGrowUnlockDays[3] = {%s};   // every_growth.GROWTH_UNLOCK_DAYS" % ", ".join(
        map(str, eg.GROWTH_UNLOCK_DAYS)))
    scr.consts.append("constexpr int SCH_GROW_RESET_HOURS = 23;   // GR_RESET: あと1..23時間, then あと1..59分")
    scr.consts.append("constexpr u8 kDailyApCost[3] = {%s};   // every_school.DAILY" % ", ".join(map(str, es.DAILY["ap"])))
    scr.consts.append("constexpr u8 kDailyTurns[3] = {%s};" % ", ".join(map(str, es.DAILY["turns"])))
    scr.consts.append("constexpr u16 kDailyGoals[3][5][4] = {%s};   // every_school.DAILY_GOALS [level][page][girl + 1]"
                      % ", ".join("{" + ", ".join("{%s}" % ", ".join(map(str, gs)) for gs in lv) + "}"
                                  for lv in es.DAILY_GOALS))
    scr.consts.append("constexpr u8 kGrowColour[%d] = {%s};   // page -> item colour" % (len(PAGES), ", ".join(map(str, PAGES))))
    scr.consts.append("constexpr u8 kGrowDrops[%d][3] = {%s};   // drop rows per page, level" % (len(PAGES), ", ".join(
        "{%s}" % ", ".join(str(len(drop_rows(c, lv))) for lv in range(3)) for c in PAGES)))
    for d in dlgs:
        d.consts.append("constexpr u8 SCH_%s_DIM_A = %d;   // ContentSizeSetPopUp's root image" % (d.key, DIM_A))
    u, a = dlgs[0], dlgs[1]
    u.consts.append("constexpr u16 kDlguTextAt[3] = {0, 0, %d};   // DU_TEXT: level -> its first index (+ days left - 1)"
                    % (eg.GROWTH_UNLOCK_DAYS[1] - 1))
    a.consts.append("constexpr u8 kDlgaNoticeAt[3] = {%s};   // DA_NOTICE: level -> its first index (+ 行動ポイント left)"
                    % ", ".join(str(sum(es.DAILY["ap"][:k])) for k in range(3)))
    goals = es.daily_goal_values()
    play.consts.append("constexpr u32 kPlayGoal[%d] = {%s};   // PB_GOALn's and GR_GOAL's values" % (
        len(goals), ", ".join(map(str, goals))))
    play.consts.append("constexpr u8 SCH_CUTIN_DIM_A = %d;   // dailyplay_mock.cutin_top's dim (x %.2f)" % (
        int(CUTIN_DIM * 255), CUTIN_DIM))
    pclear.consts.append("constexpr int SCH_CLEAR_COUNT_MAX = %d;   // PK_CELL: [item][count - 1]" % clear_count_max())


def merged(g, key, top_of, bot_of):
    """a screen of top_of's top side over bot_of's bottom (one pack: the daily's スクールデッキ選択 is the デイリー page's challenge over the deck select)."""
    scr = g.Screen(key)
    for src, side, dst in ((top_of, top_of.top, scr.top), (bot_of, bot_of.bot, scr.bot)):
        for op in side.ops:
            if op[0] == "S":
                dst.ops.append(op)
            elif op[0] in ("T", "D"):
                name = src.slots[op[1]]
                assert name not in scr.slots or op[0] == "T", name
                if op[0] == "T":
                    dst.value(name, *src.fams[name], at=op[2])
                else:
                    dst.delta(name, *src.fams[name])
            elif op[0] == "B":
                dst.button(src.hits[op[1]], op[2:])
            elif op[0] == "C":
                dst.cell(src.slots[op[1]], op[2], op[3])
    assert scr.hits == bot_of.hits, (scr.hits, bot_of.hits)
    scr.rects.update(bot_of.rects)
    for src, nm in ((top_of, "Top"), (bot_of, "Bot")):
        m = [scr.slots.index(n) if n in scr.slots else 0xff for n in src.slots]
        scr.consts.append("constexpr u8 k%sOf%s[%d] = {%s};   // %s's slots -> %s's" % (
            key.capitalize(), nm, len(m), ", ".join(map(str, m)), src.key, key))
    return scr


def build(g, P, m, hscr):
    """every screen of the playable 成長チャレンジ, appended to g.SCREENS (hscr: the school HUD, whose families the play's HUD shares)."""
    grow = g.cached("daily_grow", lambda: build_grow(g, P))
    dlgs = g.cached("daily_dialogs", lambda: build_dialogs(g))
    play = g.cached("daily_play", lambda: build_play(g, P, m, hscr))
    pfail, pround = g.cached("daily_round", lambda: round_screens(g))
    pclear = g.cached("daily_clear", lambda: build_clear(g))
    g.cached("daily_pred", lambda: pred_layers(g, play))
    play_pred_as_layers(g, play)
    for scr in [grow, play, pround, pfail, pclear] + list(dlgs):
        scr.consts = []
    for scr in (play, pround, pfail):
        scr.picture_bot = True
    import gen_school_place as gp
    gp.write_all(g.OUTW)
    ref, rx, ry = play.picture
    assert ref.shape[:2] == (TH, TW) and (rx, ry) == (0, 0)
    open(os.path.join(os.path.dirname(g.INC), "school_play_base.rgb"), "wb").write(
        np.round(np.clip(ref[..., 2::-1], 0, 1) * 255).astype(np.uint8).tobytes())
    bref, bx, by = play.seasons_bot[0]
    assert bref.shape[:2] == (BH, BW) and (bx, by) == (0, 0)
    open(os.path.join(os.path.dirname(g.INC), "school_play_base_bot.rgb"), "wb").write(
        np.round(np.clip(bref[..., 2::-1], 0, 1) * 255).astype(np.uint8).tobytes())
    add_consts(grow, dlgs, play, pclear)
    pround.consts.append("constexpr int SCH_ROUND_SD_U = %d, SCH_ROUND_FEET_V = %d;   // dailyplay_mock.ROUND_SD_U, "
                         "round_feet_v" % (dp.ROUND_SD_U, int(round(dp.round_feet_v()))))
    bcx, bcy = balloon_centre()
    pround.consts.append("constexpr s16 SCH_ROUND_BALLOON_X16 = %d, SCH_ROUND_BALLOON_Y16 = %d;   // ResultBalloon's centre "
                         "(1/16 px): the pop's pivot" % (int(round(bcx * 16)), int(round(bcy * 16))))
    dsel = [scr for scr in g.SCREENS if scr.key == "DSEL"][0]
    gdsel = merged(g, "GDSEL", grow, dsel)
    play.split = True
    play.rects.update(button_rects())
    g.SCREENS.extend([grow, gdsel, play, pround, pfail, pclear] + list(dlgs))
    checks(g, P, m, grow, play, pround, pfail, pclear, dlgs)
