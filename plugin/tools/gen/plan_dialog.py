# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's デートプラン page parts that the client puts together at run time, rendered from their prefabs (the references resolved from the serialized fields of SceneDatePlanEdit, level12, and of DateDeckPriorityFilterDialog)."""
import copy
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import growth_mock as gm
import gen_cards_ui as gc

ed = gm.ed
S = gc.S
L12 = "level12"
L12_ROOT = "SceneDatePlanEdit_SceneObject/SceneDatePlanEdit/Canvas/SafeAreaPanel/AnimationObjects/FadeInObjects/Root"
F_DLG = "1d139e0ef82c59043bfd5040a0966587"
F_PBTN = "016a0cf5db8d63b489bf9441c9b6c292"
F_HDR = "d5eca63a7e5eaee48899c013c8d3a930"
F_NODE = "94246d45f6b1ec94b9f90857cc345b28"
F_BTN_DEFAULT_M = "cf5c440b84cf29841af4f85fe767fb6f"
F_BTN_PRIMARY_M = "5ead918d25f514e4895d9f7ad6dfb8fb"
F_BTN_PRIMARY_S = "fe1aff11d55a9db4a9ad4ead989c2164"
F_SPOT = "9db0cee422a6c5a4cb6c9cb4909436d4"
F_S12 = "sharedassets12.assets"
PRIORITY_ROOTS = ("DefaultRoot", "ConditionRoot", "NoRecordRoot", "LovePointRoot")
PRIORITY_KEYS = (("LABEL_DatePlanEdit_Priority_Default", "おすすめ"),
                 ("LABEL_DatePlanEdit_Priority_Condition", "コンディション優先"),
                 ("LABEL_DatePlanEdit_Priority_NoUseCommand", "未使用コマンド優先"),
                 ("LABEL_DatePlanEdit_Priority_LovePoint", "ラブポイント優先"))
GIRL_ICONS = ("icon_school_quest_manaka", "icon_school_quest_rinko", "icon_school_quest_nene")
GIRL_NAMES = ("マナカ", "リンコ", "ネネ")
RARITIES = (1, 2, 3, 4)
DLG_H = 1160.0
DLG_W = 750.0
DURATIONS = ("Short", "Long")


def loc(key, fb):
    return ed.loc(key, fb).replace("\r\n", "\n")


def sub(fn, name):
    return copy.deepcopy(gc.L().subtree(fn, name))


def centre_in(parent, child, x=0.0, y=0.0, tag=None):
    child.rt = dict(child.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(x, y), pivot=(0.5, 0.5))
    parent.children.append(child)
    if tag:
        child.tag = tag
    return child


def set_text(node, path, text):
    n = node.find(path) if path else node
    if n.tmp is not None:
        n.tmp = dict(n.tmp, text=text)


def set_labels(node, text):
    for p, n in node.walk():
        if (p.endswith("Label") or p.endswith("LabelDropShadow")) and n.tmp is not None:
            n.tmp = dict(n.tmp, text=text)


def no_press(node):
    for p, n in node.walk():
        if p.endswith("PressedColor"):
            n.active = False


def button(fn, name, label=None, tag=None):
    b = sub(fn, name)
    no_press(b)
    if label is not None:
        set_labels(b, label)
    b.tag = tag
    return b


def render_node(node, scale, size, only=None, exclude=(), plate_fixed=None):
    """node (its rt replaced: centred in a size-unit box) rendered at scale: (premultiplied image, {tag: px rect})."""
    img, rects, _r = render_tree(node, scale, size, only, exclude, plate_fixed)
    return img, rects


def render_tree(node, scale, size, only=None, exclude=(), plate_fixed=None):
    """render_node, also returning its Renderer (plate_kinds: the scale each element got)."""
    node.rt = dict(node.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0.0, 0.0), pivot=(0.5, 0.5), size=size)
    W, H = int(round(size[0] * scale)), int(round(size[1] * scale))
    r = ed.Renderer(gc.L(), scale, (W, H), (W / 2.0, 0.0), canvas_h=H / (2.0 * scale), min_text_px=8)
    r.plate_fixed = plate_fixed
    if only is not None or exclude:
        def kept(n, anc, _kind):
            tags = [getattr(a, "tag", None) for a in anc] + [getattr(n, "tag", None)]
            return not any(t in exclude for t in tags) and (only is None or only in tags)
        r.keep = kept
    img = r.render(node)
    rects = {}
    for p, n in node.walk():
        t = getattr(n, "tag", None)
        if t and id(n) in r.node_px:
            rects[t] = tuple(r.node_px[id(n)])
    return img, rects, r


_ROW_SCALES = []


def edit_row(priority=0, only=None, exclude=()):
    """PlanEditRoot (729 x 118 units) with its buttons."""
    if not _ROW_SCALES:
        _ROW_SCALES.append(row_scales())
    return render_tree(edit_row_tree(priority), S, (729.0, 118.0), only, exclude, _ROW_SCALES[0])[:2]


def row_scales():
    """{plate_kind: k}: per element, the smallest of the scales fit_plates gives it alone in the four priorities' rows (each the largest that fits that row; 1 in a row whose text needs no growth)."""
    fits = [render_tree(edit_row_tree(k), S, (729.0, 118.0))[2].plate_kinds for k in range(len(PRIORITY_KEYS))]
    return {kind: min(f.get(kind, 1.0) for f in fits) for kind in set().union(*fits)}


PRIORITY_PAD_RIGHT = 4.0


def edit_row_tree(priority):
    """PlanEditRoot's tree showing a priority's name."""
    n = sub(L12, L12_ROOT + "/PlanEditRoot")
    ed.DateScreen.localize(n)
    n.find("AllEditRoot").active = False
    auto = n.find("AutoEditRoot")
    auto.rt = dict(auto.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pivot=(0.5, 0.5), pos=(0.0, 0.0))
    centre_in(n.find("AutoEditRoot/PriorityRoot/ChangePriorityRoot"), button(F_S12, "btn_henkou02", None, "change"))
    centre_in(n.find("AutoEditRoot/AutoButtonPosition"), button(F_BTN_PRIMARY_S, "btn_primary_s",
                                                               loc("LABEL_DatePlanEdit_AutoSet", "自動編集"), "auto"))
    pt = n.find("AutoEditRoot/PriorityRoot/PriorityText")
    set_text(pt, None, loc(*PRIORITY_KEYS[priority]))
    pt.tmp = dict(pt.tmp, fit_x=True, fit_pad_right=PRIORITY_PAD_RIGHT)
    pt.tag = "priority_text"
    n.find("AutoEditRoot/PriorityRoot").tag = "priority_field"
    return n


def decide_button(only=None):
    b = button(F_S12, "btn_important", loc("LABEL_DatePlanEdit_Decide", "プラン決定"), "decide")
    return render_node(b, S, (270.0, 65.0), only)


def spot_info(kind=0, name=""):
    n = sub(F_SPOT, "DateSpotInfo")
    ed.DateScreen.localize(n)
    for d in ("Short", "Middle", "Long"):
        n.find("Duration/" + d).active = d == DURATIONS[kind]
    set_text(n, "SpotName", name)
    n.find("SpotName").tag = "name"
    return render_node(n, S, (690.0, 58.0))


def spot_name_layer(name):
    """the spot's name alone, in the DateSpotInfo box."""
    n = sub(F_SPOT, "DateSpotInfo")
    ed.DateScreen.localize(n)
    set_text(n, "SpotName", name)
    n.find("SpotName").tag = "name"
    return render_node(n, S, (690.0, 58.0), only="name")


def item_node(icon=None, label="", on=True, tag=None):
    n = sub(F_NODE, "ItemNode")
    no_press(n)
    n.find("Toggle/ToggleButton/ButtonSize/ButtonImagePosition/Checkmark").active = on
    if icon:
        img = n.find("Toggle/LabelAndImagePane/Image")
        img.image = dict(img.image, sprite_ref=gm.ref(icon), sprite=icon)
        set_text(n, "Toggle/LabelAndImagePane/Label", label)
    else:
        n.find("Toggle/LabelAndImagePane").active = False
        n.find("Toggle/LabelOnlyPane").active = True
        set_text(n, "Toggle/LabelOnlyPane/Label", label)
    n.tag = tag
    return n


def dialog_tree(priority=0, girls=(True, True, True), rarities=(True, True, True, True)):
    """priority -1: none selected (the bake's base)."""
    box = sub(ed.F_POPUP9, "PopUpBg9slice")
    d = sub(F_DLG, "DateDeckPriorityFilterDialog")
    d.rt = dict(d.rt, amin=(0.0, 0.0), amax=(1.0, 1.0), pos=(0.0, 0.0), size=(0.0, 0.0))
    ed.DateScreen.localize(d)
    set_text(d, "Title", loc("LABEL_DatePlanPriorityDialog_Title", "詳細設定"))
    for k, root in enumerate(PRIORITY_ROOTS):
        b = button(F_PBTN, "DatePlanPriorityButton", None, "prio%d" % k)
        t = loc(*PRIORITY_KEYS[k])
        for p in ("ButtonSize/ButtonImagePosition/Label", "ButtonSize/ButtonImagePosition/LabelDropShadow",
                  "Selected/Title", "Selected/TitleDropShadow"):
            set_text(b, p, t)
        b.find("Selected").active = k == priority
        centre_in(d.find("PriorityRoot/" + root), b)
    fr = d.find("FilterRoot")
    for hroot, key, fb in (("GirlHeaderRoot", "LABEL_DatePlanEdit_Filter_Girl", "カノジョで絞り込み"),
                           ("RarityHeaderRoot", "LABEL_DatePlanEdit_Filter_Rarity", "カードレアリティで絞り込み")):
        h = sub(F_HDR, "GroupHeader")
        set_text(h, "CaptionText", loc(key, fb))
        centre_in(fr.find(hroot), h)
    for g in range(3):
        centre_in(fr.find("GirlFilterRoot"), item_node(GIRL_ICONS[g], GIRL_NAMES[g], girls[g], "girl%d" % g),
                  (g - 1) * 208.0)
    for k, r in enumerate(RARITIES):
        n = item_node(None, loc("LABEL_DatePlanEdit_Filter_Rarity%d" % r, "★%d" % r), rarities[k], "rar%d" % k)
        n.rt = dict(n.rt, size=(156.0, n.rt["size"][1]))
        centre_in(fr.find("RarityFilterRoot"), n, (k - 1.5) * 156.0)
    centre_in(d.find("DecideRoot/Cancel"), button(F_BTN_DEFAULT_M, "btn_default_m",
                                                  loc("LABEL_Common_Cancel", "キャンセル"), "cancel"))
    centre_in(d.find("DecideRoot/Decide"), button(F_BTN_PRIMARY_M, "btn_primary_m",
                                                  loc("LABEL_DatePlanPriorityDialog_Decide", "設定変更"), "ok"))
    box.children.append(d)
    return box


def dialog_scale():
    """the dialog on the 240 x 320 bottom screen (OURS: EVERY's 750 x 1160 units at 0.27 px)."""
    return min(232.0 / DLG_W, 312.0 / DLG_H)


def dialog(**state):
    return render_node(dialog_tree(**state), dialog_scale(), (DLG_W, DLG_H))


F_OPEN = "bc7df34d86483db428a16527023948e9"
LOCK_W = 732.0
LOCK_LINE_TOP = 302.0
LOCK_H = 443.0
LEFT_MAX = 8


def rest_line_format():
    """EVERY's rest-count format with か所 for 回 (OURS)."""
    return loc("LABEL_CardPowerupUnlockDialog_RestCountFormat", "あと　<color=#D8606E>{0}</color>　回").replace("回", "か所")


def open_condition_tree(left):
    """the dialog for `left` destinations still to visit (None: no progress line)."""
    box = sub(ed.F_POPUP9, "PopUpBg9slice")
    d = sub(F_OPEN, "DateDeckOpenConditionDialog")
    d.rt = dict(d.rt, amin=(0.0, 0.0), amax=(1.0, 1.0), pos=(0.0, 0.0), size=(0.0, 0.0))
    ed.DateScreen.localize(d)
    set_text(d, "Condition/SupportCardHeader/Title", "解放条件")
    centre_in(d.find("ClosePosition"), button(F_BTN_DEFAULT_M, "btn_default_m", loc("BUTTON_Close", "閉じる"), "close"))
    if left is not None:
        rest = gm.load(gm.F_UNLOCK).find("Content/StatusInfoPane/BackgroundImage/GameObject/ValueText")
        rest.loc_key = None
        gm.set_text(rest, rest_line_format().replace("{0}", str(left)))
        rest.rt = dict(rest.rt, amin=(0.5, 1.0), amax=(0.5, 1.0), pivot=(0.5, 1.0), pos=(0.0, -LOCK_LINE_TOP),
                       size=(600.0, 26.0))
        rest.tag = "rest"
        d.children.append(rest)
    box.children.append(d)
    return box


def open_condition(left):
    """(image, rects) of the dialog at the settings dialog's scale."""
    return render_node(open_condition_tree(left), dialog_scale(), (LOCK_W, LOCK_H))


def screen_plan_lock(P, m, plan, left):
    import cards_sub_mock as sm
    pair = sm.screen_plan(P, m, plan)
    bot = pair[gc.TH + 6:].copy()
    dim = np.zeros_like(bot)
    dim[..., 3] = 0.5
    gc.over(bot, dim, 0, 0)
    dlg, _ = open_condition(left)
    gc.over(bot, dlg, int(round(gc.BW / 2.0 - dlg.shape[1] / 2.0)), int(round(gc.BH / 2.0 - dlg.shape[0] / 2.0)))
    return gm.pair(pair[:gc.TH], bot)


def lock_mocks(out, lefts=(3, 5)):
    import cards_sub_mock as sm
    import every_growth as eg
    P = sm.Parts()
    sm.Parts.cards_cache = P.cards
    m = eg.cards()
    mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 2]
    gain = lambda i, hers: eg.card_gain(m[i], 1, 0, hers)
    pick = [i for i in mine if m[i]["mc_rarity"] >= 3][:5] + [next(i for i, c in enumerate(m) if eg.girl_of(c) == 0)]
    plan = [(i, gain(i, eg.girl_of(m[i]) == 2), k in (1, 3, 4), eg.girl_of(m[i]) == 2) for k, i in enumerate(pick)]
    os.makedirs(out, exist_ok=True)
    for n in lefts:
        gm.save(screen_plan_lock(P, m, plan, n), os.path.join(out, "4d_plan_lock_%d.png" % n))
    print("wrote", out)


if __name__ == "__main__" and "--lock" in sys.argv:
    lock_mocks(sys.argv[sys.argv.index("--lock") + 1])
elif __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    img, rects = dialog(priority=1, girls=(True, False, True))
    gm.save(img, os.path.join(out, "plan_dialog.png"))
    row, rr = edit_row(0)
    gm.save(row, os.path.join(out, "plan_editrow.png"))
    dec, _ = decide_button()
    gm.save(dec, os.path.join(out, "plan_decide.png"))
    sp, _ = spot_info(0, "電気街")
    gm.save(sp, os.path.join(out, "plan_spot.png"))
    print(rects, rr)


def geom():
    """the page's rects in the book grip (px), from level12's rects at S px per unit: InformationRoot (1000 x 756, its top at the slots' y0 30 of screen_plan) is the band of the spot's picture behind the slots."""
    import layout as lay
    y0 = 30
    bw, bh = int(round(1000 * S)), int(round(756 * S))
    band = lay.Rect(int(round(gc.TW / 2.0 - bw / 2.0)), y0, bw, bh)
    cw, ch = int(round(690 * S)), int(round(45 * S))
    count = lay.Rect(int(round(gc.TW / 2.0 - cw / 2.0)), int(round(y0 + 756 * S - 4 * S - ch / 2.0)), cw, ch)
    sw, sh = int(round(690 * S)), int(round(58 * S))
    spot = lay.Rect(int(round(gc.TW / 2.0 - sw / 2.0)), int(round(14 - sh / 2.0)), sw, sh)
    return dict(y0=y0, band=band, count=count, spot=spot)


def bottom_geom(board_y1, row_h, dec_h, foot_y):
    """the edit row right under the list board, プラン決定 centred between it and the footer."""
    import layout as lay
    rw = int(round(729 * S))
    row = lay.Rect(int(round(gc.BW / 2.0 - rw / 2.0)), board_y1 + 2, rw, row_h)
    dy = lay.between(row.y1, foot_y, dec_h)
    return dict(row=row, decide_y=dy)
